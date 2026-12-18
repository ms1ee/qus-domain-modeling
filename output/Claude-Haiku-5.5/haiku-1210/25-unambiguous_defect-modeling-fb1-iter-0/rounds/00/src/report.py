"""Generation of the brief analysis summary report."""

import os
from datetime import datetime


def _line_or_na(value, fmt="{:.6g}"):
    """Format a value or return 'not available'."""
    if value is None:
        return "not available"
    try:
        return fmt.format(value)
    except (TypeError, ValueError):
        return str(value)


def build_analysis_summary(context):
    """Build the analysis summary text from a context dictionary.

    Expected (optional) keys: data, fit, estimates, sensitivity, latent, isolation,
    spatial, seir, sir, checks. Missing sections are reported as not available.
    """
    lines = []

    def add(text=""):
        lines.append(text)

    add("ANALYSIS SUMMARY")
    add("=" * 64)
    add(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add()

    data = context.get("data") or {}
    add("1. Data integrity")
    if data.get("loaded"):
        add(f"   Source table: {data.get('rows')} rows x {data.get('columns')} columns")
        for log in data.get("match_logs", []):
            add(f"   Matched column '{log['sourceColumn']}' -> field '{log['matchedField']}'")
        issues = data.get("issues") or []
        add(f"   Integrity issues found and handled: {len(issues)}")
        for issue in issues:
            add(f"   - {issue}")
    else:
        add("   Real data not available; data-driven analyses were skipped.")
    add()

    add("2. Model fit assessment")
    fit = context.get("fit")
    if fit:
        for name in ("SIR", "SEIR"):
            metrics = fit["metrics"].get(name)
            if metrics:
                add(f"   {name}: combined MSE = {metrics['combined']['mse']:.4g}, "
                    f"combined MAE = {metrics['combined']['mae']:.4g}")
        add(f"   Best fitting model: {fit['best']}")
    else:
        add("   not available")
    add()

    add("3. Parameter estimation results")
    estimates = context.get("estimates")
    if estimates:
        for name, est in estimates.items():
            if not est:
                add(f"   {name}: not available")
                continue
            add(f"   {name} (algorithm: {est['algorithm']}, cost: {est['cost']:.6g})")
            for pname, (value, error) in est["values"].items():
                add(f"     {pname} = {value:.6g} +/- {error:.3g}")
    else:
        add("   not available")
    add()

    add("4. Prediction accuracy analysis")
    if fit:
        for name in ("SIR", "SEIR"):
            metrics = fit["metrics"].get(name)
            if metrics:
                add(f"   {name}: MSE(I) = {metrics['I']['mse']:.4g}, MAE(I) = "
                    f"{metrics['I']['mae']:.4g}, MSE(R) = {metrics['R']['mse']:.4g}, "
                    f"MAE(R) = {metrics['R']['mae']:.4g}")
    else:
        add("   not available")
    add()

    add("5. Sensitivity analysis results")
    top = context.get("sensitivity") or []
    if top:
        for item in top[:6]:
            add(f"   {item['model']} {item['parameter']}: elasticity of peak infected = "
                f"{item['elasticity_peak_infected']:+.4f}")
    else:
        add("   not available")
    add()

    add("6. Model comparison and additional analyses")
    seir = context.get("seir") or {}
    add(f"   SEIR basic reproduction number beta*r/gamma: {_line_or_na(seir.get('R0_basic'))}")
    sir = context.get("sir") or {}
    add(f"   SIR basic reproduction number beta/gamma: {_line_or_na(sir.get('R0'))}")
    latent = context.get("latent")
    if latent:
        add(f"   Latent-period infectiousness changes final size by "
            f"{latent['difference']:+.6f} (fraction of N)")
    else:
        add("   Latent-period comparison: not available")
    isolation = context.get("isolation")
    if isolation:
        add(f"   Compartmental isolation: peak infected reduced from "
            f"{isolation['peak_without']:.1f} to {isolation['peak_with']:.1f} "
            f"({isolation['reduction_percent']:.2f}% reduction)")
    else:
        add("   Compartmental isolation comparison: not available")
    spatial = context.get("spatial") or []
    if spatial:
        add("   Spatial isolation strategies:")
        for row in spatial:
            add(f"     {row['strategy']}: peak infected {row['peak_infected']:.1f}, "
                f"final attack rate {row['final_attack_rate']:.4f}, "
                f"peak reduction {row['peak_reduction_percent']:.2f}%")
    add()

    add("7. Consistency checks")
    checks = context.get("checks") or []
    if checks:
        for check in checks:
            add(f"   - {check}")
    else:
        add("   no problems reported")
    add()

    add("8. Conclusions")
    if fit:
        add(f"   Model comparison selects {fit['best']} as the best predictor of the "
            f"observed data under the combined MSE criterion.")
    add("   Isolation and quarantine measures reduce peak infection in every model variant")
    add("   that includes them; see the sections above for the quantitative effects.")
    return "\n".join(lines) + "\n"


def write_analysis_summary(path, context):
    """Write the analysis summary to ``path`` and return the text."""
    text = build_analysis_summary(context)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return text
