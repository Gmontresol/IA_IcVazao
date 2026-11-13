import json
import math
import os
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from sklearn.metrics import balanced_accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.tree import DecisionTreeClassifier

ACTIONS = ["increase", "decrease", "hold"]
FEATURES = ["flow_mean_lpm", "flow_std_lpm", "target_min_lpm",
            "target_max_lpm", "duration_prev_s"]
KEYS = ["session_id", "event", *FEATURES, "correct_action"]
DAY_MS = 86_400_000
DAILY_LIMIT = 5000


class TrainingSkipped(Exception):
    """O job não tem dados suficientes para treinar um candidato válido."""


def integer_env(name, default):
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} deve ser inteiro.") from exc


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
    first_ms = now_ms - lookback_days * DAY_MS
    cursor = first_ms
    day_frames = []

    while cursor <= now_ms:
        end = min(cursor + DAY_MS - 1, now_ms)
        response = session.get(
            f"{base}/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries",
            params={
                "keys": ",".join(KEYS),
                "startTs": cursor,
                "endTs": end,
                "limit": DAILY_LIMIT,
                "agg": "NONE",
                "orderBy": "ASC",
            },
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        frame = None
        for key in KEYS:
            points = payload.get(key, [])
            if len(points) >= DAILY_LIMIT:
                warnings.warn(f"{key} atingiu o limite diário de {DAILY_LIMIT} pontos.")
            if points:
                part = pd.DataFrame(
                    [{"ts": int(p["ts"]), key: p.get("value")} for p in points]
                )
                frame = part if frame is None else frame.merge(part, on="ts", how="outer")
        if frame is not None:
            day_frames.append(frame)
        cursor = end + 1

    if not day_frames:
        return pd.DataFrame()
    return pd.concat(day_frames, ignore_index=True).drop_duplicates("ts").sort_values("ts")


def prepare_data(raw):
    required = ["ts", *KEYS]
    missing = [key for key in required if key not in raw.columns]
    if missing:
        raise TrainingSkipped(
            "Ainda faltam campos no ThingsBoard: " + ", ".join(missing)
            + ". O firmware precisa registrar eventos rotulados antes do treinamento."
        )

    df = raw.copy()
    df["event"] = df["event"].astype(str).str.strip().str.lower()
    df = df[df["event"] == "regime_change"].copy()
    for feature in FEATURES:
        df[feature] = pd.to_numeric(df[feature], errors="coerce")
    df["session_id"] = df["session_id"].astype(str).str.strip()
    df["correct_action"] = df["correct_action"].astype(str).str.strip().str.lower()
    df = df.dropna(subset=["ts", "session_id", "correct_action", *FEATURES])
    df = df[df["correct_action"].isin(ACTIONS)].copy()
    df = df[df["target_max_lpm"] > df["target_min_lpm"]]
    if df.empty:
        raise TrainingSkipped(
            "Não há eventos regime_change com rótulos válidos no período consultado."
        )
    return df


def js_string(value):
    return json.dumps(str(value), ensure_ascii=True)


def emit_node(model, node, indent=2):
    tree = model.tree_
    pad = " " * indent
    left, right = tree.children_left[node], tree.children_right[node]
    if left == right:
        values = tree.value[node][0].astype(float)
        total = values.sum()
        probs = values / total if total else values
        index = int(probs.argmax())
        return f"{pad}return {{action: {js_string(model.classes_[index])}, confidence: {probs[index]:.6f}}};"
    feature = FEATURES[int(tree.feature[node])]
    threshold = float(tree.threshold[node])
    return (
        f"{pad}if (x[{js_string(feature)}] <= {threshold:.9f}) {{\n"
        + emit_node(model, left, indent + 2) + "\n"
        + f"{pad}}} else {{\n"
        + emit_node(model, right, indent + 2) + "\n"
        + f"{pad}}}"
    )


def make_js(model, version):
    tree_code = emit_node(model, 0, 2)
    return f"""// Candidato treinado em {version}. Revise metrics.json antes de publicar.
function predictFlowModel(x) {{
{tree_code}
}}
var mean = Number(msg.flow_mean_lpm);
var std = Number(msg.flow_std_lpm);
var minFlow = Number(msg.target_min_lpm);
var maxFlow = Number(msg.target_max_lpm);
var duration = Number(msg.duration_prev_s);
if (isNaN(mean) || isNaN(std) || isNaN(minFlow) || isNaN(maxFlow) ||
    isNaN(duration) || maxFlow <= minFlow || std < 0 || duration < 0) {{
  throw 'Dados invalidos para o modelo de vazao';
}}
var prediction = predictFlowModel({{
  flow_mean_lpm: mean, flow_std_lpm: std,
  target_min_lpm: minFlow, target_max_lpm: maxFlow,
  duration_prev_s: duration
}});
var result = {{
  method: 'flowRecommendation',
  params: {{action: prediction.action, confidence: prediction.confidence,
            reason: 'decision_tree_model'}},
  action: prediction.action,
  confidence: prediction.confidence,
  algorithm: 'decision-tree-v1',
  model_version: {js_string(version)},
  applied: false
}};
return {{msg: result, metadata: metadata, msgType: msgType}};
"""


def main():
    device_id = os.getenv("TB_DEVICE_ID", "").strip()
    if not device_id:
        raise RuntimeError("Configure TB_DEVICE_ID.")
    lookback = integer_env("TRAINING_LOOKBACK_DAYS", 90)
    min_samples = integer_env("MIN_TRAINING_SAMPLES", 60)
    min_per_action = integer_env("MIN_SAMPLES_PER_ACTION", 10)
    min_sessions = integer_env("MIN_SESSIONS", 4)

    base, session = thingsboard_session()
    raw = fetch_history(base, session, device_id, lookback)
    if raw.empty:
        raise TrainingSkipped("Nenhuma telemetria encontrada no período consultado.")
    df = prepare_data(raw)
    if len(df) < min_samples:
        raise TrainingSkipped(f"Há {len(df)} exemplos rotulados; mínimo: {min_samples}.")
    counts = df["correct_action"].value_counts()
    lacking = [a for a in ACTIONS if counts.get(a, 0) < min_per_action]
    if lacking:
        detail = ", ".join(f"{a}={counts.get(a, 0)}" for a in ACTIONS)
        raise TrainingSkipped(f"Poucos exemplos por ação ({detail}); mínimo por ação: {min_per_action}.")
    if df["session_id"].nunique() < min_sessions:
        raise TrainingSkipped(f"São necessárias {min_sessions} sessões diferentes.")

    X, y, groups = df[FEATURES], df["correct_action"], df["session_id"]
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42)
    train_idx, test_idx = next(splitter.split(X, y, groups))
    X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
    y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
    if set(y_train.unique()) != set(ACTIONS):
        raise TrainingSkipped("A divisão por sessões deixou uma ação fora do treino; colete mais sessões rotuladas.")

    model = DecisionTreeClassifier(
        max_depth=4,
        min_samples_leaf=max(3, math.ceil(len(X_train) * 0.03)),
        class_weight="balanced",
        random_state=42,
    )
    model.fit(X_train, y_train)
    pred = model.predict(X_test)
    balanced = float(balanced_accuracy_score(y_test, pred))
    macro_f1 = float(f1_score(y_test, pred, labels=ACTIONS, average="macro", zero_division=0))
    report = classification_report(y_test, pred, labels=ACTIONS, output_dict=True, zero_division=0)
    matrix = confusion_matrix(y_test, pred, labels=ACTIONS).tolist()

    version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path("artifacts")
    out.mkdir(exist_ok=True)
    (out / "ThingsBoard_Modelo_Vazao.js").write_text(make_js(model, version), encoding="utf-8")
    metrics = {
        "model_version": version,
        "lookback_days": lookback,
        "labeled_events": int(len(df)),
        "sessions": int(df["session_id"].nunique()),
        "features": FEATURES,
        "target": "correct_action",
        "action_counts": {a: int(counts.get(a, 0)) for a in ACTIONS},
        "balanced_accuracy": balanced,
        "macro_f1": macro_f1,
        "confusion_matrix_labels": ACTIONS,
        "confusion_matrix": matrix,
        "classification_report": report,
        "note": "Confidence da folha não é probabilidade calibrada. Revise antes de instalar.",
    }
    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Candidato {version}: {len(df)} eventos em {df['session_id'].nunique()} sessões")
    print(f"Balanced accuracy={balanced:.3f}; macro F1={macro_f1:.3f}")
    print("Arquivos em artifacts/. O workflow não substitui automaticamente o modelo ativo.")


if __name__ == "__main__":
    try:
        main()
    except TrainingSkipped as exc:
        # Sem dados rotulados é uma condição esperada no início do projeto.
        # Status 0 mantém o workflow verde, mas nenhum modelo é criado.
        print(f"::notice title=Treinamento pulado::{exc}")
        sys.exit(0)
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else "?"
        print(f"Erro HTTP ThingsBoard ({code}); revise URL, acesso e segredos.", file=sys.stderr)
        sys.exit(1)
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        print(f"Treinamento interrompido: {exc}", file=sys.stderr)
        sys.exit(1)
