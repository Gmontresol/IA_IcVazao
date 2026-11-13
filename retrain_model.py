"""Treina recomendações angulares somente com eventos reais revisados."""

import json
import math
import os
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from sklearn.metrics import balanced_accuracy_score, classification_report, confusion_matrix, f1_score, mean_absolute_error
from sklearn.model_selection import GroupShuffleSplit
from sklearn.tree import DecisionTreeClassifier

DAY_MS = 86_400_000
DAILY_LIMIT = 5000
ANGLE_STEPS = [-5, -2, -1, 0, 1, 2, 5]
LABELS = ["close_5", "close_2", "close_1", "hold", "open_1", "open_2", "open_5"]
LABEL_TO_DELTA = {"close_5": -5, "close_2": -2, "close_1": -1, "hold": 0,
                  "open_1": 1, "open_2": 2, "open_5": 5}
FEATURES = ["flow_ratio", "flow_std_ratio", "target_flow_lpm", "valve_angle_deg", "duration_prev_s"]
RAW_KEYS = [
    "session_id", "event", "data_source", "label_reviewed",
    "flow_mean_lpm", "flow_std_lpm", "target_flow_lpm", "valve_angle_deg",
    "duration_prev_s", "correct_delta_deg", "outcome_flow_lpm",
]


class TrainingSkipped(Exception):
    """Dados reais ainda insuficientes para criar um candidato confiável."""


def integer_env(name, default):
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} deve ser inteiro.") from exc


def float_env(name, default):
    try:
        return float(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} deve ser numérico.") from exc


def thingsboard_session():
    base = os.getenv("TB_URL", "https://thingsboard.cloud").rstrip("/")
    session = requests.Session()
    api_key = os.getenv("TB_API_KEY", "").strip()
    if api_key:
        session.headers["X-Authorization"] = f"ApiKey {api_key}"
        return base, session

    username = os.getenv("TB_USERNAME", "").strip()
    password = os.getenv("TB_PASSWORD", "")
    if not username or not password:
        raise RuntimeError("Configure TB_API_KEY ou TB_USERNAME e TB_PASSWORD.")
    response = session.post(
        f"{base}/api/auth/login",
        json={"username": username, "password": password},
        timeout=30,
    )
    response.raise_for_status()
    token = response.json().get("token")
    if not token:
        raise RuntimeError("O login do ThingsBoard não retornou token.")
    session.headers["X-Authorization"] = f"Bearer {token}"
    return base, session


def fetch_history(base, session, device_id, lookback_days):
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    cursor = now_ms - lookback_days * DAY_MS
    frames = []
    while cursor <= now_ms:
        end = min(cursor + DAY_MS - 1, now_ms)
        response = session.get(
            f"{base}/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries",
            params={
                "keys": ",".join(RAW_KEYS), "startTs": cursor, "endTs": end,
                "limit": DAILY_LIMIT, "agg": "NONE", "orderBy": "ASC",
            },
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        frame = None
        for key in RAW_KEYS:
            points = payload.get(key, [])
            if len(points) >= DAILY_LIMIT:
                warnings.warn(f"{key} atingiu o limite diário de {DAILY_LIMIT} pontos.")
            if points:
                part = pd.DataFrame([{"ts": int(p["ts"]), key: p.get("value")} for p in points])
                frame = part if frame is None else frame.merge(part, on="ts", how="outer")
        if frame is not None:
            frames.append(frame)
        cursor = end + 1
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True).drop_duplicates("ts").sort_values("ts")


def action_label(delta):
    delta = int(delta)
    if delta not in ANGLE_STEPS:
        return None
    if delta < 0:
        return f"close_{abs(delta)}"
    if delta > 0:
        return f"open_{delta}"
    return "hold"


