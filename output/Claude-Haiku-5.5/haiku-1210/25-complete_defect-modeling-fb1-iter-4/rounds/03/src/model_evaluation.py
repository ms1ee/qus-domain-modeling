"""Model evaluation: prediction errors, sensitivity analysis and latent-period study."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Union

import numpy as np
import pandas as pd

from models.base import merge_config
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")
PERTURBATIONS = (-0.2, -0.1, 0.1, 0.2)
ELASTICITY_DELTA = 0.1


@dataclass
class PredictionError:
    """A prediction error metric for one model and one variable."""

    model: str
    variable: str
    metric_name: str
    value: float


def _as_pair(observed: Sequence[float], predicted: Sequence[float]) -> tuple:
    """Return aligned float arrays after checking their lengths.

    Raises:
        ValueError: if the lengths differ or are zero.
    """
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must have equal non-zero length")
    return obs, pred


def mean_squared_error(observed: Sequence[float], predicted: Sequence[float]) -> float:
    """Mean squared error (MSE)."""
    obs, pred = _as_pair(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed: Sequence[float], predicted: Sequence[float]) -> float:
    """Mean absolute error (MAE)."""
    obs, pred = _as_pair(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def evaluate_predictions(
    observed: Mapping[str, Sequence[float]],
    predictions: Mapping[str, Mapping[str, Sequence[float]]],
) -> List[PredictionError]:
    """Compute MSE and MAE for every model and every variable they predict.

    Raises:
        ValueError: if no comparable model/variable pair exists.
    """
    errors: List[PredictionError] = []
    for model_name, model_pred in predictions.items():
        for variable, obs_series in observed.items():
            if variable not in model_pred:
                continue
            errors.append(PredictionError(
                model_name, variable, "MSE",
                mean_squared_error(obs_series, model_pred[variable]),
            ))
            errors.append(PredictionError(
                model_name, variable, "MAE",
                mean_absolute_error(obs_series, model_pred[variable]),
            ))
    if not errors:
        raise ValueError("no comparable model/variable pairs for prediction error evaluation")
    return errors


def best_model_by_variable(errors: Sequence[PredictionError], metric: str = "MSE") -> Dict[str, str]:
    """Return the model with the smallest value of ``metric`` for each variable."""
    best: Dict[str, tuple] = {}
    for item in errors:
        if item.metric_name != metric:
            continue
        current = best.get(item.variable)
        if current is None or item.value < current[1]:
            best[item.variable] = (item.model, item.value)
    return {variable: model for variable, (model, _) in best.items()}


def write_model_comparison(
    path: Union[str, Path],
    errors: Sequence[PredictionError],
    fit_lines: Sequence[str] = (),
) -> Path:
    """Write the prediction accuracy table and the comparison conclusions.

    Raises:
        OSError: if the file cannot be written.
    """
    lines = ["Model comparison: prediction errors against Hubei Province data", ""]
    lines.extend(fit_lines)
    if fit_lines:
        lines.append("")
    lines.append("model\tvariable\tMSE\tMAE")
    table: Dict[tuple, Dict[str, float]] = {}
    for item in errors:
        table.setdefault((item.model, item.variable), {})[item.metric_name] = item.value
    for (model, variable), metrics in table.items():
        lines.append(
            f"{model}\t{variable}\t{metrics.get('MSE', float('nan')):.6g}"
            f"\t{metrics.get('MAE', float('nan')):.6g}"
        )
    lines.append("")
    best = best_model_by_variable(errors, "MSE")
    lines.append("Conclusion (smaller MSE is better):")
    for variable, model in sorted(best.items()):
        lines.append(f"  variable {variable}: best predictive accuracy by {model}")
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {target}: {exc}") from exc
    return target


def epidemic_metrics(result: Mapping[str, np.ndarray]) -> Dict[str, float]:
    """Peak infection size, peak day and final sizes of a SEIR run."""
    infectious = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infected": float(infectious[peak_index]),
        "peak_day": float(time[peak_index]),
        "final_recovered": float(result["R"][-1]),
        "final_susceptible": float(result["S"][-1]),
    }


def run_sensitivity_analysis(
    base_config: Mapping[str, Any] = None,
    scenario: str = "PRD_default",
    parameters: Sequence[str] = SENSITIVITY_PARAMETERS,
    perturbations: Sequence[float] = PERTURBATIONS,
) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by (1 + perturbation); the baseline run is
    included as parameter "none".

    Raises:
        ValueError: if a requested parameter does not exist or is invalid.
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows: List[Dict[str, Any]] = []
    base_metrics = epidemic_metrics(SEIRModel(base).run_simulation())
    rows.append({
        "scenario": scenario, "parameter": "none", "base_value": float("nan"),
        "perturbation": 0.0, "perturbed_value": float("nan"), **base_metrics,
    })
    for name in parameters:
        if name not in base:
            raise ValueError(f"unknown sensitivity parameter: {name}")
        base_value = float(base[name])
        for pert in perturbations:
            cfg = dict(base)
            perturbed = base_value * (1.0 + pert)
            cfg[name] = perturbed
            metrics = epidemic_metrics(SEIRModel(cfg).run_simulation())
            rows.append({
                "scenario": scenario, "parameter": name, "base_value": base_value,
                "perturbation": float(pert), "perturbed_value": perturbed, **metrics,
            })
    return pd.DataFrame(rows)


def write_sensitivity_csv(df: pd.DataFrame, path: Union[str, Path]) -> Path:
    """Write the sensitivity table as CSV.

    Raises:
        ValueError: if the table is empty.
        OSError: if the file cannot be written.
    """
    if df is None or df.empty:
        raise ValueError("sensitivity table is empty")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        df.to_csv(target, index=False, float_format="%.6g")
    except OSError as exc:
        raise OSError(f"cannot write {target}: {exc}") from exc
    return target


def compute_elasticities(df: pd.DataFrame, delta: float = ELASTICITY_DELTA) -> List[Dict[str, Any]]:
    """Central-difference elasticities of the outputs with respect to each parameter.

    elasticity = (relative change of output) / (relative change of parameter)
    """
    records: List[Dict[str, Any]] = []
    for scenario in df["scenario"].unique():
        sub = df[df["scenario"] == scenario]
        base_row = sub[sub["parameter"] == "none"].iloc[0]
        for parameter in sub["parameter"].unique():
            if parameter == "none":
                continue
            rows = sub[sub["parameter"] == parameter]
            plus = rows[np.isclose(rows["perturbation"].to_numpy(), delta)]
            minus = rows[np.isclose(rows["perturbation"].to_numpy(), -delta)]
            base_value = float(rows["base_value"].iloc[0])
            for metric in ("peak_infected", "final_recovered"):
                base_metric = float(base_row[metric])
                if plus.empty or minus.empty or base_metric == 0.0 or base_value == 0.0:
                    value = float("nan")
                else:
                    d_metric = float(plus[metric].iloc[0]) - float(minus[metric].iloc[0])
                    d_param = (float(plus["perturbed_value"].iloc[0])
                               - float(minus["perturbed_value"].iloc[0])) / base_value
                    value = (d_metric / base_metric) / d_param if d_param != 0 else float("nan")
                records.append({
                    "scenario": scenario, "parameter": parameter,
                    "metric": metric, "elasticity": value,
                })
    return records


def write_sensitivity_summary(df: pd.DataFrame, path: Union[str, Path]) -> Path:
    """Write a textual summary ranking parameters by absolute elasticity.

    Raises:
        ValueError: if the table is empty.
        OSError: if the file cannot be written.
    """
    if df is None or df.empty:
        raise ValueError("sensitivity table is empty")
    records = compute_elasticities(df)
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Central difference with +/-{ELASTICITY_DELTA * 100:.0f}% perturbations.",
        "Elasticity = (relative change of output) / (relative change of parameter).",
        "",
    ]
    for scenario in df["scenario"].unique():
        lines.append(f"Scenario: {scenario}")
        scenario_records = [r for r in records if r["scenario"] == scenario]
        for metric in ("peak_infected", "final_recovered"):
            subset = [r for r in scenario_records if r["metric"] == metric]
            finite = [r for r in subset if np.isfinite(r["elasticity"])]
            ranked = sorted(finite, key=lambda r: abs(r["elasticity"]), reverse=True)
            lines.append(f"  output {metric} (most influential first):")
            if not ranked:
                lines.append("    no finite elasticities (baseline output is zero)")
            for item in ranked:
                lines.append(f"    {item['parameter']}: elasticity {item['elasticity']:.4g}")
        lines.append("")
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {target}: {exc}") from exc
    return target


def compare_latent_infectiousness(
    base_config: Mapping[str, Any] = None,
    beta_scenarios: Mapping[str, float] = None,
    infectivity: float = 1.0,
) -> List[Dict[str, Any]]:
    """Compare SEIR runs without and with infectiousness during the incubation period.

    Args:
        base_config: SEIR configuration overrides.
        beta_scenarios: mapping scenario name -> beta value.
        infectivity: relative infectiousness of exposed individuals in the
            "with latent infectiousness" case (1.0 = same as infectious).

    Raises:
        ValueError: if infectivity is negative or a run is invalid.
    """
    if infectivity < 0:
        raise ValueError("infectivity must be non-negative")
    scenarios = beta_scenarios or {"PRD_default": SEIR_DEFAULTS["beta"]}
    records: List[Dict[str, Any]] = []
    for scenario, beta in scenarios.items():
        for label, factor in (
            ("without_latent_infectiousness", 0.0),
            ("with_latent_infectiousness", float(infectivity)),
        ):
            cfg = merge_config(SEIR_DEFAULTS, base_config)
            cfg.update({"beta": float(beta), "latent_infectivity": factor})
            model = SEIRModel(cfg)
            result = model.run_simulation()
            metrics = epidemic_metrics(result)
            records.append({
                "scenario": scenario,
                "beta": float(beta),
                "case": label,
                "latent_infectivity": factor,
                "peak_infected": metrics["peak_infected"],
                "peak_day": metrics["peak_day"],
                "attack_size": float(model.N - result["S"][-1]),
                "final_recovered": metrics["final_recovered"],
            })
    return records


def write_latent_period_comparison(
    path: Union[str, Path], records: Sequence[Dict[str, Any]]
) -> Path:
    """Write the latent-period comparison table and differences.

    Raises:
        ValueError: if there are no records.
        OSError: if the file cannot be written.
    """
    if not records:
        raise ValueError("no latent period records to write")
    lines = [
        "Latent period comparison: SEIR with and without infectiousness during incubation",
        "",
        "scenario\tbeta\tcase\tlatent_infectivity\tpeak_infected\tpeak_day"
        "\tattack_size\tfinal_recovered",
    ]
    for rec in records:
        lines.append(
            f"{rec['scenario']}\t{rec['beta']:.6g}\t{rec['case']}"
            f"\t{rec['latent_infectivity']:.6g}\t{rec['peak_infected']:.6g}"
            f"\t{rec['peak_day']:.6g}\t{rec['attack_size']:.6g}"
            f"\t{rec['final_recovered']:.6g}"
        )
    lines.append("")
    lines.append("Differences (with minus without latent infectiousness):")
    scenarios = []
    for rec in records:
        if rec["scenario"] not in scenarios:
            scenarios.append(rec["scenario"])
    for scenario in scenarios:
        without = [r for r in records if r["scenario"] == scenario
                   and r["case"] == "without_latent_infectiousness"]
        with_latent = [r for r in records if r["scenario"] == scenario
                       and r["case"] == "with_latent_infectiousness"]
        if not without or not with_latent:
            continue
        diff_peak = with_latent[0]["peak_infected"] - without[0]["peak_infected"]
        diff_attack = with_latent[0]["attack_size"] - without[0]["attack_size"]
        lines.append(
            f"  {scenario}: peak_infected {diff_peak:+.6g}, attack_size {diff_attack:+.6g}"
        )
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {target}: {exc}") from exc
    return target
