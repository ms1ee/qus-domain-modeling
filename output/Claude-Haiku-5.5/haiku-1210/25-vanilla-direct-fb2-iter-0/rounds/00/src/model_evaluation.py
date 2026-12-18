"""Prediction error metrics, model comparison, sensitivity analysis, latent-period
comparison, isolation strategy analysis and the analysis summary report."""

from __future__ import annotations

import numpy as np
import pandas as pd

from common_utils import get_logger, save_text
from models._validation import merge_config
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from settings import SEIR_DEFAULTS, SPATIAL_DEFAULTS

logger = get_logger()

SENSITIVITY_PARAMS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


# ---------------------------------------------------------------------------
# Prediction errors and model comparison
# ---------------------------------------------------------------------------
def _aligned(observed, predicted):
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("observed and predicted values must be finite")
    return obs, pred


def mse(observed, predicted) -> float:
    obs, pred = _aligned(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted) -> float:
    obs, pred = _aligned(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def prediction_errors(observed, predicted) -> dict:
    return {"MSE": mse(observed, predicted), "MAE": mae(observed, predicted)}


def compare_models(fits: dict, observed: dict) -> list:
    """Compute MSE/MAE of each model for every variable it predicts."""
    rows = []
    for name, fit in fits.items():
        for variable, prediction in fit["predicted"].items():
            if variable not in observed:
                continue
            errors = prediction_errors(observed[variable], prediction)
            rows.append({"model": name, "variable": variable, **errors})
    return rows


def write_model_comparison(path: str, rows: list) -> str:
    lines = ["Model comparison (in-sample prediction errors)", "=" * 60]
    lines.append(f"{'model':<8}{'variable':<10}{'MSE':>22}{'MAE':>22}")
    for row in rows:
        lines.append(
            f"{row['model']:<8}{row['variable']:<10}{row['MSE']:>22.4f}{row['MAE']:>22.4f}"
        )
    for variable in sorted({row["variable"] for row in rows}):
        candidates = [row for row in rows if row["variable"] == variable]
        if candidates:
            best = min(candidates, key=lambda r: r["MSE"])
            lines.append(
                f"Best model for {variable} (lowest MSE): {best['model']} "
                f"(MSE={best['MSE']:.4f}, MAE={best['MAE']:.4f})"
            )
    text = "\n".join(lines) + "\n"
    save_text(path, text, backup=True)
    return text


# ---------------------------------------------------------------------------
# Sensitivity analysis (SEIR)
# ---------------------------------------------------------------------------
def _seir_metrics(config: dict) -> dict:
    model = SEIRModel(config)
    result = model.run_simulation()
    peak_idx = int(np.argmax(result["I"]))
    return {
        "peak_infected": float(result["I"][peak_idx]),
        "peak_day": peak_idx,
        "final_recovered": float(result["R"][-1]),
        "final_attack_rate": float(result["R"][-1] / model.N),
    }


def sensitivity_analysis(base_config=None, params=SENSITIVITY_PARAMS,
                         factors=SENSITIVITY_FACTORS) -> list:
    """Scale each parameter by the given factors and record SEIR outcome metrics."""
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows = []
    for param in params:
        if param not in base:
            raise ValueError(f"unknown sensitivity parameter '{param}'")
        for factor in factors:
            cfg = dict(base)
            cfg[param] = float(base[param]) * factor
            metrics = _seir_metrics(cfg)
            rows.append({"parameter": param, "factor": factor, "value": cfg[param], **metrics})
    return rows


def summarize_sensitivity(rows: list) -> list:
    """Elasticity of peak infection with respect to each parameter (central difference)."""
    lines = ["Sensitivity analysis summary (SEIR)", "=" * 60]
    base_rows = {row["parameter"]: row for row in rows if row["factor"] == 1.0}
    elasticities = {}
    for param in sorted({row["parameter"] for row in rows}):
        group = sorted((r for r in rows if r["parameter"] == param), key=lambda r: r["factor"])
        low, high = group[0], group[-1]
        base_peak = base_rows[param]["peak_infected"]
        if base_peak == 0:
            elasticity = float("nan")
        else:
            rel_out = (high["peak_infected"] - low["peak_infected"]) / base_peak
            rel_in = high["factor"] - low["factor"]
            elasticity = rel_out / rel_in
        elasticities[param] = elasticity
        lines.append(
            f"{param:<8} elasticity of peak infected = {elasticity:+.4f}; "
            f"peak range [{low['peak_infected']:.1f}, {high['peak_infected']:.1f}]"
        )
    finite = {k: v for k, v in elasticities.items() if np.isfinite(v)}
    if finite:
        most = max(finite, key=lambda k: abs(finite[k]))
        lines.append(f"Most influential parameter: {most}")
    return lines


def save_sensitivity(rows: list, summary_lines: list, csv_path: str, summary_path: str) -> None:
    df = pd.DataFrame(rows)
    csv_dir_ok = True
    try:
        import os
        os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
        df.to_csv(csv_path, index=False)
    except OSError as exc:
        csv_dir_ok = False
        logger.error("cannot write sensitivity CSV: %s", exc)
    save_text(summary_path, "\n".join(summary_lines) + "\n", backup=True)
    if csv_dir_ok:
        logger.info("sensitivity analysis written to %s", csv_path)


# ---------------------------------------------------------------------------
# Latent period (incubation) infectiousness
# ---------------------------------------------------------------------------
def compare_latent_period(base_config=None, latent_infectivity: float = 1.0) -> dict:
    """Compare SEIR runs without and with infectiousness during the incubation period."""
    base = merge_config(SEIR_DEFAULTS, base_config)
    scenarios = {
        "without_latent_infectiousness": 0.0,
        "with_latent_infectiousness": float(latent_infectivity),
    }
    results = {}
    for name, eps in scenarios.items():
        cfg = dict(base, E_infectivity=eps)
        model = SEIRModel(cfg)
        res = model.run_simulation()
        peak_idx = int(np.argmax(res["I"]))
        results[name] = {
            "E_infectivity": eps,
            "peak_infected": float(res["I"][peak_idx]),
            "peak_day": peak_idx,
            "final_recovered": float(res["R"][-1]),
            "epidemic_size_fraction": float(res["R"][-1] / model.N),
            "total_ever_infected": float((res["E"] + res["I"] + res["R"])[-1]),
            "R0_basic": float(res["R0_basic"]),
        }
    return results


def write_latent_comparison(path: str, results: dict) -> str:
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 60]
    for name, values in results.items():
        lines.append(name)
        for key, value in values.items():
            lines.append(f"  {key} = {value}")
    base = results.get("without_latent_infectiousness")
    alt = results.get("with_latent_infectiousness")
    if base and alt:
        diff = alt["peak_infected"] - base["peak_infected"]
        lines.append(f"Peak infected difference (with - without): {diff:+.1f}")
    text = "\n".join(lines) + "\n"
    save_text(path, text, backup=True)
    return text


