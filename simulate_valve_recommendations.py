"""Simulação física parametrizada para testar recomendações de ângulo de válvula.

Todos os exemplos são sintéticos. O modelo hidráulico, seus intervalos e os
rótulos ficam explícitos para revisão; não há geração de texto por LLM.
"""

import json
import math
import random
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import balanced_accuracy_score, classification_report, confusion_matrix, f1_score, mean_absolute_error
from sklearn.model_selection import GroupShuffleSplit
from sklearn.tree import DecisionTreeClassifier

SEED = 20261113
SESSION_COUNT = 120
EVENTS_PER_SESSION = 60
ANGLE_MIN_DEG = 0.0
ANGLE_MAX_DEG = 90.0
REFERENCE_PRESSURE_BAR = 1.0
ANGLE_STEPS_DEG = [-5, -2, -1, 0, 1, 2, 5]
ACTION_NAMES = {
    -5: "close_5", -2: "close_2", -1: "close_1",
    0: "hold",
    1: "open_1", 2: "open_2", 5: "open_5",
}
ACTION_DELTAS = {name: delta for delta, name in ACTION_NAMES.items()}
FEATURES = ["flow_ratio", "flow_std_ratio", "target_flow_lpm", "valve_angle_deg", "duration_prev_s"]


def flow_at_angle(angle_deg, pressure_bar, capacity_lpm, curve_exponent):
    """Approx. q = Cv(angle) * sqrt(DeltaP); Cv(angle) uses a parametric curve."""
    opening = max(0.0, min(1.0, angle_deg / ANGLE_MAX_DEG))
    cv_fraction = opening ** curve_exponent
    pressure_factor = math.sqrt(max(0.01, pressure_bar) / REFERENCE_PRESSURE_BAR)
    return max(0.0, capacity_lpm * cv_fraction * pressure_factor)


def flow_after_step(current_flow, target_flow_at_angle, tau_s, horizon_s):
    """First-order response: q(t)=q_inf+(q0-q_inf)*exp(-t/tau)."""
    tau_s = max(0.1, tau_s)
    return target_flow_at_angle + (current_flow - target_flow_at_angle) * math.exp(-horizon_s / tau_s)


def select_simulated_action(current_flow, target_flow, angle_deg, pressure_bar,
                            capacity_lpm, curve_exponent, tau_s, duration_prev_s):
    """Choose the bounded angle step with the lowest simulated next-flow cost."""
    if duration_prev_s < 3.0:
        return "hold"

    horizon_s = 5.0
    target_tolerance = 0.02 * target_flow
    if abs(current_flow - target_flow) <= target_tolerance:
        return "hold"

    candidates = []
    for delta in ANGLE_STEPS_DEG:
        new_angle = angle_deg + delta
        if not ANGLE_MIN_DEG <= new_angle <= ANGLE_MAX_DEG:
            continue
        final_flow = flow_after_step(
            current_flow,
            flow_at_angle(new_angle, pressure_bar, capacity_lpm, curve_exponent),
            tau_s,
            horizon_s,
        )
        normalized_error = abs(final_flow - target_flow) / max(target_flow, 0.1)
        overshoot = max(0.0, final_flow - target_flow) / max(target_flow, 0.1)
        move_cost = 0.025 * abs(delta) / 5.0
        cost = normalized_error + 0.25 * overshoot + move_cost
        candidates.append((cost, abs(delta), delta))

    if not candidates:
        return "hold"
    best_delta = min(candidates)[2]
    no_change_cost = next((cost for cost, _, delta in candidates if delta == 0), float("inf"))
    best_cost = min(candidates)[0]
    if best_delta != 0 and best_cost >= no_change_cost - 0.005:
        return "hold"
    return ACTION_NAMES[best_delta]


