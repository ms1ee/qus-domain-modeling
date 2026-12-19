"""Main entry point.

Runs the classic SI/SIR/SEIR models, the Hubei data pipeline and parameter estimation,
the isolation SEIR model, the spatial Brownian model, the model evaluation and writes
all outputs under output/ and the configuration under config/.

Usage:
    python src/main.py [--data PATH] [--skip-spatial]
"""

import argparse
import logging
import os
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from analysis import (  # noqa: E402
    compare_isolation_strategies,
    compare_latent_infectiousness,
    compare_prediction_errors,
    compute_elasticities,
    run_sensitivity_analysis,
    write_analysis_summary,
    write_latent_comparison,
    write_model_comparison,
    write_rows_as_text,
    write_sensitivity_outputs,
)
from config import default_configs, save_configs  # noqa: E402
from data_processing import HUBEI_POPULATION, DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import (  # noqa: E402
    ISOLATION_STRATEGIES,
    SpatialBrownianModel,
)
from parameter_estimation import (  # noqa: E402
    ParameterEstimator,
    predict_seir,
    predict_si,
    predict_sir,
    write_estimation_report,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_timeseries,
    save_spatial_frames,
)

PROJECT_ROOT = SRC_DIR.parent
DATA_FILE = PROJECT_ROOT / "data" / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
DATA_DIR = OUTPUT_DIR / "data"
RESULT_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"

logger = logging.getLogger("main")


