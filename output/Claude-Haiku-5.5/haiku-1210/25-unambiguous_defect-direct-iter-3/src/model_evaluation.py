"""Sensitivity analysis, model comparison, latent-period study and reporting."""

import logging
import math

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import compute_mae, compute_mse

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def summarize_epidemic(result):
    """Peak infected, peak day and final recovered count of an SEIR run."""
    infected = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_recovered": float(result["R"][-1]),
    }


def run_sensitivity_analysis(base_config, factors, csv_path):
    """Vary each SEIR parameter by the given multiplicative factors.

    Elasticities are computed between the lowest and highest factor:
    elasticity = ((Y_hi - Y_lo) / Y_base) / (f_hi - f_lo).

    Returns:
        pandas.DataFrame, also written to ``csv_path``.
    """
    factors = sorted(float(f) for f in factors)
    lo, hi = factors[0], factors[-1]
    base_result = SEIRModel(base_config).run_simulation()
    base_metrics = summarize_epidemic(base_result)

    rows = []
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(base_config[name])
        per_factor = {}
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = base_value * factor
            try:
                model = SEIRModel(cfg)
                output = model.run_simulation()
            except ValueError as exc:
                logger.warning("skipping %s x%.2f: %s", name, factor, exc)
                continue
            metrics = summarize_epidemic(output)
            metrics.update(
                parameter=name,
                factor=factor,
                value=cfg[name],
                R0_basic=output["R0_basic"],
            )
            per_factor[factor] = metrics
            rows.append(metrics)

        def elasticity(key):
            if lo not in per_factor or hi not in per_factor or hi == lo:
                return float("nan")
            base_y = base_metrics[key]
            if base_y == 0:
                return float("nan")
            return ((per_factor[hi][key] - per_factor[lo][key]) / base_y) / (hi - lo)

        e_peak = elasticity("peak_infected")
        e_final = elasticity("final_recovered")
        for row in rows:
            if row["parameter"] == name:
                row["elasticity_peak_infected"] = e_peak
                row["elasticity_final_size"] = e_final

    df = pd.DataFrame(rows)
    columns = ["parameter", "factor", "value", "peak_infected", "peak_day",
               "final_recovered", "R0_basic", "elasticity_peak_infected",
               "elasticity_final_size"]
    df = df.reindex(columns=columns)
    df.to_csv(csv_path, index=False)
    logger.info("sensitivity results written to %s", csv_path)
    return df


def write_sensitivity_summary(df, path):
    """Write a ranked text summary of parameter elasticities."""
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "Elasticity = (relative change of output) / (relative change of parameter),",
        "estimated between the lowest and highest tested factor.",
        "",
    ]
    ranking = []
    for name in df["parameter"].dropna().unique():
        sub = df[df["parameter"] == name]
        e_peak = float(sub["elasticity_peak_infected"].iloc[0])
        e_final = float(sub["elasticity_final_size"].iloc[0])
        ranking.append((name, e_peak, e_final))
        lines.append(
            f"{name}: elasticity(peak infected) = {e_peak:.4f}, "
            f"elasticity(final size) = {e_final:.4f}"
        )
    finite = [r for r in ranking if np.isfinite(r[1])]
    finite.sort(key=lambda r: abs(r[1]), reverse=True)
    lines.append("")
    lines.append("Ranking by |elasticity of peak infected|:")
    for rank, (name, e_peak, _) in enumerate(finite, start=1):
        lines.append(f"  {rank}. {name} ({e_peak:+.4f})")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def compare_model_predictions(observed, predictions, path):
    """Compute MSE, RMSE and MAE of each model's predicted infected series.

    Args:
        observed: Observed infected series.
        predictions: dict model name -> predicted series.
        path: Output text file.

    Returns:
        pandas.DataFrame with one row per model.
    """
    obs = np.asarray(observed, dtype=float)
    rows = []
    for name, pred in predictions.items():
        pred = np.asarray(pred, dtype=float)
        n = min(obs.size, pred.size)
        mse = compute_mse(obs[:n], pred[:n])
        rows.append({
            "model": name,
            "MSE": mse,
            "RMSE": math.sqrt(mse),
            "MAE": compute_mae(obs[:n], pred[:n]),
            "n_points": n,
        })
    df = pd.DataFrame(rows)
    lines = ["Model prediction accuracy (observed vs. predicted active infected cases)", ""]
    lines.append(df.to_string(index=False))
    if not df.empty:
        best = df.loc[df["MSE"].idxmin(), "model"]
        lines.append("")
        lines.append(f"Best model by MSE: {best}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return df


def latent_period_comparison(base_config, infectivity_values, path):
    """Compare SEIR outputs with different infectiousness during the latent period.

    Returns:
        pandas.DataFrame with one row per infectivity value.
    """
    rows = []
    for eps in infectivity_values:
        cfg = dict(base_config)
        cfg["infectivity_E"] = float(eps)
        try:
            model = SEIRModel(cfg)
            output = model.run_simulation()
        except ValueError as exc:
            logger.warning("latent comparison skipped for infectivity %s: %s", eps, exc)
            continue
        metrics = summarize_epidemic(output)
        rows.append({
            "infectivity_E": float(eps),
            "R0_basic": float(model.basic_reproduction_number()),
            "peak_infected": metrics["peak_infected"],
            "peak_day": metrics["peak_day"],
            "final_recovered": metrics["final_recovered"],
        })
    df = pd.DataFrame(rows)
    lines = [
        "Comparison of models with and without infectiousness during the incubation period",
        "infectivity_E = 0 corresponds to the standard SEIR model (exposed individuals do not transmit).",
        "",
    ]
    if not df.empty:
        lines.append(df.to_string(index=False))
        baseline = df.loc[df["infectivity_E"] == 0.0]
        if not baseline.empty:
            base_peak = float(baseline["peak_infected"].iloc[0])
            base_final = float(baseline["final_recovered"].iloc[0])
            lines.append("")
            for _, row in df.iterrows():
                if base_peak > 0:
                    dp = 100.0 * (row["peak_infected"] - base_peak) / base_peak
                else:
                    dp = float("nan")
                if base_final > 0:
                    df_final = 100.0 * (row["final_recovered"] - base_final) / base_final
                else:
                    df_final = float("nan")
                lines.append(
                    f"infectivity_E={row['infectivity_E']:.2f}: peak change {dp:+.2f}%, "
                    f"final size change {df_final:+.2f}% relative to baseline"
                )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return df


def compare_spatial_isolation(spatial_config, seed, path):
    """Run the spatial model with and without isolation and quantify inhibition.

    Returns:
        dict with per-scenario outcomes and the inhibition percentage.
    """
    scenarios = {
        "with_isolation": dict(spatial_config),
        "without_isolation": dict(spatial_config, v1=0.0, v2=0.0),
    }
    outcomes = {}
    for name, cfg in scenarios.items():
        np.random.seed(seed)
        model = SpatialBrownianModel(cfg)
        rec = model.run_simulation()
        peak_index = int(np.argmax(rec["I"]))
        outcomes[name] = {
            "peak_infected": float(rec["I"][peak_index]),
            "peak_day": float(rec["time"][peak_index]),
            "final_recovered": float(rec["R"][-1]),
            "total_infected": float(model.num_individuals - rec["S"][-1]),
            "max_isolated": float(np.max(rec["isolated"])),
        }
    base_total = outcomes["without_isolation"]["total_infected"]
    iso_total = outcomes["with_isolation"]["total_infected"]
    inhibition = 100.0 * (1.0 - iso_total / base_total) if base_total > 0 else float("nan")
    lines = ["Spatial Brownian model: effect of isolation strategies", ""]
    for name, values in outcomes.items():
        lines.append(f"{name}:")
        for key, value in values.items():
            lines.append(f"  {key} = {value:.4f}")
        lines.append("")
    lines.append(f"Inhibition of cumulative infections by isolation: {inhibition:.2f}%")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"outcomes": outcomes, "inhibition_percent": inhibition}


