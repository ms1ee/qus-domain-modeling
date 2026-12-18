"""Sensitivity analysis, prediction error comparison, latent-period study and reporting."""
import copy
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)


def error_metrics(observed, predicted):
    """Return MSE and MAE between observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted arrays must have the same shape")
    diff = pred - obs
    return {"MSE": float(np.mean(diff ** 2)), "MAE": float(np.mean(np.abs(diff)))}


def compare_models(I_obs, R_obs, fits, path):
    """Compute MSE/MAE for each fitted model and write results/model_comparison.txt."""
    rows = []
    for name, fit in fits.items():
        if "error" in fit:
            rows.append({"model": name, "target": "I", "MSE": np.nan, "MAE": np.nan,
                         "note": fit["error"]})
            continue
        m_i = error_metrics(I_obs, fit["pred_I"])
        rows.append({"model": name, "target": "I", "MSE": m_i["MSE"], "MAE": m_i["MAE"],
                     "note": ""})
        if fit.get("pred_R") is not None:
            m_r = error_metrics(R_obs, fit["pred_R"])
            rows.append({"model": name, "target": "R", "MSE": m_r["MSE"], "MAE": m_r["MAE"],
                         "note": ""})
        else:
            rows.append({"model": name, "target": "R", "MSE": np.nan, "MAE": np.nan,
                         "note": "model has no removed compartment prediction"})
    valid = [r for r in rows if r["target"] == "I" and not np.isnan(r["MSE"])]
    best = min(valid, key=lambda r: r["MSE"])["model"] if valid else "n/a"

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Model prediction error comparison (against observed data)", "",
             f"{'model':<8}{'target':<8}{'MSE':>16}{'MAE':>16}  note"]
    for r in rows:
        lines.append(f"{r['model']:<8}{r['target']:<8}{r['MSE']:>16.4f}{r['MAE']:>16.4f}  "
                     f"{r['note']}")
    lines += ["", f"Best model by MSE of infectious series: {best}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"rows": rows, "best_model": best}


def _metrics(result, N):
    """Summary metrics of an SEIR run."""
    I = result["I"]
    peak_idx = int(np.argmax(I))
    return {
        "peak_infected": float(I[peak_idx]),
        "peak_day": peak_idx,
        "final_removed": float(result["R"][-1]),
        "total_infected_fraction": float((N - result["S"][-1]) / N),
    }


def run_sensitivity(base_config, factors, csv_path, summary_path,
                    parameters=("beta", "sigma", "gamma", "r")):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by each factor; results go to a CSV file and an
    elasticity ranking (relative change of peak infections per relative change of
    the parameter) goes to the summary file.
    """
    N = float(base_config["N"])
    base_result = SEIRModel(base_config).run_simulation()
    base = _metrics(base_result, N)
    rows = [{"parameter": "baseline", "factor": 1.0, "value": np.nan, **base}]
    for p in parameters:
        for f in factors:
            cfg = copy.deepcopy(base_config)
            cfg[p] = float(base_config[p]) * f
            m = _metrics(SEIRModel(cfg).run_simulation(), N)
            rows.append({"parameter": p, "factor": f, "value": cfg[p], **m})
    df = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)

    ranking = {}
    for p in parameters:
        sub = df[(df["parameter"] == p) & (df["factor"] != 1.0)]
        elas = []
        for _, row in sub.iterrows():
            if base["peak_infected"] == 0 or row["factor"] == 1.0:
                continue
            rel_out = (row["peak_infected"] - base["peak_infected"]) / base["peak_infected"]
            elas.append(rel_out / (row["factor"] - 1.0))
        ranking[p] = float(np.mean(np.abs(elas))) if elas else 0.0
    ordered = sorted(ranking.items(), key=lambda kv: kv[1], reverse=True)

    lines = ["Sensitivity analysis summary (SEIR, peak infections)", "",
             f"Baseline peak infected = {base['peak_infected']:.2f} on day {base['peak_day']}",
             f"Baseline final removed = {base['final_removed']:.2f}", "",
             "Mean absolute elasticity of peak infections (most sensitive first):"]
    for p, value in ordered:
        lines.append(f"  {p}: {value:.4f}")
    lines.append("")
    lines.append(f"Most influential parameter: {ordered[0][0]}")
    summary_path = Path(summary_path)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"ranking": ordered, "csv": csv_path}


