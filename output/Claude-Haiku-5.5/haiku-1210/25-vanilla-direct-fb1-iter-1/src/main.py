"""Program entry point: runs all models, the real-data pipeline, analyses and the report.

Usage (from the project root):  python src/main.py
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Dict

import numpy as np

import config as cfg
from data_processing import DataProcessor
from model_evaluation import (run_isolation_comparison, run_latent_period_comparison,
                              run_model_comparison, run_parameter_sensitivity,
                              run_spatial_isolation_scenarios, summarize_curve,
                              write_latent_period_comparison, write_model_comparison,
                              write_sensitivity_summary)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: F401
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.si_model import SIModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_sir, write_estimation_report
from visualization import (plot_isolation_comparison, plot_seir_result, plot_si_result,
                           plot_sir_result, plot_spatial_timeseries, save_spatial_frames)

LOGGER = logging.getLogger("epidemic")


def run_si(configs: dict, facts: dict) -> None:
    """SI model simulation and figure."""
    result = SIModel(configs["SI"]).run_simulation()
    plot_si_result(result, cfg.IMAGE_DIR / "SI_model_result.png")
    facts["SI"] = {"final_S": float(result["S"][-1]), "final_I": float(result["I"][-1])}


def run_sir(configs: dict, facts: dict) -> None:
    """SIR model simulation, figures, and demonstration of edge-case error handling."""
    model = SIRModel(configs["SIR"])
    result = model.run_simulation()
    plot_sir_result(result, cfg.IMAGE_DIR / "SIR_model_result.png")
    peak_i, peak_day = summarize_curve(result["time"], result["I"])
    facts["SIR"] = {"R0": model.basic_reproduction_number, "peak_I": peak_i,
                    "peak_day": peak_day, "final_R": float(result["R"][-1])}
    try:
        SIRModel({"gamma": 0})
    except ValueError as exc:
        facts["SIR"]["edge_case_gamma0"] = str(exc)
        LOGGER.info("Edge case handled (gamma=0): %s", exc)
    try:
        SIRModel({"beta": -0.05})
    except ValueError as exc:
        facts["SIR"]["edge_case_negative_beta"] = str(exc)
        LOGGER.info("Edge case handled (negative beta): %s", exc)


def run_seir(configs: dict, facts: dict) -> None:
    """SEIR model simulation, figure and summary file."""
    model = SEIRModel(configs["SEIR"])
    result = model.run_simulation()
    plot_seir_result(result, cfg.IMAGE_DIR / "SEIR_model_result.png")
    peak_i, peak_day = summarize_curve(result["time"], result["I"])
    facts["SEIR"] = {"R0": result["R0_basic"], "peak_I": peak_i, "peak_day": peak_day,
                     "final_R": float(result["R"][-1])}
    lines = ["SEIR model summary", f"N = {model.N}", f"R0 (basic) = {result['R0_basic']:.4f}",
             f"peak infectious = {peak_i:.2f} on day {peak_day:.0f}",
             f"final recovered = {result['R'][-1]:.2f}", ""]
    lines.append("day\tS\tE\tI\tR")
    for d in range(0, len(result["time"]), 10):
        lines.append(f"{d}\t{result['S'][d]:.2f}\t{result['E'][d]:.2f}\t"
                     f"{result['I'][d]:.2f}\t{result['R'][d]:.2f}")
    cfg.write_text(cfg.PROCESSED_DIR / "seir_summary.txt", "\n".join(lines) + "\n")


def run_real_data(configs: dict, facts: dict) -> None:
    """Load Hubei data, preprocess, export standardized files, estimate parameters and compare models."""
    processor = DataProcessor()
    loaded = processor.load_raw_data(cfg.RAW_DATA_FILE)
    processor.save_match_log(cfg.RESULT_DIR / "column_matching_log.txt")
    if not loaded:
        raise RuntimeError(f"could not load real data from {cfg.RAW_DATA_FILE}; "
                           f"see column_matching_log.txt")
    population = float(configs["DATA"]["population"])
    processor.compute_compartments(population)
    processor.save_processed_data(cfg.PROCESSED_DIR)
    series = processor.get_series()
    t, I_obs, R_obs, N = series["time"], series["I"], series["R"], series["N"]

    sir_fit = fit_sir(t, I_obs, R_obs, N)
    seir_fit = fit_seir(t, I_obs, R_obs, N)
    write_estimation_report({"SIR": sir_fit, "SEIR": seir_fit, "N": N, "n_days": len(t)},
                            cfg.RESULT_DIR / "parameter_estimation.txt")

    comparison = run_model_comparison(series, sir_fit, seir_fit)
    write_model_comparison(comparison, cfg.RESULT_DIR / "model_comparison.txt")
    facts["data"] = {"mapping_accuracy": processor.mapping_accuracy,
                     "match_log_lines": len(processor.match_log),
                     "integrity_issues": processor.integrity_issues,
                     "N": N, "n_days": len(t),
                     "I_max": float(np.max(I_obs)), "R_final": float(R_obs[-1])}
    facts["fits"] = {"SIR": sir_fit, "SEIR": seir_fit}
    facts["comparison"] = comparison


def run_isolation(configs: dict, facts: dict) -> None:
    """Seven-state isolation SEIR model with before/after comparison figure."""
    before, after = run_isolation_comparison(configs["ISOLATION"])
    plot_isolation_comparison(before, after, cfg.IMAGE_DIR / "isolation_comparison.png")
    peak_before, day_before = summarize_curve(before.time, before.I)
    peak_after, day_after = summarize_curve(after.time, after.I)
    total_before = float(before.N - before.S[-1] - before.Sq[-1])
    total_after = float(after.N - after.S[-1] - after.Sq[-1])
    facts["isolation"] = {
        "peak_before": peak_before, "day_before": day_before,
        "peak_after": peak_after, "day_after": day_after,
        "total_before": total_before, "total_after": total_after,
        "peak_reduction": (peak_before - peak_after) / peak_before if peak_before > 0 else 0.0,
    }


def run_spatial(configs: dict, facts: dict) -> None:
    """Spatial Brownian model: time series, animation frames and isolation scenarios."""
    model = SpatialBrownianModel(configs["SPATIAL"])
    result = model.run_simulation()
    plot_spatial_timeseries(result, cfg.IMAGE_DIR / "spatial_brownian_timeseries.png")
    save_spatial_frames(model.snapshots, model.grid_size, cfg.FRAME_DIR)
    peak_i, peak_day = summarize_curve(result["time"], result["I"])
    scenarios = run_spatial_isolation_scenarios(configs["SPATIAL"])
    facts["spatial"] = {"peak_I": peak_i, "peak_day": peak_day,
                        "final_R": float(result["R"][-1]),
                        "total_infected": float(result["E"][-1] + result["I"][-1] + result["R"][-1]),
                        "frames": len(model.snapshots), "scenarios": scenarios}


def run_sensitivity(configs: dict, facts: dict) -> None:
    """Parameter sensitivity analysis written to CSV and summary text."""
    df = run_parameter_sensitivity(configs, configs["SENSITIVITY"]["variations"])
    df.to_csv(cfg.RESULT_DIR / "sensitivity_analysis.csv", index=False)
    write_sensitivity_summary(df, cfg.RESULT_DIR / "sensitivity_analysis_summary.txt")
    facts["sensitivity_rows"] = int(len(df))


def run_latent(configs: dict, facts: dict) -> None:
    """Compare SEIR with and without infectiousness during the incubation period."""
    results = run_latent_period_comparison(configs["SEIR"])
    write_latent_period_comparison(results, cfg.RESULT_DIR / "latent_period_comparison.txt")
    facts["latent"] = results


def build_report(facts: dict, status: Dict[str, str]) -> str:
    """Compose the analysis summary text from collected results."""
    def fmt(value, digits=4):
        if isinstance(value, float):
            return f"{value:.{digits}f}"
        return str(value)

    lines = ["ANALYSIS SUMMARY", "=" * 60, "", "Module status:"]
    lines += [f"  {name}: {state}" for name, state in status.items()]
    lines.append("")

    lines.append("1. Classic model results")
    for key in ("SI", "SIR", "SEIR"):
        if key in facts:
            lines.append(f"  {key}: " + ", ".join(f"{k}={fmt(v)}" for k, v in facts[key].items()
                                                  if not k.startswith("edge_case")))
    for key in ("SIR",):
        if key in facts:
            for k in ("edge_case_gamma0", "edge_case_negative_beta"):
                if k in facts[key]:
                    lines.append(f"  {k}: {facts[key][k]}")
    lines.append("")

    lines.append("2. Model fit assessment and parameter estimation")
    if "fits" in facts:
        for name, fit in facts["fits"].items():
            lines.append(f"  {name}: R0 = {fmt(fit['R0'])}, RMSE(I) = {fmt(fit['rmse_I'], 2)}, "
                         f"RMSE(R) = {fmt(fit['rmse_R'], 2)}")
            for param, value in fit["params"].items():
                lines.append(f"    {param} = {value:.6f} (SE {fit['std_errors'][param]:.6f})")
    if "data" in facts:
        lines.append(f"  Column mapping accuracy: {facts['data']['mapping_accuracy']:.0%}")
        if facts["data"]["integrity_issues"]:
            lines.append("  Integrity issues: " + "; ".join(facts["data"]["integrity_issues"]))
        else:
            lines.append("  Integrity issues: none")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    if "comparison" in facts:
        comp = facts["comparison"]
        for name in ("SIR", "SEIR", "Persistence baseline"):
            lines.append(f"  {name}: MSE(I) = {comp[name]['I']['mse']:.2f}, "
                         f"MAE(I) = {comp[name]['I']['mae']:.2f}")
        lines.append(f"  Best model for infectious counts: {comp['best_model_for_I']}")
    lines.append("")

    lines.append("4. Sensitivity analysis")
    lines.append(f"  Rows written to results/sensitivity_analysis.csv: "
                 f"{facts.get('sensitivity_rows', 'n/a')}")
    lines.append("  See results/sensitivity_analysis_summary.txt for elasticities.")
    lines.append("")

    lines.append("5. Model comparison conclusions")
    if "latent" in facts:
        for label, res in facts["latent"].items():
            lines.append(f"  {label}: peak I = {res['peak_infectious']:.2f}, "
                         f"total infected = {res['total_infected']:.2f}")
    if "isolation" in facts:
        iso = facts["isolation"]
        lines.append(f"  Isolation: peak infectious {iso['peak_before']:.2f} -> {iso['peak_after']:.2f} "
                     f"({iso['peak_reduction']:.1%} reduction)")
    if "spatial" in facts:
        sp = facts["spatial"]
        lines.append(f"  Spatial model: peak I = {sp['peak_I']:.2f}, frames saved = {sp['frames']}")
        for name, res in sp["scenarios"].items():
            lines.append(f"    {name}: peak I = {res['peak_infectious']:.2f}, "
                         f"total infected = {res['total_infected']:.2f}")
    lines.append("")
    return "\n".join(lines) + "\n"


def write_report(facts: dict, status: Dict[str, str]) -> None:
    """Write output/reports/analysis_summary.txt."""
    cfg.write_text(cfg.REPORT_DIR / "analysis_summary.txt", build_report(facts, status))


def run_step(name: str, func: Callable[[], None], status: Dict[str, str]) -> None:
    """Run one module; record success or failure so the remaining modules still run."""
    LOGGER.info("== %s ==", name)
    try:
        func()
        status[name] = "ok"
    except Exception as exc:  # isolate module failures from the rest of the program
        status[name] = f"failed ({exc})"
        LOGGER.error("%s failed: %s", name, exc)


def main() -> int:
    """Run the complete program. Returns 0 if every module succeeded, otherwise 1."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg.ensure_directories()
    if not cfg.CONFIG_FILE.exists():
        cfg.save_default_configs(cfg.CONFIG_FILE)
    configs = cfg.load_all_configs(cfg.CONFIG_FILE)

    status: Dict[str, str] = {}
    facts: dict = {}
    run_step("SI model", lambda: run_si(configs, facts), status)
    run_step("SIR model", lambda: run_sir(configs, facts), status)
    run_step("SEIR model", lambda: run_seir(configs, facts), status)
    run_step("Real data pipeline", lambda: run_real_data(configs, facts), status)
    run_step("Isolation SEIR model", lambda: run_isolation(configs, facts), status)
    run_step("Spatial Brownian model", lambda: run_spatial(configs, facts), status)
    run_step("Sensitivity analysis", lambda: run_sensitivity(configs, facts), status)
    run_step("Latent period comparison", lambda: run_latent(configs, facts), status)
    run_step("Analysis report", lambda: write_report(facts, status), status)

    failed = [name for name, state in status.items() if state != "ok"]
    if failed:
        LOGGER.warning("Completed with failures: %s", ", ".join(failed))
        return 1
    LOGGER.info("All modules completed. Outputs are in %s", cfg.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