def prepare_real_data(raw):
    missing = [key for key in ["ts", *RAW_KEYS] if key not in raw.columns]
    if missing:
        raise TrainingSkipped(
            "Ainda faltam campos para treinar com dados reais revisados: "
            + ", ".join(missing)
            + ". Registre esses campos no ThingsBoard antes de treinar."
        )

    df = raw.copy()
    df["event"] = df["event"].astype(str).str.strip().str.lower()
    df["data_source"] = df["data_source"].astype(str).str.strip().str.lower()
    df["label_reviewed"] = df["label_reviewed"].astype(str).str.strip().str.lower()
    # Synthetic simulation rows are explicitly excluded from this training path.
    df = df[(df["data_source"] == "real") & (df["label_reviewed"] == "true")]
    df = df[df["event"] == "regime_change"].copy()
    for key in ["flow_mean_lpm", "flow_std_lpm", "target_flow_lpm", "valve_angle_deg",
                "duration_prev_s", "correct_delta_deg", "outcome_flow_lpm"]:
        df[key] = pd.to_numeric(df[key], errors="coerce")
    df["session_id"] = df["session_id"].astype(str).str.strip()
    df = df.dropna(subset=["ts", "session_id", "flow_mean_lpm", "flow_std_lpm",
                           "target_flow_lpm", "valve_angle_deg", "duration_prev_s",
                           "correct_delta_deg", "outcome_flow_lpm"])
    df = df[(df["target_flow_lpm"] > 0) & (df["flow_std_lpm"] >= 0)
            & df["valve_angle_deg"].between(0, 90)
            & (df["duration_prev_s"] >= 0)]
    df["correct_delta_deg"] = df["correct_delta_deg"].round().astype(int)
    df["label"] = df["correct_delta_deg"].map(action_label)
    df = df[df["label"].notna()].copy()
    if df.empty:
        raise TrainingSkipped(
            "Não encontrei eventos reais revisados com rótulos de ajuste válidos. "
            "Os dados sintéticos não entram neste treinamento."
        )
    df["flow_ratio"] = df["flow_mean_lpm"] / df["target_flow_lpm"]
    df["flow_std_ratio"] = df["flow_std_lpm"] / df["target_flow_lpm"]
    df = df[df["flow_ratio"].between(0, 2.5) & df["flow_std_ratio"].between(0, 0.2)]
    if df.empty:
        raise TrainingSkipped("Os eventos reais estão fora dos limites de entrada definidos.")
    return df


def js_string(value):
    return json.dumps(str(value), ensure_ascii=True)


def emit_node(model, node, indent=2):
    tree = model.tree_
    pad = " " * indent
    left, right = tree.children_left[node], tree.children_right[node]
    if left == right:
        values = tree.value[node][0].astype(float)
        index = int(values.argmax())
        return f"{pad}return {{action: {js_string(model.classes_[index])}}};"
    feature = FEATURES[int(tree.feature[node])]
    threshold = float(tree.threshold[node])
    return (
        f"{pad}if (x[{js_string(feature)}] <= {threshold:.9f}) {{\n"
        + emit_node(model, left, indent + 2) + "\n"
        + f"{pad}}} else {{\n"
        + emit_node(model, right, indent + 2) + "\n"
        + f"{pad}}}"
    )


def make_js(model, version, bounds):
    tree_code = emit_node(model, 0, 2)
    bounds_js = json.dumps(bounds, ensure_ascii=True)
    return f"""// Candidato treinado somente com eventos reais revisados.
// Gera um passo sugerido; não aciona a válvula. Revise e valide antes do uso.
function predictValveModel(x) {{
{tree_code}
}}
var mean = Number(msg.flow_mean_lpm);
var std = Number(msg.flow_std_lpm);
var target = Number(msg.target_flow_lpm);
var angle = Number(msg.valve_angle_deg);
var duration = Number(msg.duration_prev_s);
if (![mean, std, target, angle, duration].every(Number.isFinite) ||
    target <= 0 || std < 0 || angle < 0 || angle > 90 || duration < 0) {{
  return {{msg: {{recommendation: 'abstain', delta_angle_deg: 0, applied: false,
                 reason: 'invalid_or_missing_input'}}, metadata: metadata, msgType: msgType}};
}}
var x = {{flow_ratio: mean / target, flow_std_ratio: std / target,
          target_flow_lpm: target, valve_angle_deg: angle, duration_prev_s: duration}};
var bounds = {bounds_js};
for (var key in bounds) {{
  if (x[key] < bounds[key][0] || x[key] > bounds[key][1]) {{
    return {{msg: {{recommendation: 'abstain', delta_angle_deg: 0, applied: false,
                   reason: 'outside_real_training_range'}}, metadata: metadata, msgType: msgType}};
  }}
}}
var prediction = predictValveModel(x);
var delta = {{close_5: -5, close_2: -2, close_1: -1, hold: 0,
              open_1: 1, open_2: 2, open_5: 5}}[prediction.action];
return {{msg: {{recommendation: prediction.action, delta_angle_deg: delta,
               model_version: {js_string(version)}, applied: false,
               source: 'real_reviewed_events'}}, metadata: metadata, msgType: msgType}};
"""


def select_group_split(X, y, groups):
    for train_idx, test_idx in GroupShuffleSplit(
        n_splits=50, test_size=0.25, random_state=42
    ).split(X, y, groups):
        if set(y.iloc[train_idx]) == set(LABELS) and set(y.iloc[test_idx]) == set(LABELS):
            return train_idx, test_idx
    raise TrainingSkipped("As sessões ainda não cobrem todas as ações no treino e validação.")