def latent_period_comparison(base_config, path):
    """Compare SEIR runs without and with infectiousness during the incubation period."""
    N = float(base_config["N"])
    scenarios = {"no infectiousness in incubation (eps=0.0)": 0.0,
                 "partial infectiousness in incubation (eps=0.5)": 0.5,
                 "full infectiousness in incubation (eps=1.0)": 1.0}
    results = {}
    for name, eps in scenarios.items():
        cfg = copy.deepcopy(base_config)
        cfg["latent_infectivity"] = eps
        results[name] = _metrics(SEIRModel(cfg).run_simulation(), N)
    base = results["no infectiousness in incubation (eps=0.0)"]
    lines = ["Latent-period infectiousness comparison (SEIR)", ""]
    for name, m in results.items():
        lines.append(name)
        lines.append(f"  peak infected = {m['peak_infected']:.2f} (day {m['peak_day']})")
        lines.append(f"  final removed = {m['final_removed']:.2f}")
        lines.append(f"  total infected fraction = {m['total_infected_fraction']:.4f}")
        if base["peak_infected"] > 0:
            rel = (m["peak_infected"] - base["peak_infected"]) / base["peak_infected"] * 100
            lines.append(f"  change in peak vs. baseline = {rel:+.2f}%")
        lines.append("")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return results


def write_seir_summary(path, result, config):
    """Write the SEIR run summary to output/data/seir_summary.txt."""
    N = float(config["N"])
    m = _metrics(result, N)
    lines = ["SEIR model summary", "",
             f"N = {N:g}, beta = {config['beta']}, sigma = {config['sigma']}, "
             f"gamma = {config['gamma']}, r = {config['r']}",
             f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
             f"Peak infected = {m['peak_infected']:.2f} on day {m['peak_day']}",
             f"Final removed = {m['final_removed']:.2f}",
             f"Final susceptible = {result['S'][-1]:.2f}"]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def build_analysis_summary(summary):
    """Build the text of output/reports/analysis_summary.txt from collected results."""
    lines = ["ANALYSIS SUMMARY", "=" * 60, ""]

    lines.append("1. Model fit assessment")
    data = summary.get("data", {})
    if data.get("loaded"):
        lines.append(f"   Real data loaded: {data.get('rows')} rows; column matching accuracy "
                     f"{data.get('accuracy', 0):.1f}%.")
        lines.append(f"   Data issues handled: {len(data.get('issues', []))}")
    else:
        lines.append("   Real data was not available; data-based analysis skipped.")
    for name, value in summary.get("model_runs", {}).items():
        lines.append(f"   {name}: {value}")
    lines.append("")

    lines.append("2. Parameter estimation results")
    for name, params in summary.get("estimates", {}).items():
        if "error" in params:
            lines.append(f"   {name}: failed ({params['error']})")
        else:
            text = ", ".join(f"{k}={v:.5g}" for k, v in params["params"].items())
            lines.append(f"   {name}: {text}")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    comp = summary.get("model_comparison")
    if comp:
        for r in comp["rows"]:
            if r["target"] == "I" and not np.isnan(r["MSE"]):
                lines.append(f"   {r['model']} (infectious): MSE={r['MSE']:.4g}, MAE={r['MAE']:.4g}")
        lines.append(f"   Best model by infectious-series MSE: {comp['best_model']}")
    else:
        lines.append("   Not available.")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    sens = summary.get("sensitivity")
    if sens:
        for p, v in sens["ranking"]:
            lines.append(f"   {p}: mean |elasticity| = {v:.4f}")
    else:
        lines.append("   Not available.")
    lines.append("")

    lines.append("5. Isolation, latent-period and spatial results")
    for key in ("isolation", "latent", "spatial"):
        for line in summary.get(key, []):
            lines.append(f"   {line}")
    lines.append("")

    lines.append("6. Model comparison conclusions")
    for line in summary.get("conclusions", []):
        lines.append(f"   - {line}")
    lines.append("")

    failures = summary.get("failures", [])
    lines.append(f"Steps with errors: {', '.join(failures) if failures else 'none'}")
    return "\n".join(lines) + "\n"