def setup_logging():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def ensure_directories():
    for directory in (IMAGE_DIR, FRAME_DIR, DATA_DIR, RESULT_DIR, REPORT_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def run_stage(name, func, *args, **kwargs):
    """Run one stage; log and swallow exceptions so the other stages still run."""
    logger.info("=== Stage: %s ===", name)
    try:
        return func(*args, **kwargs)
    except Exception:  # keep the pipeline going and record the failure
        logger.exception("Stage '%s' failed", name)
        return None


def stage_si(configs, context):
    model = SIModel(configs["si"])
    result = model.run_simulation()
    plot_si_model(result, IMAGE_DIR / "SI_model_result.png")
    context["si"] = {"final_S": float(result["S"][-1]), "final_I": float(result["I"][-1])}


def stage_sir(configs, context):
    base = configs["sir"]
    model = SIRModel(base)
    result = model.run_simulation()
    plot_sir_model(result, IMAGE_DIR / "SIR_model_result.png", r0=model.r0)
    context["sir"] = {
        "R0": model.r0,
        "final_S": float(result["S"][-1]),
        "peak_I": float(np.max(result["I"])),
        "notes": list(model.notes),
    }

    checks = [
        ("negative beta", {"beta": -0.05}),
        ("negative gamma", {"gamma": -0.1}),
        ("zero days", {"days": 0}),
        ("initial conditions exceed N", {"S0": 20000}),
        ("population not integer", {"N": 1000.5}),
        ("gamma = 0 (edge case)", {"gamma": 0.0}),
    ]
    lines = []
    for label, change in checks:
        try:
            trial = SIRModel({**base, **change})
            trial.run_simulation()
            lines.append(f"{label}: accepted (R0={trial.r0})")
        except ValueError as exc:
            lines.append(f"{label}: rejected -> {exc}")
    logger.info("SIR parameter validation checks:\n%s", "\n".join(lines))
    context["sir"]["validation_checks"] = lines


def stage_seir(configs, context):
    model = SEIRModel(configs["seir"])
    result = model.run_simulation()
    plot_seir_model(result, IMAGE_DIR / "SEIR_model_result.png")
    peak_index = int(np.argmax(result["I"]))
    summary = {
        "R0_basic": result["R0_basic"],
        "peak_I": float(result["I"][peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_R": float(result["R"][-1]),
    }
    context["seir"] = {"R0_basic": summary["R0_basic"], "peak_I": summary["peak_I"],
                       "peak_day": summary["peak_day"]}
    with open(DATA_DIR / "seir_summary.txt", "w", encoding="utf-8") as handle:
        handle.write("SEIR MODEL SUMMARY\n" + "=" * 40 + "\n")
        for key, value in summary.items():
            handle.write(f"{key}: {value:.6g}\n")


def stage_isolation(configs, context):
    base = configs["isolation"]
    baseline = IsolationSEIRModel({**base, "q": 0.0, "alpha": 0.0})
    baseline.solve_ode()
    isolated = IsolationSEIRModel(base)
    isolated.solve_ode()
    plot_isolation_comparison(baseline, isolated, IMAGE_DIR / "isolation_comparison.png")
    context["iso"] = {
        "peak_I_no_isolation": float(np.max(baseline.I)),
        "peak_I_isolation": float(np.max(isolated.I)),
        "mass_balance_error": isolated.mass_balance_error(),
    }


def stage_data(configs, context):
    """Load data, write processed files, estimate parameters and compare predictions."""
    processor = DataProcessor()
    loaded = processor.load_raw_data(str(DATA_FILE))
    processor.write_matching_log(RESULT_DIR / "column_matching_log.txt")
    if not loaded:
        logger.error("Data file could not be processed; data-based stages are skipped.")
        context["data_note"] = f"data file {DATA_FILE} could not be loaded"
        return

    processor.save_raw_csv(DATA_DIR / "raw_epidemic_data.csv")
    est_cfg = configs["estimation"]
    comp = processor.compute_compartments(HUBEI_POPULATION,
                                          latent_days=int(est_cfg["latent_days"]))
    processor.write_processed_files(DATA_DIR, comp)

    I_obs = processor.series("I")
    R_obs = processor.series("R")
    E_obs = processor.series("E")
    N = float(HUBEI_POPULATION)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = float(R_obs[0])
    E0 = float(E_obs[0])
    days = len(I_obs) - 1

    estimator = ParameterEstimator(method=est_cfg["method"],
                                   max_iterations=est_cfg["max_iterations"],
                                   tolerance=est_cfg["tolerance"])
    estimates = [
        estimator.fit_si(I_obs, N, I0=I0),
        estimator.fit_sir(I_obs, R_obs, N, I0=I0, R0=R0),
        estimator.fit_seir(I_obs, R_obs, N, E0=E0, I0=I0, R0=R0),
    ]
    write_estimation_report(estimates, RESULT_DIR / "parameter_estimation.txt",
                            data_source=str(DATA_FILE), n_days=len(I_obs))

    si, sir, seir = estimates
    predictions = {
        "SI": predict_si(si.fitted_beta, N, N - I0, I0, days)["I"],
        "SIR": predict_sir(sir.fitted_beta, sir.fitted_gamma, N, N - I0 - R0, I0, R0,
                           days)["I"],
        "SEIR": predict_seir(seir.fitted_beta, seir.fitted_sigma, seir.fitted_gamma, N,
                             N - E0 - I0 - R0, E0, I0, R0, days)["I"],
    }
    comparison = compare_prediction_errors(I_obs, predictions)
    write_model_comparison(comparison, RESULT_DIR / "model_comparison.txt",
                           data_note=f"{len(I_obs)} days from {DATA_FILE.name}")
    context["estimates"] = estimates
    context["comparison"] = comparison
    context["data_note"] = f"{len(I_obs)} days of Hubei COVID-19 data used"


def stage_sensitivity(configs, context):
    sens_cfg = configs["sensitivity"]
    df = run_sensitivity_analysis(configs["seir"], tuple(sens_cfg["parameters"]),
                                  tuple(sens_cfg["perturbations"]))
    elasticities = compute_elasticities(df)
    write_sensitivity_outputs(df, elasticities, RESULT_DIR / "sensitivity_analysis.csv",
                              RESULT_DIR / "sensitivity_analysis_summary.txt")
    context["elasticities"] = elasticities


def stage_latent(configs, context):
    metrics = compare_latent_infectiousness(configs["seir"])
    write_latent_comparison(metrics, RESULT_DIR / "latent_period_comparison.txt")
    context["latent"] = metrics


def stage_spatial(configs, context):
    cfg = dict(configs["spatial"])
    cfg["strategy"] = "standard"
    model = SpatialBrownianModel(cfg)
    result = model.run_simulation(frame_interval=5)
    plot_spatial_timeseries(result, IMAGE_DIR / "spatial_brownian_timeseries.png")
    save_spatial_frames(model.snapshots, FRAME_DIR, model.grid_size)

    rows = compare_isolation_strategies(configs["spatial"], list(ISOLATION_STRATEGIES))
    write_rows_as_text(rows, RESULT_DIR / "spatial_isolation_comparison.txt",
                       "SPATIAL ISOLATION STRATEGY COMPARISON")
    context["spatial"] = rows


def stage_report(context):
    write_analysis_summary(context, REPORT_DIR / "analysis_summary.txt")


def main(argv=None):
    global DATA_FILE
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic study")
    parser.add_argument("--data", default=str(DATA_FILE), help="path to epidemic data (xlsx/csv)")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulation")
    args = parser.parse_args(argv)
    DATA_FILE = Path(args.data)

    setup_logging()
    ensure_directories()
    configs = default_configs()
    save_configs(CONFIG_DIR / "model_config.json", configs)

    context = {}
    run_stage("SI model", stage_si, configs, context)
    run_stage("SIR model", stage_sir, configs, context)
    run_stage("SEIR model", stage_seir, configs, context)
    run_stage("Isolation SEIR model", stage_isolation, configs, context)
    run_stage("Data modelling and estimation", stage_data, configs, context)
    run_stage("Sensitivity analysis", stage_sensitivity, configs, context)
    run_stage("Latent period comparison", stage_latent, configs, context)
    if not args.skip_spatial:
        run_stage("Spatial Brownian model", stage_spatial, configs, context)
    run_stage("Analysis summary", stage_report, context)
    logger.info("All stages finished. Outputs are in %s", os.fspath(OUTPUT_DIR))
    return 0


if __name__ == "__main__":
    sys.exit(main())