def generate_sessions():
    rng = random.Random(SEED)
    np_rng = np.random.default_rng(SEED)
    records = []
    for session_n in range(SESSION_COUNT):
        session_id = f"SIM-VALVE-{SEED}-{session_n + 1:04d}"

        # Bench targets leave headroom below the nominal YF-S201 upper limit;
        # industrial targets form a separate hypothetical scenario, not a sensor claim.
        if session_n % 2 == 0:
            profile = "bench_yfs201_range"
            target_flow = rng.uniform(1.0, 12.0)
        else:
            profile = "industrial_scenario_only"
            target_flow = rng.uniform(1000.0 / 60.0, 5000.0 / 60.0)

        pressure_bar = rng.uniform(0.35, 2.5)
        capacity_lpm = target_flow * rng.uniform(1.10, 1.80) / math.sqrt(pressure_bar / REFERENCE_PRESSURE_BAR)
        curve_exponent = rng.uniform(1.0, 2.8)
        tau_s = rng.uniform(0.5, 8.0)
        noise_cv = rng.uniform(0.01, 0.06)
        disturbance = rng.uniform(-0.04, 0.04)
        target_angle = ANGLE_MAX_DEG * (
            target_flow / (capacity_lpm * math.sqrt(pressure_bar / REFERENCE_PRESSURE_BAR))
        ) ** (1.0 / curve_exponent)
        target_angle = max(2.0, min(88.0, target_angle))

        for event_n in range(EVENTS_PER_SESSION):
            # Explore around the operating point as well as across the full
            # angle range. Hidden parameters vary by session to test robustness.
            if event_n % 4 == 0:
                angle = rng.uniform(2.0, 88.0)
            else:
                angle = max(1.0, min(89.0, target_angle + rng.uniform(-22.0, 22.0)))

            previous_angle = max(0.0, min(90.0, angle + rng.uniform(-8.0, 8.0)))
            previous_steady = flow_at_angle(previous_angle, pressure_bar, capacity_lpm, curve_exponent)
            current_steady = flow_at_angle(angle, pressure_bar, capacity_lpm, curve_exponent)
            duration_prev_s = rng.uniform(0.5, 300.0)
            current_true = flow_after_step(previous_steady, current_steady, tau_s, duration_prev_s)
            current_true = max(0.0, current_true * (1.0 + disturbance))

            measured_flow = max(0.0, current_true * (1.0 + np_rng.normal(0.0, noise_cv)))
            flow_std = max(0.002, measured_flow * noise_cv * rng.uniform(0.35, 1.4))
            action = select_simulated_action(
                measured_flow, target_flow, angle, pressure_bar, capacity_lpm,
                curve_exponent, tau_s, duration_prev_s,
            )

            records.append({
                "session_id": session_id,
                "event": "regime_change",
                "profile": profile,
                "flow_mean_lpm": round(measured_flow, 4),
                "flow_std_lpm": round(flow_std, 4),
                "target_flow_lpm": round(target_flow, 4),
                "flow_ratio": round(measured_flow / max(target_flow, 0.1), 5),
                "flow_std_ratio": round(flow_std / max(target_flow, 0.1), 5),
                "valve_angle_deg": round(angle, 3),
                "pressure_bar_simulated": round(pressure_bar, 4),
                "valve_curve_exponent_simulated": round(curve_exponent, 4),
                "response_tau_s_simulated": round(tau_s, 4),
                "duration_prev_s": round(duration_prev_s, 3),
                "recommended_action_simulated": action,
                "recommended_delta_deg_simulated": ACTION_DELTAS[action],
                "label_source": "counterfactual_physics_simulation",
                "simulation_seed": SEED,
            })
    return pd.DataFrame(records)


def js_string(value):
    return json.dumps(str(value), ensure_ascii=True)


def emit_tree_node(model, node, indent=2):
    tree = model.tree_
    pad = " " * indent
    left, right = tree.children_left[node], tree.children_right[node]
    if left == right:
        counts = tree.value[node][0].astype(float)
        total = counts.sum()
        probabilities = counts / total if total else counts
        index = int(probabilities.argmax())
        label = str(model.classes_[index])
        return f"{pad}return {{action: {js_string(label)}, support: {probabilities[index]:.6f}}};"
    feature = FEATURES[int(tree.feature[node])]
    threshold = float(tree.threshold[node])
    return (
        f"{pad}if (x[{js_string(feature)}] <= {threshold:.9f}) {{\n"
        + emit_tree_node(model, left, indent + 2) + "\n"
        + f"{pad}}} else {{\n"
        + emit_tree_node(model, right, indent + 2) + "\n"
        + f"{pad}}}"
    )


