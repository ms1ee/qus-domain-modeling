"""Plain-text and CSV reports for estimation, evaluation and the final analysis summary."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

PathLike = Union[str, Path]


def write_lines(path: PathLike, lines: Sequence[str]) -> Path:
    """Write text lines to ``path``, creating parent directories."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def write_parameter_estimation(results: Sequence[Mapping[str, Any]], path: PathLike) -> Path:
    """Write fitted parameters, standard errors and relative errors for every model."""
    lines = [
        "Parameter estimation results",
        "=" * 40,
        "Observed data: active cases I and recovered R (E is inferred, not fitted directly).",
        "",
    ]
    if not results:
        lines.append("No model could be fitted.")
    for res in results:
        lines.append(f"Model: {res['model']}")
        params = res["parameters"]
        for name, value in params.items():
            se = res["std_errors"][name]
            rel = res["relative_errors"][name]
            lines.append(f"  {name} = {value:.6g} +/- {se:.3g} (relative error {rel:.2%})")
        if "beta" in params and "gamma" in params and params["gamma"] > 0:
            lines.append(f"  R0 = beta/gamma = {params['beta'] / params['gamma']:.4f}")
        lines.append(f"  RMSE = {res['rmse']:.4f}, cost = {res['cost']:.4f}")
        lines.append(f"  converged = {res['success']} ({res['message']})")
        lines.append("")
    return write_lines(path, lines)


def write_model_comparison(in_sample: Sequence[Mapping[str, Any]],
                           holdout: Sequence[Mapping[str, Any]], path: PathLike) -> Path:
    """Write MSE and MAE of every model for in-sample and hold-out predictions."""
    lines = ["Model prediction error comparison", "=" * 40, ""]
    for title, rows in (("In-sample fit", in_sample), ("Hold-out prediction", holdout)):
        lines.append(title)
        lines.append(f"{'model':<8}{'target':<8}{'MSE':>18}{'MAE':>18}{'n':>6}")
        for row in rows:
            lines.append(f"{row['model']:<8}{row['target']:<8}{row['MSE']:>18.4f}"
                         f"{row['MAE']:>18.4f}{row['n_points']:>6d}")
        lines.append("")
    best = _best_model(in_sample)
    if best:
        lines.append(f"Best in-sample model for active cases I (lowest MSE): {best}")
    best_holdout = _best_model(holdout)
    if best_holdout:
        lines.append(f"Best hold-out model for active cases I (lowest MSE): {best_holdout}")
    return write_lines(path, lines)


def _best_model(rows: Sequence[Mapping[str, Any]]) -> Optional[str]:
    """Model with the lowest MSE on target I, or None."""
    candidates = [r for r in rows if r["target"] == "I"]
    if not candidates:
        return None
    return str(min(candidates, key=lambda r: r["MSE"])["model"])


def write_latent_period_comparison(rows: Sequence[Mapping[str, Any]], path: PathLike) -> Path:
    """Write the latent-period infectiousness comparison table."""
    lines = [
        "Latent (incubation) period infectiousness comparison",
        "=" * 52,
        "factor = relative infectiousness of exposed individuals; 0 = standard SEIR.",
        "",
        f"{'factor':>8}{'peak I':>14}{'peak day':>10}{'cum. infections':>18}"
        f"{'burden':>16}{'d burden':>16}",
    ]
    for row in rows:
        lines.append(f"{row['infectious_factor_E']:>8.2f}{row['peak_infected']:>14.2f}"
                     f"{row['peak_day']:>10.1f}{row['cumulative_infections']:>18.2f}"
                     f"{row['infection_burden']:>16.2f}"
                     f"{row['burden_difference_vs_standard']:>16.2f}")
    return write_lines(path, lines)


def write_sensitivity_summary(rows: Sequence[Mapping[str, Any]],
                              elasticities: Mapping[str, Mapping[str, float]],
                              path: PathLike) -> Path:
    """Write sensitivity elasticities and parameter rankings."""
    lines = ["SEIR sensitivity analysis summary", "=" * 36, ""]
    lines.append("Elasticities (relative output change per relative parameter change):")
    for metric, values in elasticities.items():
        lines.append(f"  {metric}:")
        for param, value in values.items():
            lines.append(f"    {param}: {value:.4f}")
        ranked = sorted(values.items(),
                        key=lambda kv: -abs(kv[1]) if kv[1] == kv[1] else 0.0)
        ranking = " > ".join(p for p, _ in ranked)
        lines.append(f"    ranking by |elasticity|: {ranking}")
    lines.append("")
    lines.append("Rows are written to results/sensitivity_analysis.csv.")
    lines.append(f"Number of simulated scenarios: {len(rows)}")
    return write_lines(path, lines)


