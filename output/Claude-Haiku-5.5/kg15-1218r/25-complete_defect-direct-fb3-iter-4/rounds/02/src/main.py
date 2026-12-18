"""Main entry point: runs all modules and writes every output file.

Usage (from the project root):
    python src/main.py [--config config/model_config.json] [--data data/epidemic_data.xlsx]
                       [--skip-spatial]
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

from config import (
    CONFIG_PATH,
    EXPECTED_RAW_ROWS,
    FRAMES_DIR,
    IMAGES_DIR,
    PROCESSED_DIR,
    RAW_DATA_PATH,
    RESULTS_DIR,
    REPORTS_DIR,
    ensure_output_dirs,
    load_config,
    save_config,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_models,
    latent_period_comparison,
    sensitivity_analysis,
    summarize_sensitivity,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator
from validation import check_input_integrity, check_result_consistency
from visualization import (
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_timeseries,
    save_spatial_frame,
)
import report

LOGGER = logging.getLogger("main")


def run_classic_models(cfg):
    """Run and plot the SI, SIR and SEIR models."""
    si_result = SIModel(cfg["si"]).run_simulation()
    plot_si_model(si_result, IMAGES_DIR / "SI_model_result.png")
    for issue in check_result_consistency(si_result, cfg["si"]["N"]):
        LOGGER.warning("SI consistency: %s", issue)

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, IMAGES_DIR / "SIR_model_result.png")
    LOGGER.info("SIR basic reproduction number R0 = beta/gamma = %.4f",
                sir_model.basic_reproduction_number)
    for issue in check_result_consistency(sir_result, sir_model.N):
        LOGGER.warning("SIR consistency: %s", issue)

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    report.write_seir_summary(PROCESSED_DIR / "seir_summary.txt", seir_result)
    for issue in check_result_consistency(seir_result, seir_model.N):
        LOGGER.warning("SEIR consistency: %s", issue)

    return {"SIR R0 (beta/gamma)": sir_model.basic_reproduction_number,
            "SEIR R0 (basic)": seir_result["R0_basic"]}


def run_real_data_analysis(cfg, data_path):
    """Load the Hubei data, write standardised files and fit SI, SIR and SEIR models."""
    real = cfg["real_data"]
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        LOGGER.error("Real-data analysis skipped: could not load %s", data_path)
        return None
    issues = check_input_integrity(processor.raw_data, EXPECTED_RAW_ROWS)
    for issue in issues:
        LOGGER.warning("Data check: %s", issue)
    LOGGER.info("Automatic corrections applied to raw series: %d", processor.corrections)

    population = float(real["population"])
    daily = processor.compute_daily_states(population)
    processor.save_daily_states(PROCESSED_DIR)

    i_obs = daily["I"].to_numpy(dtype=float)
    r_obs = daily["R"].to_numpy(dtype=float)
    c_obs = i_obs + r_obs

    estimator = ParameterEstimator(population, i_obs, r_obs, dt=real["fit_dt"])
    estimates = {}
    for name in ("SI", "SIR", "SEIR"):
        try:
            estimates[name] = estimator.fit(name)
            LOGGER.info("%s estimate: %s", name, estimates[name]["parameters"])
        except RuntimeError as exc:
            LOGGER.error("Estimation for %s failed: %s", name, exc)
    if not estimates:
        return None

    report.write_parameter_estimation(RESULTS_DIR / "parameter_estimation.txt", estimates)
    comparison = compare_models(c_obs, i_obs, estimates)
    report.write_model_comparison(RESULTS_DIR / "model_comparison.txt", comparison)

    predictions = {name: est["predicted"]["C"] for name, est in estimates.items()}
    plot_real_data_fit(daily["date"].to_numpy(), c_obs, predictions,
                       IMAGES_DIR / "real_data_fit.png")
    return {
        "data_info": {"rows": len(processor.raw_data), "population": population,
                      "corrections": processor.corrections, "issues": issues},
        "estimates": estimates,
        "comparison": comparison,
    }


def run_evaluation(cfg):
    """Sensitivity analysis and latent-period comparison (classic SIR/SEIR)."""
    evaluation = cfg["evaluation"]
    df = sensitivity_analysis(cfg["sir"], cfg["seir"], evaluation["sensitivity_factors"])
    df.to_csv(RESULTS_DIR / "sensitivity_analysis.csv", index=False)
    sens_lines = summarize_sensitivity(df)
    report.write_sensitivity_summary(RESULTS_DIR / "sensitivity_analysis_summary.txt", sens_lines)

    latent_rows = latent_period_comparison(cfg["seir"], evaluation["latent_infectivity"])
    report.write_latent_period_comparison(RESULTS_DIR / "latent_period_comparison.txt", latent_rows)
    return {"sensitivity_lines": sens_lines, "latent_rows": latent_rows}


def _state_dict(model):
    """Collect model output arrays into a dict for plotting."""
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}


def run_isolation_model(cfg):
    """Run the isolation SEIR model with and without isolation measures."""
    iso_cfg = cfg["isolation_seir"]
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()
    base_cfg = dict(iso_cfg)
    base_cfg["q"] = 0.0
    base_cfg["alpha"] = 0.0
    baseline = IsolationSEIRModel(base_cfg)
    baseline.solve_ode()

    plot_isolation_comparison(_state_dict(baseline), _state_dict(isolated),
                              IMAGES_DIR / "isolation_comparison.png")

    total = isolated.N
    infected_iso = (isolated.S[0] - isolated.S - isolated.Sq)[-1] / total
    infected_base = (baseline.S[0] - baseline.S - baseline.Sq)[-1] / total
    info = {
        "peak_I_baseline": float(baseline.I.max()),
        "peak_I_isolation": float(isolated.I.max()),
        "infected_baseline": float(infected_base),
        "infected_isolation": float(infected_iso),
    }
    for issue in check_result_consistency(
            {"S": isolated.S, "E": isolated.E, "I": isolated.I, "Sq": isolated.Sq,
             "Eq": isolated.Eq, "H": isolated.H, "R": isolated.R}, total):
        LOGGER.warning("Isolation model consistency: %s", issue)
    return info


def run_spatial_model(cfg, frame_interval):
    """Run the spatial Brownian model with isolation, save frames and time series."""
    sp_cfg = cfg["spatial"]
    model = SpatialBrownianModel(sp_cfg)

    def frame_callback(day, current):
        if day % frame_interval == 0:
            save_spatial_frame(current, day, FRAMES_DIR / f"frame_{day}.png")

    history = model.run_simulation(frame_callback=frame_callback)
    plot_spatial_timeseries(history, IMAGES_DIR / "spatial_brownian_timeseries.png")

    control_cfg = dict(sp_cfg)
    control_cfg["v1"] = 0.0
    control_cfg["v2"] = 0.0
    control = SpatialBrownianModel(control_cfg)
    control_history = control.run_simulation()

    n = model.num_individuals
    info = {
        "num_individuals": n,
        "peak_I_isolation": float(history["I"].max()),
        "peak_I_control": float(control_history["I"].max()),
        "infected_isolation": float((n - history["S"][-1]) / n),
        "infected_control": float((n - control_history["S"][-1]) / n),
    }
    return info


def main(argv=None):
    """Run the whole project. Returns 0 on full success, 1 if any stage failed."""
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion epidemic models")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--data", default=str(RAW_DATA_PATH), help="Hubei Excel data file")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulation")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_dirs()
    cfg = load_config(args.config)
    if not CONFIG_PATH.exists():
        save_config(CONFIG_PATH, cfg)

    failures = []

    def stage(name, func, *call_args):
        """Run one pipeline stage; record failures without aborting the run."""
        try:
            return func(*call_args)
        except Exception:  # keep the remaining stages running
            LOGGER.exception("Stage '%s' failed", name)
            failures.append(name)
            return None

    classic_info = stage("classic models", run_classic_models, cfg)
    real = stage("real data", run_real_data_analysis, cfg, Path(args.data))
    isolation_info = stage("isolation model", run_isolation_model, cfg)
    spatial_info = None
    if not args.skip_spatial:
        frame_interval = max(1, int(cfg["output"]["frame_interval"]))
        spatial_info = stage("spatial model", run_spatial_model, cfg, frame_interval)
    evaluation = stage("evaluation", run_evaluation, cfg)

    sections = report.build_analysis_sections(
        data_info=real["data_info"] if real else None,
        estimates=real["estimates"] if real else None,
        comparison_rows=real["comparison"] if real else None,
        sensitivity_lines=evaluation["sensitivity_lines"] if evaluation else None,
        latent_rows=evaluation["latent_rows"] if evaluation else None,
        isolation_info=isolation_info,
        spatial_info=spatial_info,
        classic_info=classic_info,
    )
    stage("report", report.write_analysis_summary, REPORTS_DIR / "analysis_summary.txt", sections)

    if failures:
        LOGGER.error("Completed with failed stages: %s", ", ".join(failures))
        return 1
    LOGGER.info("All stages completed; outputs written under %s", Path(IMAGES_DIR).parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