def make_simulation_js(model, version):
    return f"""// SIMULAÇÃO APENAS. Não instalar para controle real de válvula.
// A recomendação só é emitida para entradas dentro do envelope usado na simulação.
function predictValveSimulation(x) {{
{emit_tree_node(model, 0, 2)}
}}
var flowRatio = Number(msg.flow_ratio);
var flowStdRatio = Number(msg.flow_std_ratio);
var target = Number(msg.target_flow_lpm);
var angle = Number(msg.valve_angle_deg);
var duration = Number(msg.duration_prev_s);
if (![flowRatio, flowStdRatio, target, angle, duration].every(Number.isFinite) ||
    flowRatio < 0 || flowRatio > 2.5 || flowStdRatio < 0 || flowStdRatio > 0.2 ||
    target < 1 || target > 83.3334 || angle < 0 || angle > 90 || duration < 0 || duration > 300) {{
  return {{msg: {{recommendation: 'abstain', delta_angle_deg: 0, applied: false,
                 reason: 'outside_simulation_envelope', simulation_only: true}}, metadata: metadata, msgType: msgType}};
}}
var prediction = predictValveSimulation({{
  flow_ratio: flowRatio, flow_std_ratio: flowStdRatio, target_flow_lpm: target,
  valve_angle_deg: angle, duration_prev_s: duration
}});
var delta = {{close_5: -5, close_2: -2, close_1: -1, hold: 0,
              open_1: 1, open_2: 2, open_5: 5}}[prediction.action];
return {{msg: {{recommendation: prediction.action, delta_angle_deg: delta,
               support: prediction.support, model_version: {js_string(version)},
               applied: false, simulation_only: true}}, metadata: metadata, msgType: msgType}};
"""


def main():
    df = generate_sessions()
    X = df[FEATURES]
    y = df["recommended_action_simulated"]
    groups = df["session_id"]
    split = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=SEED)
    train_idx, test_idx = next(split.split(X, y, groups))
    X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
    y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

    model = DecisionTreeClassifier(
        max_depth=7,
        min_samples_leaf=12,
        class_weight="balanced",
        random_state=SEED,
    )
    model.fit(X_train, y_train)
    predictions = model.predict(X_test)
    version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path("artifacts_valve_simulation")
    out.mkdir(exist_ok=True)
    df.to_csv(out / "DADOS_SINTETICOS_NAO_REAIS.csv", index=False)
    (out / "MODELO_SIMULACAO_NAO_INSTALAR.js").write_text(
        make_simulation_js(model, f"SIM-{version}"), encoding="utf-8"
    )

    labels = sorted(ACTION_DELTAS)
    predicted_delta = [ACTION_DELTAS[str(item)] for item in predictions]
    actual_delta = [ACTION_DELTAS[str(item)] for item in y_test]
    counts = y.value_counts()
    metrics = {
        "model_version": f"SIM-{version}",
        "data_source": "synthetic_physics_simulation_only",
        "seed": SEED,
        "sessions": int(df["session_id"].nunique()),
        "synthetic_events": int(len(df)),
        "profiles": {str(k): int(v) for k, v in df["profile"].value_counts().items()},
        "features": FEATURES,
        "target": "recommended_action_simulated",
        "action_counts": {a: int(counts.get(a, 0)) for a in ACTION_DELTAS},
        "balanced_accuracy_held_out_sessions": float(balanced_accuracy_score(y_test, predictions)),
        "macro_f1_held_out_sessions": float(f1_score(y_test, predictions, labels=list(ACTION_DELTAS), average="macro", zero_division=0)),
        "mae_delta_degrees_held_out_sessions": float(mean_absolute_error(actual_delta, predicted_delta)),
        "confusion_matrix_labels": list(ACTION_DELTAS),
        "confusion_matrix": confusion_matrix(y_test, predictions, labels=list(ACTION_DELTAS)).tolist(),
        "classification_report": classification_report(y_test, predictions, labels=list(ACTION_DELTAS), output_dict=True, zero_division=0),
        "model_assumptions": {
            "steady_state_flow": "capacity_lpm * (angle_deg/90)^curve_exponent * sqrt(pressure_bar/1_bar)",
            "dynamic_response": "first_order_lag with per-session tau between 0.5 and 8 seconds",
            "action_set_degrees": ANGLE_STEPS_DEG,
            "action_label": "candidate angle step minimizing simulated 5-second flow error, overshoot, and movement cost",
            "noise_cv_range": [0.01, 0.06],
        },
        "warnings": [
            "This is a parameterized simulation, not measured equipment data.",
            "Valve type, Cv curve, pressure range, lag, noise, and cost weights must be calibrated against the real setup.",
            "Synthetic test metrics do not establish real-world accuracy or safety.",
            "The YF-S201 measurement range is not extended by simulating industrial flow values.",
        ],
    }
    (out / "METRICAS_SIMULACAO.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Gerei {len(df)} eventos sintéticos em {df['session_id'].nunique()} sessões.")
    print("Rótulos: fechar/abrir 1, 2 ou 5 graus, ou manter; definidos por busca de ações no simulador físico parametrizado.")
    print("Treino e validação usam sessões separadas. Este resultado NÃO representa precisão real.")
    print(f"MAE simulado={metrics['mae_delta_degrees_held_out_sessions']:.2f} graus; balanced accuracy={metrics['balanced_accuracy_held_out_sessions']:.3f}.")


if __name__ == "__main__":
    main()
