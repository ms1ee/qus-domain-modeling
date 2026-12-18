"""Model evaluation: sensitivity analysis, prediction errors and latent-period study."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.spatial_brownian_model import SpatialBrownianModel
from report import write_text


@dataclass
class ModelComparison:
    """Prediction error metrics of one model against observations."""

    name: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Peak infectious counts with and without latent-period infectiousness."""

    beta: float
    withInfectiousnessPeak: float
    withoutInfectiousnessPeak: float
    withTotalInfected: float
    withoutTotalInfected: float


def _summary_metrics(s_series, i_series, population):
    """Peak infectious count, peak day and total infected."""
    peak_index = int(np.argmax(i_series))
    return {
        "peak_I": float(np.max(i_series)),
        "peak_day": peak_index,
        "final_S": float(s_series[-1]),
        "total_infected": float(population - s_series[-1]),
    }


def run_sensitivity_analysis(si_config, seir_config, factors):
    """Vary each parameter by the given multiplicative factors.

    Returns a DataFrame with one row per (model, parameter, factor).
    """
    factors = sorted(set(float(f) for f in factors) | {1.0})
    specs = [
        ("SI", SIModel, si_config, ["beta", "r"]),
        ("SEIR", SEIRModel, seir_config, ["beta", "sigma", "gamma"]),
    ]
    rows = []
    for model_name, model_cls, base_cfg, params in specs:
        for param in params:
            base_value = float(base_cfg[param])
            for factor in factors:
                cfg = dict(base_cfg)
                cfg[param] = base_value * factor
                result = model_cls(cfg).run_simulation()
                metrics = _summary_metrics(result["S"], result["I"], cfg["N"])
                rows.append(
                    {
                        "model": model_name,
                        "parameter": param,
                        "factor": factor,
                        "value": cfg[param],
                        **metrics,
                    }
                )
    return pd.DataFrame(rows)


def summarize_sensitivity(df):
    """Maximum relative change of the key outputs for each parameter."""
    lines = ["Sensitivity analysis summary", "=" * 60]
    lines.append(
        "Relative change of total infected and peak I against the baseline (factor 1.0)."
    )
    lines.append("")
    lines.append(f"{'model':<8}{'parameter':<12}{'max_rel_change_total':>24}{'max_rel_change_peak':>22}")
    for (model_name, param), group in df.groupby(["model", "parameter"]):
        base = group[group["factor"] == 1.0].iloc[0]
        rel_total = _relative_changes(group["total_infected"].to_numpy(), base["total_infected"])
        rel_peak = _relative_changes(group["peak_I"].to_numpy(), base["peak_I"])
        lines.append(
            f"{model_name:<8}{param:<12}{rel_total:>24.4f}{rel_peak:>22.4f}"
        )
    most = df.groupby(["model", "parameter"]).apply(
        lambda g: _relative_changes(g["total_infected"].to_numpy(),
                                    g[g["factor"] == 1.0]["total_infected"].iloc[0])
    )
    if not most.empty:
        top = most.idxmax()
        lines.append("")
        lines.append(f"Most influential parameter on total infections: {top[0]} {top[1]}")
    return "\n".join(lines) + "\n"


def _relative_changes(values, baseline):
    """Largest relative deviation of ``values`` from ``baseline``."""
    if baseline == 0:
        return float(np.max(np.abs(values)))
    return float(np.max(np.abs(values - baseline)) / abs(baseline))


def compute_errors(observed, predicted):
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.size != pred.size:
        raise ValueError(f"length mismatch: observed {obs.size}, predicted {pred.size}")
    if obs.size == 0:
        raise ValueError("cannot compute errors on empty series")
    diff = obs - pred
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_models(observed, predictions):
    """Compute MSE and MAE for every prediction series.

    Args:
        observed: observed series.
        predictions: dict mapping model name to predicted series.
    """
    comparisons = []
    for name, pred in predictions.items():
        mse, mae = compute_errors(observed, pred)
        comparisons.append(ModelComparison(name=name, mse=mse, mae=mae))
    return comparisons


