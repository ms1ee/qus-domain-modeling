"""Text report writers for the result files in output/."""

import datetime
import logging
import os

import numpy as np

logger = logging.getLogger(__name__)


def _write_lines(path, lines):
    """Write lines to a UTF-8 text file, creating the directory if needed."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote report %s", path)
    return path


def _basic_reproduction_label(name, fit):
    """Describe the basic reproduction number of a fit."""
    value = fit.get("basic_reproduction_number")
    if value is None:
        return "n/a"
    return f"{value:.4f}"


def write_seir_summary(path, result, population):
    """Write a short summary of an SEIR simulation (output/data/seir_summary.txt)."""
    infectious = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infectious))
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Population N            : {population}",
        f"Basic reproduction R0   : {float(result['R0_basic']):.4f}",
        f"Peak infectious         : {infectious[peak_index]:.2f} on day {peak_index}",
        f"Final susceptible S     : {result['S'][-1]:.2f}",
        f"Final exposed E         : {result['E'][-1]:.2f}",
        f"Final recovered R       : {result['R'][-1]:.2f}",
        f"Days simulated          : {len(infectious) - 1}",
    ]
    return _write_lines(path, lines)


def write_parameter_estimation(path, fits, data_info):
    """Write fitted parameters, standard errors, 95% CIs and fit quality.

    Args:
        fits: dict mapping model name ("SI", "SIR", "SEIR") -> fit dictionary.
        data_info: text describing the data used.
    """
    lines = [
        "Parameter estimation results",
        "=" * 60,
        f"Generated: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Data: {data_info}",
        "Standard errors from the Gauss-Newton covariance; CI = estimate +/- 1.96 SE.",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name)
        if fit is None:
            lines += [f"Model {name}: not estimated", ""]
            continue
        lines.append(f"Model: {name}")
        for param, value in fit["params"].items():
            error = fit["std_errors"].get(param, float("nan"))
            half_width = 1.96 * error
            lines.append(
                f"  {param:<8} = {value:.6g}   SE = {error:.4g}   "
                f"95% CI = [{value - half_width:.6g}, {value + half_width:.6g}]"
            )
        for param, value in fit.get("fixed", {}).items():
            lines.append(f"  {param:<8} = {value:.6g}   (fixed, not estimated)")
        lines.append(f"  basic reproduction number = {_basic_reproduction_label(name, fit)}")
        for key, value in fit["rmse"].items():
            lines.append(f"  RMSE ({key}) = {value:.4f}")
        lines.append(f"  SSE (scaled residuals) = {fit['sse']:.6g}")
        lines.append(f"  converged = {fit['converged']} ({fit['message']})")
        lines.append("")
    return _write_lines(path, lines)


def write_model_comparison(path, rows, observed_label="active cases I(t)"):
    """Write MSE / MAE / RMSE for each model, ranked by MSE."""
    lines = [
        "Model prediction accuracy comparison",
        "=" * 60,
        f"Observed quantity: {observed_label}",
        "",
        f"{'rank':<6}{'model':<10}{'MSE':>22}{'MAE':>18}{'RMSE':>18}",
    ]
    for row in rows:
        lines.append(
            f"{row['rank']:<6}{row['model']:<10}{row['MSE']:>22.4f}"
            f"{row['MAE']:>18.4f}{row['RMSE']:>18.4f}"
        )
    if rows:
        best = rows[0]
        lines += ["", f"Best model by MSE: {best['model']}"]
    return _write_lines(path, lines)


def write_sensitivity_summary(path, table, indices):
    """Write the sensitivity analysis summary with normalised indices."""
    baseline = table[table["parameter"] == "baseline"].iloc[0]
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "=" * 60,
        f"Baseline R0 = {baseline['R0']:.4f}, peak I = {baseline['peak_I']:.2f}, "
        f"final R = {baseline['final_R']:.2f}",
        "Normalised sensitivity index S = (dY/Y0)/(dp/p0), central difference 0.9-1.1.",
        "",
        f"{'parameter':<10}{'S(peak_I)':>16}{'S(final_R)':>16}{'|S| rank':>12}",
    ]
    ranked = sorted(
        indices.items(),
        key=lambda item: -np.nan_to_num(
            max(abs(item[1]["peak_I"]), abs(item[1]["final_R"])), nan=0.0
        ),
    )
    for rank, (param, values) in enumerate(ranked, start=1):
        lines.append(
            f"{param:<10}{values['peak_I']:>16.4f}{values['final_R']:>16.4f}{rank:>12}"
        )
    lines += [
        "",
        "Interpretation: larger |S| means the output is more sensitive to the parameter.",
        f"Rows evaluated: {len(table)} (see sensitivity_analysis.csv).",
    ]
    return _write_lines(path, lines)


def write_latent_comparison(path, table):
    """Write the latent-period (incubation infectiousness) comparison table."""
    lines = [
        "Latent period infectiousness comparison (SEIR model)",
        "=" * 60,
        f"{'latent_k':<10}{'R0':>10}{'peak_I':>14}{'peak_day':>10}"
        f"{'final_R':>14}{'final_size':>13}{'dR0':>10}{'dPeak':>14}",
    ]
    for _, row in table.iterrows():
        lines.append(
            f"{row['latent_infectiousness']:<10.2f}{row['R0']:>10.4f}"
            f"{row['peak_I']:>14.2f}{int(row['peak_day']):>10d}"
            f"{row['final_R']:>14.2f}{row['final_size']:>13.4f}"
            f"{row['delta_R0']:>10.4f}{row['delta_peak_I']:>14.2f}"
        )
    lines += [
        "",
        "latent_k = 0: exposed individuals are not infectious (standard SEIR).",
        "latent_k > 0: exposed individuals transmit at fraction k of I's infectiousness.",
        "Differences (dR0, dPeak) are relative to the no-infectiousness model.",
    ]
    return _write_lines(path, lines)


def write_spatial_strategies(path, outcomes):
    """Write the isolation strategy comparison for the spatial model."""
    lines = [
        "Spatial model isolation strategies",
        "=" * 60,
        f"{'strategy':<28}{'v1':>8}{'v2':>8}{'peak_I':>10}{'peak_day':>10}"
        f"{'total_inf':>12}{'reduction%':>12}",
    ]
    for name, values in outcomes.items():
        lines.append(
            f"{name:<28}{values['v1']:>8.4f}{values['v2']:>8.4f}"
            f"{values['peak_I']:>10.1f}{values['peak_day']:>10d}"
            f"{values['total_infected']:>12.1f}{values['reduction_percent']:>12.2f}"
        )
    return _write_lines(path, lines)


def write_analysis_summary(path, context):
    """Write the overall analysis report from the results gathered by main."""
    lines = [
        "Analysis summary",
        "=" * 60,
        f"Generated: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        "1. Data and preprocessing",
    ]
    mapping = context.get("data_mapping")
    if mapping:
        for field, column in mapping.items():
            lines.append(f"   field '{field}' taken from column '{column}'")
    else:
        lines.append("   real data unavailable; data-based analysis skipped")
    if "data_consistent" in context:
        lines.append(f"   daily S+E+I+R consistency: {context['data_consistent']}")
    lines.append("")

    lines.append("2. Model fit assessment and parameter estimation")
    fits = context.get("fits") or {}
    for name, fit in fits.items():
        params = ", ".join(f"{k}={v:.4g}" for k, v in fit["params"].items())
        rmse = ", ".join(f"RMSE({k})={v:.2f}" for k, v in fit["rmse"].items())
        lines.append(f"   {name}: {params}; {rmse}; converged={fit['converged']}")
    if not fits:
        lines.append("   no fits available")
    lines.append("")

    lines.append("3. Prediction accuracy")
    rows = context.get("model_rows") or []
    for row in rows:
        lines.append(
            f"   rank {row['rank']}: {row['model']} MSE={row['MSE']:.4g} "
            f"MAE={row['MAE']:.4g}"
        )
    if not rows:
        lines.append("   no prediction results available")
    lines.append("")

    lines.append("4. Sensitivity analysis")
    indices = context.get("sensitivity") or {}
    for param, values in indices.items():
        lines.append(
            f"   {param}: S(peak_I)={values['peak_I']:.4f}, S(final_R)={values['final_R']:.4f}"
        )
    if not indices:
        lines.append("   sensitivity analysis not available")
    lines.append("")

    lines.append("5. Isolation and spatial strategy results")
    isolation = context.get("isolation")
    if isolation:
        lines.append(
            f"   SEIR isolation: peak I without isolation={isolation['peak_I_no_isolation']:.0f}, "
            f"with isolation={isolation['peak_I_isolation']:.0f} "
            f"(reduction {isolation['peak_reduction_percent']:.2f}%)"
        )
    spatial = context.get("spatial") or {}
    for name, values in spatial.items():
        lines.append(
            f"   spatial {name}: total infected={values['total_infected']:.0f}, "
            f"peak I={values['peak_I']:.0f}, reduction={values['reduction_percent']:.2f}%"
        )
    if not isolation and not spatial:
        lines.append("   isolation/spatial results not available")
    lines.append("")

    lines.append("6. Conclusions")
    if rows:
        lines.append(f"   Best-fitting model by MSE: {rows[0]['model']}.")
    if isolation:
        lines.append(
            "   Isolation measures reduce the infectious peak in the SEIR isolation model."
        )
    if spatial and "no_isolation" in spatial and "combined_isolation" in spatial:
        lines.append(
            "   Combined exposed and infectious isolation inhibits spatial spread "
            f"(total infections reduced by {spatial['combined_isolation']['reduction_percent']:.1f}%)."
        )
    lines.append(
        "   Results are model-based estimates; the exposed compartment is a proxy derived "
        "from confirmed cases."
    )
    return _write_lines(path, lines)