# ---------------------------------------------------------------------------
# Isolation strategies on the spatial model
# ---------------------------------------------------------------------------
def analyze_isolation_strategies(spatial_config, strategies: dict, seeds=(1, 2)) -> dict:
    """Average spatial outcomes over seeds for each isolation strategy."""
    base = merge_config(SPATIAL_DEFAULTS, spatial_config)
    results = {}
    for name, strategy in strategies.items():
        peaks, totals, removed = [], [], []
        for seed in seeds:
            cfg = dict(base, v1=float(strategy["v1"]), v2=float(strategy["v2"]), seed=int(seed))
            res = SpatialBrownianModel(cfg).run_simulation()
            peaks.append(float(res["I"].max()))
            totals.append(float((res["E"] + res["I"] + res["R"])[-1]))
            removed.append(float(res["R"][-1]))
        results[name] = {
            "v1": float(strategy["v1"]),
            "v2": float(strategy["v2"]),
            "mean_peak_infected": float(np.mean(peaks)),
            "mean_total_infected": float(np.mean(totals)),
            "mean_final_recovered": float(np.mean(removed)),
        }
        logger.info("isolation strategy %s: mean total infected %.1f", name,
                    results[name]["mean_total_infected"])
    baseline = results.get("no_isolation")
    if baseline:
        for name, values in results.items():
            ref = baseline["mean_total_infected"]
            values["reduction_vs_no_isolation"] = (
                (ref - values["mean_total_infected"]) / ref if ref > 0 else float("nan")
            )
    return results