def build_analysis_summary(ctx):
    """Create the text of the analysis report from pipeline results.

    Args:
        ctx: dict with optional keys "classic", "real", "isolation", "spatial",
             "sensitivity", "latent", "spatial_comparison".
    """
    lines = ["ANALYSIS SUMMARY", "=" * 60, ""]

    lines.append("1. Model fit assessment")
    real = ctx.get("real")
    if real:
        for fit in real["fits"]:
            lines.append(
                f"  {fit['model']}: converged={fit['success']}, "
                f"MSE(I)={fit['mse'].get('I', float('nan')):.4g}, "
                f"MAE(I)={fit['mae'].get('I', float('nan')):.4g}"
            )
    else:
        lines.append("  Real data not available; fit assessment skipped.")
    lines.append("")

    lines.append("2. Parameter estimation results")
    if real:
        for fit in real["fits"]:
            params = ", ".join(
                f"{k}={v:.5g}+/-{fit['std_errors'][k]:.3g}" for k, v in fit["params"].items()
            )
            extra = f", R0={fit['R0']:.3f}" if "R0" in fit else ""
            lines.append(f"  {fit['model']}: {params}{extra}")
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    if real and real.get("comparison") is not None:
        lines.append(real["comparison"].to_string(index=False))
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    sens = ctx.get("sensitivity")
    if sens is not None and not sens.empty:
        for name in sens["parameter"].dropna().unique():
            e_peak = float(sens[sens["parameter"] == name]["elasticity_peak_infected"].iloc[0])
            lines.append(f"  {name}: elasticity of peak infected = {e_peak:.4f}")
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("5. Model comparison conclusions")
    classic = ctx.get("classic", {})
    if "seir" in classic:
        seir = classic["seir"]
        lines.append(
            f"  SEIR (PRD parameters): peak infected={float(np.max(seir['I'])):.2f}, "
            f"final recovered={float(seir['R'][-1]):.2f}, R0={seir['R0_basic']:.3f}"
        )
    if "sir_R0" in classic:
        lines.append(f"  SIR (PRD parameters): R0={classic['sir_R0']:.3f}")
    iso = ctx.get("isolation")
    if iso:
        lines.append(
            f"  Isolation model: peak infected with isolation={iso['peak_with']:.1f}, "
            f"without isolation={iso['peak_without']:.1f}"
        )
    latent = ctx.get("latent")
    if latent is not None and not latent.empty:
        lines.append("  Latent-period infectiousness increases R0 and the epidemic peak "
                     "(see results/latent_period_comparison.txt).")
    spatial = ctx.get("spatial_comparison")
    if spatial:
        lines.append(
            f"  Spatial model: isolation reduces cumulative infections by "
            f"{spatial['inhibition_percent']:.2f}%."
        )
    lines.append("")
    lines.append("Detailed numerical outputs are stored in output/results and output/data.")
    return "\n".join(lines) + "\n"
