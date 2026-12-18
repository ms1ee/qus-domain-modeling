"""Program entry point: runs all models, the data pipeline, evaluations and the report.

Usage (from the project root):
    python src/main.py
"""

import logging
import sys

from config import (
    DATA_OUT_DIR,
    IMAGES_DIR,
    PRD_PARAMETERS,
    RAW_EXCEL_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAMES_DIR,
    ensure_output_dirs,
    save_json,
    setup_logging,
)
from data_processing import DataProcessor
from model_evaluation import (
    latent_period_comparison,
    out_of_sample_comparison,
    run_isolation_scenarios,
    run_spatial_scenarios,
    scenario_label,
    sensitivity_analysis,
    summarize_sensitivity,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
    write_spatial_effect,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: F401 (documented API)
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from parameter_estimation import estimate_all, write_parameter_estimation
from report import write_analysis_summary
from visualization import (
    plot_data_fit,
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def check_sir_edge_cases():
    """Feed invalid and edge-case SIR configurations and report how each is handled."""
    base = PRD_PARAMETERS["sir"]
    cases = {
        "gamma = 0 (valid, SI limit)": {**base, "gamma": 0.0},
        "negative beta": {**base, "beta": -0.05},
        "negative gamma": {**base, "gamma": -0.1},
        "population N = 0": {**base, "N": 0},
        "inconsistent initial conditions": {**base, "S0": 9000},
        "dt out of range": {**base, "dt": 2.0},
        "non-positive simulation length": {**base, "days": 0},
    }
    outcome = {}
    for name, cfg in cases.items():
        try:
            model = SIRModel(cfg)
            model.run_simulation()
            r0 = model.basic_reproduction_number
            outcome[name] = f"accepted, R0={r0}, no division-by-zero error"
        except ValueError as exc:
            outcome[name] = f"rejected: {exc}"
    return outcome


def step_si(results):
    """SI model simulation and plot."""
    model = SIModel(PRD_PARAMETERS["si"])
    res = model.run_simulation()
    plot_si(res, IMAGES_DIR / "SI_model_result.png")
    results["si"] = {"final_S": float(res["S"][-1]), "final_I": float(res["I"][-1])}


def step_sir(results):
    """SIR model simulation, plots, and edge-case checks."""
    model = SIRModel(PRD_PARAMETERS["sir"])
    res = model.run_simulation()
    plot_sir(res, IMAGES_DIR / "SIR_model_result.png")
    results["sir"] = {
        "R0": model.basic_reproduction_number,
        "peak_I": float(res["I"].max()),
        "final_R": float(res["R"][-1]),
    }
    results["sir_edge_cases"] = check_sir_edge_cases()


def step_seir(results):
    """SEIR model simulation, plot and summary file."""
    model = SEIRModel(PRD_PARAMETERS["seir"])
    res = model.run_simulation()
    plot_seir(res, IMAGES_DIR / "SEIR_model_result.png")
    peak = int(res["I"].argmax())
    results["seir"] = {
        "R0": res["R0_basic"],
        "peak_I": float(res["I"][peak]),
        "peak_day": peak,
        "final_size": float((model.N - res["S"][-1]) / model.N),
    }
    summary_path = DATA_OUT_DIR / "seir_summary.txt"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        "SEIR model summary\n"
        f"R0 (basic reproduction number): {results['seir']['R0']:.4g}\n"
        f"Peak infectious: {results['seir']['peak_I']:.2f} on day {peak}\n"
        f"Final size fraction: {results['seir']['final_size']:.4f}\n",
        encoding="utf-8",
    )


def step_data(results):
    """Load Hubei data, write raw CSV and processed S/E/I/R text files."""
    data_cfg = PRD_PARAMETERS["data"]
    processor = DataProcessor()
    ok = processor.load_raw_data(RAW_EXCEL_PATH)
    results["data_mapping_log"] = processor.mapping_log
    if not ok:
        logger.warning("Real data unavailable; data-driven steps will be skipped")
        results["daily"] = None
        return
    processor.save_raw_csv(DATA_OUT_DIR / "raw_data.csv")
    daily = processor.compute_daily_seir(data_cfg["population"], data_cfg["incubation_days"])
    processor.save_processed_files(daily, DATA_OUT_DIR, data_cfg["population"])
    results["daily"] = daily
    results["data_issues"] = processor.integrity_issues
    results["data_info"] = {
        "rows": len(daily),
        "population": data_cfg["population"],
        "mapping_accuracy": processor.mapping_accuracy,
    }


def step_estimation(results):
    """Fit SIR and SEIR to the real data and write the estimation file."""
    daily = results.get("daily")
    if daily is None:
        return
    data_cfg = PRD_PARAMETERS["data"]
    est = estimate_all(daily, data_cfg["population"], data_cfg["estimation_method"])
    write_parameter_estimation(est, RESULTS_DIR / "parameter_estimation.txt")
    plot_data_fit(
        daily["date"].to_numpy(),
        {"I": daily["I"].to_numpy(float), "R": daily["R"].to_numpy(float)},
        {"SIR I": est["sir"]["fitted_I"], "SIR R": est["sir"]["fitted_R"],
         "SEIR I": est["seir"]["fitted_I"]},
        IMAGES_DIR / "data_model_fit.png",
    )
    results["estimation"] = est


def step_comparison(results):
    """Out-of-sample prediction error comparison."""
    daily = results.get("daily")
    if daily is None:
        return
    data_cfg = PRD_PARAMETERS["data"]
    comp = out_of_sample_comparison(daily, data_cfg["population"], data_cfg["split_ratio"],
                                    data_cfg["estimation_method"])
    write_model_comparison(comp, RESULTS_DIR / "model_comparison.txt")
    results["comparison"] = comp


def step_isolation(results):
    """Seven-state isolation SEIR model and comparison figure."""
    scenarios = run_isolation_scenarios(PRD_PARAMETERS["isolation_seir"])
    plot_isolation_comparison(scenarios, IMAGES_DIR / "isolation_comparison.png")
    results["isolation"] = {
        label: {k: v[k] for k in ("peak_I", "peak_day", "isolated_peak", "total_infected")}
        for label, v in scenarios.items()
    }


def step_spatial(results):
    """Spatial Brownian simulations, frames, time series and isolation effect."""
    spatial_cfg = PRD_PARAMETERS["spatial"]
    outputs = run_spatial_scenarios(spatial_cfg)
    main_label = scenario_label(spatial_cfg["beta"], True)
    main_res = outputs[main_label]["result"]
    plot_spatial_timeseries(main_res, IMAGES_DIR / "spatial_brownian_timeseries.png")
    save_spatial_frames(main_res["snapshots"], spatial_cfg["grid_size"], SPATIAL_FRAMES_DIR)
    write_spatial_effect(outputs, RESULTS_DIR / "spatial_isolation_effect.txt")
    results["spatial"] = {
        label: {k: v[k] for k in ("total_infected", "peak_I", "peak_isolated")}
        for label, v in outputs.items()
    }


def step_sensitivity(results):
    """Batch sensitivity analysis of the SEIR model."""
    df = sensitivity_analysis(PRD_PARAMETERS["seir"])
    summary = summarize_sensitivity(df)
    write_sensitivity_outputs(df, summary, RESULTS_DIR / "sensitivity_analysis.csv",
                              RESULTS_DIR / "sensitivity_analysis_summary.txt")
    results["sensitivity"] = summary


def step_latent(results):
    """Comparison of models with and without latent-period infectiousness."""
    rows = latent_period_comparison(PRD_PARAMETERS["seir"])
    write_latent_comparison(rows, RESULTS_DIR / "latent_period_comparison.txt")
    results["latent"] = rows


STEPS = (
    ("SI model", step_si),
    ("SIR model", step_sir),
    ("SEIR model", step_seir),
    ("data pipeline", step_data),
    ("parameter estimation", step_estimation),
    ("model comparison", step_comparison),
    ("isolation SEIR", step_isolation),
    ("spatial Brownian model", step_spatial),
    ("sensitivity analysis", step_sensitivity),
    ("latent-period comparison", step_latent),
)


def main():
    """Run every step; a failing step is logged and the remaining steps still run."""
    setup_logging()
    ensure_output_dirs()
    save_json(RESULTS_DIR / "model_parameters.json", PRD_PARAMETERS)
    results = {"errors": []}
    for name, func in STEPS:
        logger.info("Running step: %s", name)
        try:
            func(results)
        except Exception as exc:  # keep the program alive; record the failure
            logger.exception("Step '%s' failed", name)
            results["errors"].append(f"{name}: {exc}")
    report_path = write_analysis_summary(results, REPORTS_DIR / "analysis_summary.txt")
    logger.info("Analysis summary written to %s", report_path)
    logger.info("All outputs are under %s", RESULTS_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
