"""Plain-text report generation for the analysis summary."""

import os


def _fmt(value, spec=".4g"):
    """Format a number, returning 'n/a' for None."""
    if value is None:
        return "n/a"
    return format(float(value), spec)


def fit_assessment_lines(fits):
    """Lines describing the fitted parameters and fit quality of each model."""
    if not fits:
        return ["No parameter estimation results are available."]
    lines = []
    for model, fit in fits.items():
        params = ", ".join(f"{k} = {_fmt(v)}" for k, v in fit["parameters"].items())
        lines.append(f"{model}: {params}")
        if "R0_basic" in fit:
            lines.append(f"  R0 = {_fmt(fit['R0_basic'], '.4f')}")
        lines.append(
            f"  fit quality: R2(train) = {_fmt(fit['train']['R2'], '.3f')}, "
            f"MAE(train) = {_fmt(fit['train']['MAE'])}, "
            f"MAE(holdout) = {_fmt(fit['test']['MAE'])}, converged = {fit['success']}"
        )
    return lines


def comparison_lines(rows):
    """Lines summarising the prediction accuracy comparison."""
    if not rows:
        return ["No prediction comparison available."]
    return [
        f"{row['model']}: holdout MSE = {_fmt(row['test_MSE'])}, "
        f"holdout MAE = {_fmt(row['test_MAE'])}, full MAE = {_fmt(row['full_MAE'])}"
        for row in rows
    ]


def elasticity_lines(elasticities):
    """Lines listing the sensitivity elasticities ranked by magnitude."""
    if not elasticities:
        return ["No sensitivity analysis results are available."]
    ranked = sorted(elasticities.items(),
                    key=lambda kv: -abs(kv[1]) if kv[1] == kv[1] else 0.0)
    return [f"{name}: elasticity of peak I = {_fmt(value, '.4f')}" for name, value in ranked]


def write_analysis_summary(path, sections):
    """Write the analysis summary.

    Args:
        path: output file path.
        sections: list of (title, lines) tuples.

    Returns:
        the written file path.
    """
    lines = [
        "ANALYSIS SUMMARY",
        "Markov chains in infectious disease models and Brownian motion optimisation",
        "=" * 74,
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no results)"])
        lines.append("")
    file_path = os.fspath(path)
    os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return file_path
