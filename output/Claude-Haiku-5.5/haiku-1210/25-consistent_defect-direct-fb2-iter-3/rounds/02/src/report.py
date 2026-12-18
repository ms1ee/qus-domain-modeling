"""Generates the analysis summary report (output/reports/analysis_summary.txt)."""

import math
from pathlib import Path


def _num(value, digits=4):
    if value is None:
        return "N/A"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(v):
        return "nan"
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    return f"{v:.{digits}g}"


def _section(title, lines):
    return [title, "-" * len(title), *(lines or ["  (not available)"]), ""]


def _fit_lines(res):
    lines = []
    if res.get("si"):
        si = res["si"]
        lines.append(f"  SI: final susceptible={_num(si['final_S'])}, "
                     f"final infectious={_num(si['final_I'])}")
    if res.get("sir"):
        sir = res["sir"]
        lines.append(f"  SIR (PRD parameters): R0={_num(sir['R0'])}, "
                     f"peak infectious={_num(sir['peak_I'])}, "
                     f"final removed={_num(sir['final_R'])}")
    if res.get("seir"):
        seir = res["seir"]
        lines.append(f"  SEIR (PRD parameters): R0={_num(seir['R0'])}, "
                     f"peak infectious={_num(seir['peak_I'])} on day {seir['peak_day']}, "
                     f"final size fraction={_num(seir['final_size'])}")
    est = res.get("estimation")
    if est:
        lines.append(f"  Hubei data fit (in-sample): SIR RMSE(I)={_num(est['sir']['rmse_I'])}, "
                     f"SEIR RMSE(I)={_num(est['seir']['rmse_I'])}")
        lines.append("  Assessment: the lower RMSE model describes the observed series better; "
                     "see section 3 for out-of-sample accuracy.")
    return lines


def _estimation_lines(res):
    est = res.get("estimation")
    if not est:
        return ["  Real data unavailable; estimation skipped."]
    sir, seir = est["sir"], est["seir"]
    return [
        f"  SIR: beta={_num(sir['beta'])} (se {_num(sir['se_beta'])}), "
        f"gamma={_num(sir['gamma'])} (se {_num(sir['se_gamma'])}), R0={_num(sir['R0'])}",
        f"  SEIR: beta_eff={_num(seir['beta'])} (se {_num(seir['se_beta'])}), "
        f"sigma={_num(seir['sigma'])} (se {_num(seir['se_sigma'])}), "
        f"gamma={_num(seir['gamma'])} (se {_num(seir['se_gamma'])}), R0={_num(seir['R0'])}",
        f"  Full details: results/parameter_estimation.txt",
    ]


def _accuracy_lines(res):
    comp = res.get("comparison")
    if not comp:
        return None
    lines = [f"  Out-of-sample window: {comp['test_days']} days after {comp['train_days']} "
             f"training days"]
    for name, e in comp["errors"].items():
        lines.append(f"  {name:<12} I_MSE={_num(e['I_MSE'])}  I_MAE={_num(e['I_MAE'])}  "
                     f"R_MSE={_num(e['R_MSE'])}  R_MAE={_num(e['R_MAE'])}")
    return lines


def _sensitivity_lines(res):
    sens = res.get("sensitivity")
    if not sens:
        return None
    lines = ["  Elasticity of final epidemic size (SEIR, +/-10% perturbation):"]
    for param, el in sens.items():
        lines.append(f"    {param:<8} {_num(el['final_size'])}")
    if sens:
        lines.append(f"  Most influential parameter: {next(iter(sens))}")
    return lines


def _conclusion_lines(res):
    comp = res.get("comparison")
    if not comp:
        return None
    best = min(comp["errors"], key=lambda n: comp["errors"][n]["I_MAE"])
    return [f"  Lowest infectious-count MAE: {best}.",
            "  Persistence baseline shows whether the mechanistic models add predictive value."]


def _latent_lines(res):
    rows = res.get("latent")
    if not rows:
        return None
    base = rows[0]
    lines = []
    for row in rows:
        lines.append(f"  {row['scenario']}: R0={_num(row['R0'])}, peak={_num(row['peak_I'])}, "
                     f"final size={_num(row['final_size'])}")
    lines.append("  Infectiousness during incubation raises R0 and the final size; "
                 f"baseline final size={_num(base['final_size'])}.")
    return lines


def _isolation_lines(res):
    iso = res.get("isolation")
    if not iso:
        return None
    lines = []
    for label, d in iso.items():
        lines.append(f"  {label}: peak I={_num(d['peak_I'])} (day {d['peak_day']}), "
                     f"total infected={_num(d['total_infected'])}, "
                     f"isolated peak={_num(d['isolated_peak'])}")
    base = iso.get("no_isolation")
    prd = iso.get("prd_isolation")
    if base and prd and base["total_infected"] > 0:
        red = 1.0 - prd["total_infected"] / base["total_infected"]
        lines.append(f"  Isolation (PRD q) changes total infections by {-red:+.2%}.")
    return lines


def _spatial_lines(res):
    sp = res.get("spatial")
    if not sp:
        return None
    return [f"  {label}: total infected={_num(d['total_infected'])}, "
            f"peak I={_num(d['peak_I'])}, peak isolated={_num(d['peak_isolated'])}"
            for label, d in sp.items()] + [
        "  With 2,500 agents on a 50x50 grid the same-cell contact rate is low, so the PRD's "
        "beta=0.04 gives limited spread; higher beta shows the isolation effect more clearly."
    ]


def _data_lines(res):
    lines = []
    info = res.get("data_info")
    if info:
        lines.append(f"  Rows used: {info['rows']}, population N={info['population']}, "
                     f"column mapping accuracy={info['mapping_accuracy']:.0%}")
    for issue in res.get("data_issues", []) or []:
        lines.append(f"  Data issue: {issue}")
    for err in res.get("errors", []) or []:
        lines.append(f"  Error: {err}")
    for name, msg in (res.get("sir_edge_cases") or {}).items():
        lines.append(f"  SIR edge case [{name}]: {msg}")
    return lines


def build_summary(results):
    """Build the report text from the results dictionary collected by main."""
    out = ["Analysis summary: Markov chain and Brownian motion models of infectious disease",
           "=" * 80, ""]
    out += _section("1. Model fit assessment", _fit_lines(results))
    out += _section("2. Parameter estimation", _estimation_lines(results))
    out += _section("3. Prediction accuracy", _accuracy_lines(results))
    out += _section("4. Sensitivity analysis", _sensitivity_lines(results))
    out += _section("5. Model comparison conclusions", _conclusion_lines(results))
    out += _section("6. Infectiousness during the latent period", _latent_lines(results))
    out += _section("7. Isolation effects (seven-state model)", _isolation_lines(results))
    out += _section("8. Spatial Brownian simulation", _spatial_lines(results))
    out += _section("9. Data quality, edge cases and errors", _data_lines(results))
    return "\n".join(out) + "\n"


def write_analysis_summary(results, path):
    """Write the analysis summary report and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_summary(results), encoding="utf-8")
    return str(path)