def main():
    device_id = os.getenv("TB_DEVICE_ID", "").strip()
    if not device_id:
        raise RuntimeError("Configure TB_DEVICE_ID.")
    lookback = integer_env("TRAINING_LOOKBACK_DAYS", 90)
    min_samples = integer_env("MIN_TRAINING_SAMPLES", 140)
    min_per_action = integer_env("MIN_SAMPLES_PER_ACTION", 10)
    min_sessions = integer_env("MIN_SESSIONS", 4)
    min_balanced_accuracy = float_env("MIN_BALANCED_ACCURACY", 0.70)

    base, session = thingsboard_session()
    raw = fetch_history(base, session, device_id, lookback)
    if raw.empty:
        raise TrainingSkipped("Nenhuma telemetria encontrada no período consultado.")
    df = prepare_real_data(raw)
    if len(df) < min_samples:
        raise TrainingSkipped(f"Há {len(df)} rótulos reais revisados; mínimo: {min_samples}.")
    counts = df["label"].value_counts()
    lacking = [label for label in LABELS if counts.get(label, 0) < min_per_action]
    if lacking:
        detail = ", ".join(f"{label}={counts.get(label, 0)}" for label in LABELS)
        raise TrainingSkipped(f"Poucos exemplos por passo ({detail}); mínimo por passo: {min_per_action}.")
    if df["session_id"].nunique() < min_sessions:
        raise TrainingSkipped(f"São necessárias {min_sessions} sessões reais diferentes.")

    X, y, groups = df[FEATURES], df["label"], df["session_id"]
    train_idx, test_idx = select_group_split(X, y, groups)
    X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
    y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
    model = DecisionTreeClassifier(
        max_depth=6,
        min_samples_leaf=max(10, math.ceil(len(X_train) * 0.02)),
        class_weight="balanced",
        random_state=42,
    )
    model.fit(X_train, y_train)
    predictions = model.predict(X_test)
    balanced = float(balanced_accuracy_score(y_test, predictions))
    if balanced < min_balanced_accuracy:
        raise TrainingSkipped(
            f"Validação por sessão abaixo do limite: {balanced:.3f}; "
            f"mínimo configurado: {min_balanced_accuracy:.3f}. Ainda não gerei candidato."
        )

    macro_f1 = float(f1_score(y_test, predictions, labels=LABELS, average="macro", zero_division=0))
    actual_delta = [LABEL_TO_DELTA[label] for label in y_test]
    predicted_delta = [LABEL_TO_DELTA[label] for label in predictions]
    mae_delta = float(mean_absolute_error(actual_delta, predicted_delta))
    version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bounds = {feature: [float(X_train[feature].min()), float(X_train[feature].max())]
              for feature in FEATURES}
    out = Path("artifacts")
    out.mkdir(exist_ok=True)
    (out / "ThingsBoard_Modelo_Ajuste_Valvula.js").write_text(
        make_js(model, version, bounds), encoding="utf-8"
    )
    metrics = {
        "model_version": version,
        "data_source": "real_reviewed_events_only",
        "lookback_days": lookback,
        "labeled_real_events": int(len(df)),
        "sessions": int(df["session_id"].nunique()),
        "features": FEATURES,
        "target": "correct_delta_deg",
        "action_counts": {label: int(counts.get(label, 0)) for label in LABELS},
        "balanced_accuracy_held_out_sessions": balanced,
        "macro_f1_held_out_sessions": macro_f1,
        "mae_delta_degrees_held_out_sessions": mae_delta,
        "training_input_bounds": bounds,
        "confusion_matrix_labels": LABELS,
        "confusion_matrix": confusion_matrix(y_test, predictions, labels=LABELS).tolist(),
        "classification_report": classification_report(y_test, predictions, labels=LABELS, output_dict=True, zero_division=0),
        "note": "Candidate only; recommendations are not applied automatically. Validate on the real process.",
    }
    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Candidato {version}: {len(df)} eventos reais revisados em {df['session_id'].nunique()} sessões")
    print(f"Balanced accuracy={balanced:.3f}; macro F1={macro_f1:.3f}; MAE={mae_delta:.2f} graus")
    print("O candidato só usa dados marcados data_source=real e label_reviewed=true.")
    print("Ele sugere um passo angular e nunca aplica a mudança automaticamente.")


if __name__ == "__main__":
    try:
        main()
    except TrainingSkipped as exc:
        print(f"::notice title=Treinamento real pulado::{exc}")
        sys.exit(0)
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else "?"
        print(f"Erro HTTP ThingsBoard ({code}); revise URL, acesso e segredos.", file=sys.stderr)
        sys.exit(1)
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        print(f"Treinamento interrompido: {exc}", file=sys.stderr)
        sys.exit(1)
