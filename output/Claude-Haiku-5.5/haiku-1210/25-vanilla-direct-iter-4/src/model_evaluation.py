"""Sensitivity analysis, prediction error metrics, model comparison, latent-period
and isolation comparison studies."""
import logging

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)

SPATIAL_STRATEGIES = (
    ("no isolation", 0.0, 0.0),
    ("exposed isolation only", 1 / 5, 0.0),
    ("infectious isolation only", 0.0, 1 / 3),
    ("both isolation strategies", 1 / 5, 1 / 3),
)


def compute_error_metrics(observed, predicted):
    """Return MSE and MAE between observed and predicted arrays."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if observed.shape != predicted.shape:
        raise ValueError(f"shape mismatch: observed {observed.shape} vs predicted {predicted.shape}")
    if observed.size == 0:
        raise ValueError("cannot compute error metrics on empty arrays")
    diff = predicted - observed
    return {"MSE": float(np.mean(diff ** 2)), "MAE": float(np.mean(np.abs(diff)))}


def epidemic_metrics(time, infected, removed, population):
    """Peak infected, peak day and final attack rate of a trajectory."""
    peak_index = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_index]),
        "peak_day": float(time[peak_index]),
        "final_attack_rate": float(removed[-1] / population),
    }


def _log_elasticity(values, factors):
    """Log-log slope of a response against a parameter multiplier."""
    values = np.asarray(values, dtype=float)
    factors = np.asarray(factors, dtype=float)
    valid = (values > 0) & (factors > 0)
    if valid.sum() < 2:
        return float("nan")
    slope, _ = np.polyfit(np.log(factors[valid]), np.log(values[valid]), 1)
    return float(slope)


def run_sensitivity_analysis(csv_path, summary_path, seir_config, sir_config, factors):
    """Vary each parameter by the given factors and record epidemic outcomes.

    Writes a CSV table and a summary with log-log elasticities of peak infection.
    """
    rows = []
    specs = [
        ("SEIR", seir_config, ("beta", "sigma", "gamma", "r"), SEIRModel),
        ("SIR", sir_config, ("beta", "gamma"), SIRModel),
    ]
    for model_name, base, params, model_cls in specs:
        for param in params:
            for factor in factors:
                cfg = dict(base)
                cfg[param] = base[param] * factor
                model = model_cls(cfg)
                result = model.run_simulation()
                metrics = epidemic_metrics(result["time"], result["I"], result["R"], model.N)
                row = {
                    "model": model_name,
                    "parameter": param,
                    "factor": factor,
                    "value": cfg[param],
                    **metrics,
                }
                row["R0"] = result.get("R0_basic", model.basic_reproduction_number
                                       if hasattr(model, "basic_reproduction_number") else np.nan)
                rows.append(row)

    frame = pd.DataFrame(rows)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(csv_path, index=False)

    lines = ["Sensitivity analysis summary", "", "Elasticity of peak infected count (log-log slope):"]
    for model_name in ("SEIR", "SIR"):
        for param in ("beta", "sigma", "gamma", "r"):
            subset = frame[(frame["model"] == model_name) & (frame["parameter"] == param)]
            if subset.empty:
                continue
            elasticity = _log_elasticity(subset["peak_I"], subset["factor"])
            lines.append(f"  {model_name} {param}: {elasticity:.4f}")
    lines.append("")
    lines.append("Interpretation: |elasticity| > 1 means the peak is highly sensitive to the parameter.")
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return frame


def run_latent_period_comparison(path, seir_config, weights):
    """Compare SEIR outcomes with and without infectiousness during the latent period."""
    rows = []
    for weight in weights:
        cfg = {**seir_config, "latent_transmission": weight}
        model = SEIRModel(cfg)
        result = model.run_simulation()
        metrics = epidemic_metrics(result["time"], result["I"], result["R"], model.N)
        rows.append({"latent_weight": weight, **metrics})
    baseline = rows[0]

    lines = ["Latent-period infectiousness comparison", ""]
    for row in rows:
        label = "without latent infectiousness" if row["latent_weight"] == 0 else "with latent infectiousness"
        lines.append(
            f"weight={row['latent_weight']:.2f} ({label}): peak_I={row['peak_I']:.2f}, "
            f"peak_day={row['peak_day']:.1f}, final_attack_rate={row['final_attack_rate']:.4f}, "
            f"peak change vs baseline={(row['peak_I'] - baseline['peak_I']):+.2f}, "
            f"attack change vs baseline={(row['final_attack_rate'] - baseline['final_attack_rate']):+.4f}"
        )
    lines.append("")
    lines.append(
        "Infectiousness during the incubation period brings the epidemic forward and increases "
        "the peak and final size relative to the baseline without latent transmission."
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return rows


def compare_models(path, results, series):
    """Compare fitted SI, SIR and SEIR predictions against observed data (MSE, MAE)."""
    rows = []
    for name in ("SI", "SIR", "SEIR"):
        res = results.get(name)
        if res is None:
            continue
        prediction = res["prediction"]
        row = {"model": name}
        metrics_i = compute_error_metrics(series["I"], prediction["I"])
        row["MSE_I"] = metrics_i["MSE"]
        row["MAE_I"] = metrics_i["MAE"]
        if "R" in prediction:
            metrics_r = compute_error_metrics(series["R"], prediction["R"])
            row["MSE_R"] = metrics_r["MSE"]
            row["MAE_R"] = metrics_r["MAE"]
        rows.append(row)

    lines = ["Model prediction comparison (observed vs predicted)", ""]
    for row in rows:
        parts = [f"{row['model']}: MSE_I={row['MSE_I']:.4f}, MAE_I={row['MAE_I']:.4f}"]
        if "MSE_R" in row:
            parts.append(f"MSE_R={row['MSE_R']:.4f}, MAE_R={row['MAE_R']:.4f}")
        lines.append(", ".join(parts))
    if rows:
        best = min(rows, key=lambda r: r["MSE_I"])
        lines.append("")
        lines.append(f"Best model on infected-count prediction (lowest MSE_I): {best['model']}")
    else:
        best = None
        lines.append("No fitted models available for comparison.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"rows": rows, "best": best["model"] if best else None}


def _isolation_arrays(model):
    """Collect solved arrays from an isolation model."""
    return {
        "time": model.time,
        "S": model.S, "E": model.E, "I": model.I,
        "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
    }


def run_isolation_comparison(isolation_config):
    """Run the isolation model with and without isolation measures.

    Baseline: q = 0, lambda_val = 0 and alpha = 0 (no isolation flows).
    """
    baseline_cfg = {**isolation_config, "q": 0.0, "lambda_val": 0.0, "alpha": 0.0}
    baseline_model = IsolationSEIRModel(baseline_cfg)
    baseline_model.solve_ode()
    isolated_model = IsolationSEIRModel(isolation_config)
    isolated_model.solve_ode()
    baseline = _isolation_arrays(baseline_model)
    isolated = _isolation_arrays(isolated_model)

    def summary(arrays, population):
        peak = int(np.argmax(arrays["I"]))
        return {
            "peak_I": float(arrays["I"][peak]),
            "peak_day": float(arrays["time"][peak]),
            "final_R": float(arrays["R"][-1]),
            "total_infected": float(population - arrays["S"][-1] - arrays["Sq"][-1]),
        }

    population = isolated_model.N
    return {
        "baseline": baseline,
        "isolated": isolated,
        "baseline_summary": summary(baseline, population),
        "isolated_summary": summary(isolated, population),
    }


def run_spatial_isolation_comparison(path, spatial_config):
    """Compare isolation strategies in the spatial Brownian model."""
    rows = []
    for label, v1, v2 in SPATIAL_STRATEGIES:
        cfg = {**spatial_config, "v1": v1, "v2": v2}
        model = SpatialBrownianModel(cfg)
        history = model.run_simulation()
        peak = int(np.argmax(history["I"]))
        total = float(model.num_individuals - history["S"][-1])
        rows.append({
            "strategy": label,
            "v1": v1,
            "v2": v2,
            "peak_I": float(history["I"][peak]),
            "peak_day": float(history["time"][peak]),
            "total_infected": total,
            "final_R": float(history["R"][-1]),
            "max_isolated": float(np.max(history["isolated"])),
        })
        logger.info("spatial strategy '%s': peak I=%.1f", label, history["I"][peak])

    lines = ["Spatial Brownian model: isolation strategy comparison", ""]
    for row in rows:
        lines.append(
            f"{row['strategy']} (v1={row['v1']:.3f}, v2={row['v2']:.3f}): "
            f"peak_I={row['peak_I']:.1f} at day {row['peak_day']:.0f}, "
            f"total_infected={row['total_infected']:.1f}, final_R={row['final_R']:.1f}, "
            f"max_isolated={row['max_isolated']:.1f}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return rows


def write_analysis_summary(path, sections):
    """Write the brief analysis report. ``sections`` is a list of (title, lines)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    blocks = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        blocks.append(title)
        blocks.append("-" * len(title))
        blocks.extend(body if body else ["(no results)"])
        blocks.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(blocks) + "\n")
    return path
