"""Builds the brief analysis report saved as output/reports/analysis_summary.txt."""

import logging
import math
import os

logger = logging.getLogger(__name__)


def _fmt(value, spec=".4g"):
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "n/a"
    return format(value, spec)


def write_analysis_summary(ctx, path):
    """Write the analysis summary.

    ``ctx`` may contain: estimation (dict of fit results), comparison (model
    comparison results), sensitivity_indices, latent (list of rows),
    isolation (dict), spatial (dict), strategies (dict), status (dict).
    Missing sections are reported as not available.
    """
    lines = ["ANALYSIS SUMMARY", "Markov chain infectious disease models with Brownian motion",
             "=" * 72, ""]

    lines.append("1. Model fit assessment")
    estimation = ctx.get("estimation")
    if estimation:
        for name, res in estimation.items():
            rmse = "; ".join(f"RMSE({var})={_fmt(err, '.2f')}" for var, err in res["rmse"].items())
            lines.append(f"  {name}: {rmse}; converged={res['success']}")
        best = min(estimation, key=lambda n: estimation[n]["cost"])
        lines.append(f"  Best overall fit (lowest normalized residual cost): {best}")
    else:
        lines.append("  not available (real data or estimation step did not run)")
    lines.append("")

    lines.append("2. Parameter estimation results")
    if estimation:
        for name, res in estimation.items():
            for pname, value in res["params"].items():
                se = res["std_errors"][pname]
                lines.append(f"  {name}: {pname} = {_fmt(value, '.6f')} +/- {_fmt(se, '.6f')}")
            if res["R0"] is not None:
                lines.append(f"  {name}: R0 = {_fmt(res['R0'], '.4f')}")
    else:
        lines.append("  not available")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    comparison = ctx.get("comparison")
    if comparison:
        for name, res in comparison.items():
            for var, met in res["out_of_sample"].items():
                lines.append(f"  {name} out-of-sample {var}: MSE={_fmt(met['MSE'])}, MAE={_fmt(met['MAE'])}")
    else:
        lines.append("  not available")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    indices = ctx.get("sensitivity_indices")
    if indices:
        ranked = sorted(indices.items(),
                        key=lambda kv: -abs(kv[1]["peak_infected"]) if math.isfinite(kv[1]["peak_infected"]) else 0)
        for pname, idx in ranked:
            lines.append(f"  {pname}: peak sensitivity={_fmt(idx['peak_infected'], '+.4f')}, "
                         f"final size sensitivity={_fmt(idx['final_recovered'], '+.4f')}")
        lines.append(f"  Most influential parameter on the peak: {ranked[0][0]}")
    else:
        lines.append("  not available")
    lines.append("")

    lines.append("5. Model comparison conclusions")
    if comparison:
        best = min(comparison, key=lambda n: comparison[n]["out_of_sample"].get(
            "I", {"MSE": float("inf")})["MSE"])
        lines.append(f"  Lowest out-of-sample infectious-case MSE: {best}")
    else:
        lines.append("  not available")
    latent = ctx.get("latent")
    if latent:
        base, full = latent[0], latent[-1]
        lines.append(f"  Incubation-period infectiousness: total infected changes from "
                     f"{_fmt(base['total_infected'], '.1f')} (eps=0) to "
                     f"{_fmt(full['total_infected'], '.1f')} (eps=1)")
    lines.append("")

    lines.append("6. Isolation and spatial transmission results")
    isolation = ctx.get("isolation")
    if isolation:
        lines.append(f"  Peak infectious without isolation: {_fmt(isolation['peak_baseline'], '.1f')}")
        lines.append(f"  Peak infectious with isolation:    {_fmt(isolation['peak_isolated'], '.1f')}")
        lines.append(f"  Reduction of peak: {_fmt(isolation['peak_reduction_pct'], '.2f')}%")
    strategies = ctx.get("strategies")
    if strategies:
        base = strategies.get("no_isolation")
        for name, res in strategies.items():
            reduction = ""
            if base and base["peak_infected"] > 0:
                pct = 100.0 * (1 - res["peak_infected"] / base["peak_infected"])
                reduction = f", peak reduction vs no isolation {pct:.1f}%"
            lines.append(f"  Spatial strategy {name}: peak={_fmt(res['peak_infected'], '.1f')}, "
                         f"total infected={_fmt(res['total_infected'], '.1f')}{reduction}")
    if not isolation and not strategies:
        lines.append("  not available")
    lines.append("")

    lines.append("7. Run status")
    for step, state in (ctx.get("status") or {}).items():
        lines.append(f"  {step}: {state}")
    lines.append("")

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("analysis summary written to %s", path)
    return path
