"""Model evaluation: prediction errors, parameter sensitivity and latent-period comparison."""

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel


def prediction_errors(observed, predicted):
    """Mean squared error and mean absolute error between observations and predictions."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.size == 0 or obs.size != pred.size:
        raise ValueError("observed and predicted must be non-empty and of equal length")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("observed and predicted values must be finite")
    err = pred - obs
    return {"MSE": float(np.mean(err ** 2)), "MAE": float(np.mean(np.abs(err)))}


def compare_models(observed_cumulative, observed_active, estimates):
    """Build comparison rows (MSE, MAE) for every fitted model.

    Args:
        observed_cumulative: observed cumulative infections (I + R).
        observed_active: observed active infections (I).
        estimates: dict model name -> fit result from ParameterEstimator.fit().
    """
    rows = []
    for name, est in estimates.items():
        pred = est["predicted"]
        errs = prediction_errors(observed_cumulative, pred["C"])
        rows.append({"model": name, "target": "cumulative infected (I+R)", **errs})
        if pred["I"] is not None:
            errs_active = prediction_errors(observed_active, pred["I"])
            rows.append({"model": name, "target": "active infected (I)", **errs_active})
    return rows


def _scenario_metrics(model_cls, config):
    """Run one scenario and return summary metrics."""
    model = model_cls(config)
    out = model.run_simulation()
    infected = out["I"]
    recovered = out["R"]
    peak_idx = int(np.argmax(infected))
    r0 = out["R0_basic"] if "R0_basic" in out else model.basic_reproduction_number
    return {
        "peak_I": float(infected[peak_idx]),
        "peak_day": peak_idx,
        "final_R_fraction": float(recovered[-1] / model.N),
        "R0": float(r0),
    }


def sensitivity_analysis(sir_config, seir_config, factors):
    """One-at-a-time sensitivity of SIR and SEIR outputs to their parameters.

    Each parameter is multiplied by each factor in ``factors``.

    Returns:
        pandas.DataFrame with columns model, parameter, factor, value, peak_I,
        peak_day, final_R_fraction, R0.
    """
    specs = (
        ("SIR", SIRModel, sir_config, ("beta", "gamma")),
        ("SEIR", SEIRModel, seir_config, ("beta", "sigma", "gamma")),
    )
    rows = []
    for label, cls, base, names in specs:
        for name in names:
            base_value = float(base[name])
            for factor in factors:
                factor = float(factor)
                cfg = dict(base)
                cfg[name] = base_value * factor
                metrics = _scenario_metrics(cls, cfg)
                rows.append({
                    "model": label,
                    "parameter": name,
                    "factor": factor,
                    "value": base_value * factor,
                    **metrics,
                })
    return pd.DataFrame(rows)


def _elasticity(new_value, base_value, delta):
    """Relative output change divided by relative input change."""
    if base_value == 0 or delta == 0:
        return float("nan")
    return ((new_value - base_value) / base_value) / delta


def summarize_sensitivity(df):
    """Create human-readable lines summarising the sensitivity table."""
    lines = ["Sensitivity analysis summary (one-at-a-time; elasticity = relative output change"
             " / relative parameter change)"]
    abs_elasticities = []
    for (model, param), group in df.groupby(["model", "parameter"], sort=False):
        base_rows = group[np.isclose(group["factor"], 1.0)]
        if base_rows.empty:
            lines.append(f"{model} {param}: no baseline (factor 1.0) row available")
            continue
        base = base_rows.iloc[0]
        for _, row in group.iterrows():
            if np.isclose(row["factor"], 1.0):
                continue
            delta = float(row["factor"]) - 1.0
            e_peak = _elasticity(row["peak_I"], base["peak_I"], delta)
            e_final = _elasticity(row["final_R_fraction"], base["final_R_fraction"], delta)
            lines.append(
                f"{model} {param} x{row['factor']:.2f}: peak_I={row['peak_I']:.2f} "
                f"(elasticity {e_peak:+.3f}), final_R_fraction={row['final_R_fraction']:.4f} "
                f"(elasticity {e_final:+.3f})")
            abs_elasticities.append((model, param, abs(e_peak)))
    if abs_elasticities:
        agg = (pd.DataFrame(abs_elasticities, columns=["model", "parameter", "abs_elasticity"])
               .groupby(["model", "parameter"])["abs_elasticity"].mean()
               .sort_values(ascending=False))
        lines.append("")
        lines.append("Ranking by mean |elasticity| of peak infections:")
        for rank, ((model, param), value) in enumerate(agg.items(), start=1):
            lines.append(f"  {rank}. {model} {param}: {value:.4f}")
    return lines


def latent_period_comparison(seir_config, infectivity):
    """Compare SEIR outcomes without and with infectiousness during the incubation period.

    Returns:
        list of dict rows, one per scenario.
    """
    scenarios = [
        ("without infectiousness in incubation period", 0.0),
        ("with infectiousness in incubation period", float(infectivity)),
    ]
    rows = []
    for label, latent_c in scenarios:
        cfg = dict(seir_config)
        cfg["latent_infectivity"] = latent_c
        model = SEIRModel(cfg)
        out = model.run_simulation()
        infected = out["I"]
        rows.append({
            "scenario": label,
            "latent_infectivity": latent_c,
            "R0_basic": float(out["R0_basic"]),
            "peak_E": float(out["E"].max()),
            "peak_I": float(infected.max()),
            "peak_day": int(np.argmax(infected)),
            "final_R_fraction": float(out["R"][-1] / model.N),
            "total_infected_fraction": float((model.N - out["S"][-1]) / model.N),
        })
    return rows