def _fmt_pct(value: float) -> str:
    """Format a percentage, tolerating NaN."""
    return "n/a" if value != value else f"{value:.2f}%"


def build_summary_sections(ctx: Mapping[str, Any],
                           status: Mapping[str, str]) -> List[Tuple[str, List[str]]]:
    """Assemble the sections of the analysis summary from pipeline results."""
    sections: List[Tuple[str, List[str]]] = []

    basic = ctx.get("basic")
    lines: List[str] = []
    if basic:
        lines.append(f"SIR basic reproduction number R0 = beta/gamma = {basic['R0_sir']:.4f}")
        lines.append(f"SEIR basic reproduction number R0 = beta/gamma = {basic['R0_seir']:.4f}")
        lines.append("Note: R0 < 1 means the simulated epidemic dies out under the PRD parameters.")
    else:
        lines.append("Basic model results not available.")
    sections.append(("1. Classic model overview", lines))

    comparison = ctx.get("comparison")
    holdout = ctx.get("holdout")
    lines = []
    if comparison:
        for row in comparison:
            if row["target"] == "I":
                lines.append(f"{row['model']} in-sample fit on I: MSE={row['MSE']:.2f}, MAE={row['MAE']:.2f}")
        best = _best_model(comparison)
        lines.append(f"Model fit assessment: best in-sample model for I is {best}.")
    else:
        lines.append("Model fit assessment not available.")
    sections.append(("2. Model fit assessment", lines))

    estimates = ctx.get("estimates")
    lines = []
    if estimates:
        for res in estimates:
            params = ", ".join(f"{k}={v:.5g}" for k, v in res["parameters"].items())
            lines.append(f"{res['model']}: {params} (RMSE={res['rmse']:.2f}, converged={res['success']})")
    else:
        lines.append("Parameter estimation not available.")
    sections.append(("3. Parameter estimation results", lines))

    lines = []
    if holdout:
        for row in holdout:
            if row["target"] == "I":
                lines.append(f"{row['model']} hold-out on I: MSE={row['MSE']:.2f}, MAE={row['MAE']:.2f}")
        lines.append(f"Prediction accuracy: best hold-out model for I is {_best_model(holdout)}.")
    else:
        lines.append("Prediction accuracy analysis not available.")
    sections.append(("4. Prediction accuracy", lines))

    elasticities = ctx.get("elasticities")
    lines = []
    if elasticities:
        for metric, values in elasticities.items():
            ranked = sorted(values.items(),
                            key=lambda kv: -abs(kv[1]) if kv[1] == kv[1] else 0.0)
            lines.append(f"{metric}: most sensitive parameter is {ranked[0][0]} "
                         f"(elasticity {ranked[0][1]:.3f})")
    else:
        lines.append("Sensitivity analysis not available.")
    sections.append(("5. Sensitivity analysis", lines))

    lines = []
    effect = ctx.get("isolation_effect")
    if effect:
        lines.append(f"Peak infections reduced by {_fmt_pct(effect['peak_reduction_pct'])} "
                     "by isolation (7-state model).")
        lines.append(f"Cumulative infections reduced by {_fmt_pct(effect['cumulative_reduction_pct'])}.")
    strategies = ctx.get("isolation_strategies")
    if strategies:
        for row in strategies:
            lines.append(f"Spatial strategy {row['strategy']}: mean cumulative infections = "
                         f"{row['mean_cumulative_infections']:.1f} (std {row['std_cumulative_infections']:.1f}), "
                         f"mean peak = {row['mean_peak_infected']:.1f}")
    if not lines:
        lines.append("Isolation analysis not available.")
    sections.append(("6. Isolation effectiveness", lines))

    lines = []
    latent = ctx.get("latent")
    if latent:
        for row in latent:
            lines.append(f"Exposed infectiousness factor {row['infectious_factor_E']:.2f}: "
                         f"burden={row['infection_burden']:.1f}, "
                         f"cumulative infections={row['cumulative_infections']:.1f}")
    else:
        lines.append("Latent period comparison not available.")
    sections.append(("7. Model comparison conclusions", lines))

    lines = [f"{name}: {state}" for name, state in status.items()]
    sections.append(("8. Pipeline execution status", lines))
    return sections


def write_analysis_summary(sections: Sequence[Tuple[str, Sequence[str]]], path: PathLike) -> Path:
    """Write the analysis summary report as plain text."""
    lines = ["Analysis summary", "=" * 16, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(f"  {entry}" for entry in body)
        lines.append("")
    return write_lines(path, lines)