# ---------------------------------------------------------------------------
# Analysis summary
# ---------------------------------------------------------------------------
def build_analysis_summary(context: dict) -> str:
    """Assemble the brief analysis report from the results collected in context."""
    lines = ["Analysis summary", "=" * 60, ""]

    lines.append("1. Data and model fit")
    data_info = context.get("data_info")
    if data_info:
        for key, value in data_info.items():
            if key != "match_log":
                lines.append(f"   {key}: {value}")
        for entry in data_info.get("match_log", []):
            lines.append(f"   column match: {entry}")
    else:
        lines.append("   data pipeline not available")
    fits = context.get("fits") or {}
    for name, fit in fits.items():
        lines.append(f"   {name}: RMSE={fit['rmse']:.4f}, converged={fit['converged']}")
    lines.append("")

    lines.append("2. Parameter estimation results")
    for name, fit in fits.items():
        params = ", ".join(f"{k}={v:.5g}" for k, v in fit["parameters"].items())
        lines.append(f"   {name}: {params}")
        if fit["R0"] is not None:
            lines.append(f"   {name}: R0 = {fit['R0']:.4f}")
    if not fits:
        lines.append("   not available")
    lines.append("")

    lines.append("3. Prediction accuracy")
    comparison = context.get("comparison") or []
    for row in comparison:
        lines.append(
            f"   {row['model']} ({row['variable']}): MSE={row['MSE']:.4f}, MAE={row['MAE']:.4f}"
        )
    if not comparison:
        lines.append("   not available")
    lines.append("")

    lines.append("4. Sensitivity analysis")
    for line in context.get("sensitivity_summary") or ["   not available"]:
        lines.append(f"   {line}")
    lines.append("")

    lines.append("5. Latent-period infectiousness")
    latent = context.get("latent")
    if latent:
        for name, values in latent.items():
            lines.append(f"   {name}: peak infected={values['peak_infected']:.1f}, "
                         f"epidemic size={values['epidemic_size_fraction']:.2%}")
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("6. Isolation strategies (spatial model)")
    strategies = context.get("strategies")
    if strategies:
        for name, values in strategies.items():
            reduction = values.get("reduction_vs_no_isolation", float("nan"))
            lines.append(
                f"   {name}: mean total infected={values['mean_total_infected']:.1f}, "
                f"reduction vs no isolation={reduction:.1%}"
            )
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("7. Model comparison conclusions")
    if comparison:
        i_rows = [r for r in comparison if r["variable"] == "I"]
        if i_rows:
            best = min(i_rows, key=lambda r: r["MSE"])
            lines.append(f"   Best model for active infections: {best['model']} "
                         f"(MSE={best['MSE']:.4f})")
    if strategies:
        best_strategy = min(strategies, key=lambda k: strategies[k]["mean_total_infected"])
        lines.append(f"   Most effective isolation strategy: {best_strategy}")
    lines.append("")

    lines.append("Run status")
    for label, ok in (context.get("status") or {}).items():
        lines.append(f"   {label}: {'OK' if ok else 'FAILED'}")
    return "\n".join(lines) + "\n"