def write_model_comparison(path, comparisons, notes=None):
    """Write the model comparison table to a text file."""
    lines = ["Model prediction error comparison", "=" * 60]
    lines.append(f"{'model':<24}{'MSE':>20}{'MAE':>20}")
    for comp in sorted(comparisons, key=lambda c: c.mse):
        lines.append(f"{comp.name:<24}{comp.mse:>20.6g}{comp.mae:>20.6g}")
    if comparisons:
        best = min(comparisons, key=lambda c: c.mse)
        lines.append("")
        lines.append(f"Best prediction accuracy (lowest MSE): {best.name}")
    if notes:
        lines.append("")
        lines.extend(notes)
    return write_text(path, lines)


def write_sensitivity_csv(df, path):
    """Save the sensitivity table as CSV."""
    import os

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    df.to_csv(path, index=False)
    return path


def latent_period_comparison(seir_config, beta_values):
    """Compare SEIR runs with and without infectiousness in the latent period.

    Returns a list of LatentPeriodComparison objects, one per beta value.
    """
    rows = []
    for beta in beta_values:
        base = dict(seir_config)
        base["beta"] = float(beta)
        with_model = SEIRModel({**base, "latent_infectiousness": 1.0}).run_simulation()
        without_model = SEIRModel({**base, "latent_infectiousness": 0.0}).run_simulation()
        population = float(base["N"])
        rows.append(
            LatentPeriodComparison(
                beta=float(beta),
                withInfectiousnessPeak=float(np.max(with_model["I"])),
                withoutInfectiousnessPeak=float(np.max(without_model["I"])),
                withTotalInfected=float(population - with_model["S"][-1]),
                withoutTotalInfected=float(population - without_model["S"][-1]),
            )
        )
    return rows


def write_latent_comparison(path, rows):
    """Write the latent-period comparison report."""
    lines = ["Latent period infectiousness comparison", "=" * 60, ""]
    lines.append(
        f"{'beta':>8}{'peak_I(with)':>18}{'peak_I(without)':>18}"
        f"{'total(with)':>16}{'total(without)':>18}"
    )
    for row in rows:
        lines.append(
            f"{row.beta:>8.4f}{row.withInfectiousnessPeak:>18.4f}"
            f"{row.withoutInfectiousnessPeak:>18.4f}"
            f"{row.withTotalInfected:>16.2f}{row.withoutTotalInfected:>18.2f}"
        )
    lines.append("")
    lines.append(
        "'with' = exposed individuals are infectious (k=1); "
        "'without' = exposed individuals are not infectious (k=0)."
    )
    return write_text(path, lines)


def run_isolation_comparison(isolation_config):
    """Run the isolation model with and without isolation measures.

    Returns (with_isolation_model, without_isolation_model), both solved.
    """
    with_model = IsolationSEIRModel(isolation_config)
    with_model.solve_ode()
    baseline = {**isolation_config, "q": 0.0, "lambda_val": 0.0, "alpha": 0.0, "deltaH": 0.0}
    without_model = IsolationSEIRModel(baseline)
    without_model.solve_ode()
    return with_model, without_model


def compare_isolation_strategies(spatial_config, strategies):
    """Run the spatial model for each isolation strategy.

    Args:
        spatial_config: base configuration for SpatialBrownianModel.
        strategies: dict mapping strategy name to (v1, v2).

    Returns:
        list of dict rows with peak infectious count and total infected.
    """
    rows = []
    population = int(spatial_config["num_individuals"])
    for name, (v1, v2) in strategies.items():
        cfg = {**spatial_config, "v1": v1, "v2": v2}
        result = SpatialBrownianModel(cfg).run_simulation()
        rows.append(
            {
                "strategy": name,
                "v1": v1,
                "v2": v2,
                "peak_I": float(np.max(result["I"])),
                "total_infected": float(population - result["S"][-1]),
                "final_R": float(result["R"][-1]),
            }
        )
    return rows
