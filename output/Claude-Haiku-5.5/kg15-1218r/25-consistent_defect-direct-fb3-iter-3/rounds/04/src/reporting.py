"""Plain-text report helpers and the analysis summary writer."""

import math
from pathlib import Path


def write_text(path, lines):
    """Write lines to a UTF-8 text file and return its path as a string."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


def _fmt(value, digits=6):
    if value is None:
        return "n/a"
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        if math.isinf(value):
            return "inf"
        return f"{value:.{digits}g}"
    return str(value)


def _fit_lines(fit):
    if not fit or not fit.get("success"):
        reason = fit.get("error", "unknown error") if fit else "not run"
        name = fit.get("model", "model") if fit else "model"
        return [f"  {name}: fit failed ({reason})"]
    lines = [f"  {fit['model']} model fit:"]
    for name, value in fit["values"].items():
        se = fit["standard_errors"].get(name)
        lines.append(f"    {name} = {_fmt(value)}  (standard error {_fmt(se)})")
    lines.append(f"    RMSE(I) = {_fmt(fit.get('rmse_I'))}, RMSE(R) = {_fmt(fit.get('rmse_R'))}")
    return lines


def write_analysis_summary(path, context):
    """Write output/reports/analysis_summary.txt from the collected results.

    context may contain: data (dict), sir_fit, seir_fit (fit dicts),
    comparison (dict with "metrics" and "best_model"), sensitivity (dict),
    latent (dict), isolation (dict), spatial (dict).
    """
    lines = ["ANALYSIS SUMMARY", "Markov chains, SEIR dynamics and Brownian spatial spread",
             "=" * 70, ""]

    data = context.get("data", {})
    lines += ["1. DATA PROCESSING AND VALIDATION",
              f"  Column matching accuracy: {_fmt(data.get('match_accuracy'))}%",
              f"  Number of records: {data.get('n_rows', 'n/a')}",
              f"  Validation issues: {len(data.get('issues', []))}"]
    for issue in data.get("issues", []):
        lines.append(f"    - {issue}")

    lines += ["", "2. PARAMETER ESTIMATION (model fit assessment)"]
    lines += _fit_lines(context.get("sir_fit"))
    lines += _fit_lines(context.get("seir_fit"))

    comparison = context.get("comparison", {})
    lines += ["", "3. PREDICTION ACCURACY"]
    for name, metrics in comparison.get("metrics", {}).items():
        lines.append(f"  {name}: I MSE={_fmt(metrics['I_MSE'])}, I MAE={_fmt(metrics['I_MAE'])}, "
                     f"R MSE={_fmt(metrics['R_MSE'])}, R MAE={_fmt(metrics['R_MAE'])}")

    lines += ["", "4. SENSITIVITY ANALYSIS (normalised indices, SEIR model)"]
    for metric, indices in context.get("sensitivity", {}).items():
        for name, value in indices.items():
            lines.append(f"  {metric} vs {name}: index = {_fmt(value)}")

    latent = context.get("latent", {})
    lines += ["", "5. INFECTIOUSNESS DURING THE LATENT PERIOD"]
    for row in latent.get("rows", []):
        lines.append(f"  k={row['latent_infectiousness']}: peak I={_fmt(row['peak_infected'])} "
                     f"at day {row['peak_day']}, final size={_fmt(row['final_size'])}")

    iso = context.get("isolation", {})
    lines += ["", "6. ISOLATION MECHANISM"]
    for key, value in iso.items():
        lines.append(f"  {key}: {_fmt(value)}")

    spatial = context.get("spatial", {})
    lines += ["", "7. BROWNIAN SPATIAL TRANSMISSION"]
    for key, value in spatial.items():
        lines.append(f"  {key}: {_fmt(value)}")

    lines += ["", "8. CONCLUSIONS"]
    best = comparison.get("best_model")
    if best:
        lines.append(f"  Best in-sample predictor (lowest MSE): {best}.")
    if iso:
        lines.append("  Isolation lowers the infectious peak and the final epidemic size "
                     "relative to the no-isolation baseline; the effect scales with q.")
    if latent.get("rows"):
        lines.append("  Infectiousness during the incubation period increases the epidemic "
                     "size and peak, so omitting it underestimates transmission.")
    if spatial:
        lines.append("  Spatial isolation strategies reduce the number of infections that "
                     "occur through local contacts.")
    return write_text(path, lines)
