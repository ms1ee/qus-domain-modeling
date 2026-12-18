"""Main program entry point.

Runs every module of the project in order:
    1. classic SI, SIR and SEIR models with figures
    2. real-data processing, compartments and parameter estimation
    3. model prediction comparison, sensitivity analysis and latent-period study
    4. improved isolation SEIR model
    5. spatial Brownian motion model with animation frames
    6. analysis summary report and JSON configuration export

Each step is isolated: an error in one step is logged and the remaining steps
still run.
"""

import logging
import sys
import traceback

import config
import io_utils
import visualization
from data_processing import DataProcessor
from data_validation import check_compartments  # noqa: F401  (used through DataProcessor)
from model_evaluation import (compare_models, latent_period_comparison,
                              sensitivity_analysis)
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.si_model import SIModel
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.sir_model import SIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from report import write_summary
from visualization import (plot_isolation_comparison, plot_seir,
                           plot_sir, plot_si, plot_spatial_timeseries,
                           save_spatial_frames)

logger = logging.getLogger("main")


def run_classic_models(results):
    """Step 1: SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel().run_simulation()
    visualization.plot_si(si_result, config.IMAGE_DIR / "SI_model_result.png")

    sir_model = SIRModel()
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, config.IMAGE_DIR / "SIR_model_result.png")
    results["R0_SIR"] = sir_model.basic_reproduction_number

    seir_model = SEIRModel()
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, config.IMAGE_DIR / "SEIR_model_result.png")
    results["R0_SEIR"] = seir_result["R0_basic"]
    summary_lines = [
        "SEIR model summary (PRD parameters)",
        f"N = {seir_model.N}",
        f"R0 (beta/gamma) = {seir_result['R0_basic']:.6g}",
        f"Final S = {seir_result['S'][-1]:.6g}",
        f"Final E = {seir_result['E'][-1]:.6g}",
        f"Final I = {seir_result['I'][-1]:.6g}",
        f"Final R = {seir_result['R'][-1]:.6g}",
        f"Peak I = {seir_result['I'].max():.6g} on day {int(seir_result['I'].argmax())}",
    ]
    io_utils.write_text(config.PROCESSED_DIR / "seir_summary.txt",
                        "\n".join(summary_lines) + "\n")


def run_real_data(results):
    """Step 2 and 3: real-data compartments, fitting, comparison and analysis."""
    io_utils.backup_file(config.RAW_DATA_PATH, config.BACKUP_DIR)
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_PATH):
        logger.warning("real data could not be loaded; data-based steps are skipped")
        results["data_loaded"] = False
        return

    population = config.HUBEI_POPULATION
    comp = processor.compute_compartments(population, config.INCUBATION_DAYS)
    processor.save_compartments(config.PROCESSED_DIR)

    estimator = ParameterEstimator(population, dt=config.FIT_DT)
    sir_fit = estimator.fit_sir(comp["I"], comp["R"])
    seir_fit = estimator.fit_seir(comp["E"], comp["I"], comp["R"])
    write_estimation_report([sir_fit, seir_fit],
                            config.RESULT_DIR / "parameter_estimation.txt")

    observed = {"I": comp["I"], "R": comp["R"]}
    predictions = {
        "SIR": {"I": sir_fit["predicted"]["I"], "R": sir_fit["predicted"]["R"]},
        "SEIR": {"I": seir_fit["predicted"]["I"], "R": seir_fit["predicted"]["R"]},
    }
    table = compare_models(observed, predictions,
                           config.RESULT_DIR / "model_comparison.txt")
    results.update(data_loaded=True, sir_fit=sir_fit, seir_fit=seir_fit,
                   comparison=table)


def run_analysis(results):
    """Step 3 (continued): sensitivity analysis and latent-period comparison."""
    if results.get("data_loaded"):
        base_sir = dict(results["sir_fit"]["config"])
        base_seir = dict(results["seir_fit"]["config"])
    else:
        base_sir = SIRModel().config
        base_seir = SEIRModel().config

    sens_table, sens_lines = sensitivity_analysis(base_sir, base_seir)
    io_utils.save_csv(sens_table, config.RESULT_DIR / "sensitivity_analysis.csv")
    io_utils.write_text(config.RESULT_DIR / "sensitivity_analysis_summary.txt",
                        "\n".join(sens_lines) + "\n")
    results["sensitivity_summary"] = sens_lines

    latent = latent_period_comparison(base_seir,
                                      path=config.RESULT_DIR / "latent_period_comparison.txt")
    no_latent = float(latent.loc[latent["latent_infectivity"] == 0.0, "total_infected"].iloc[0])
    with_latent = float(latent.loc[latent["latent_infectivity"] == 1.0, "total_infected"].iloc[0])
    results["latent_summary"] = (
        f"Total infected: {no_latent:.6g} without latent infectiousness, "
        f"{with_latent:.6g} with fully infectious exposed individuals.")


def run_isolation(results):
    """Step 4: improved seven-state isolation SEIR model and its comparison figure."""
    with_iso = IsolationSEIRModel(dict(ISOLATION_DEFAULTS))
    with_iso.solve_ode()
    no_cfg = dict(ISOLATION_DEFAULTS)
    no_cfg.update(q=0.0, alpha=0.0)
    without_iso = IsolationSEIRModel(no_cfg)
    without_iso.solve_ode()

    plot_isolation_comparison(without_iso, with_iso, with_iso.N,
                              config.IMAGE_DIR / "isolation_comparison.png")
    peak_without = float(without_iso.I.max())
    peak_with = float(with_iso.I.max())
    cum_without = float(without_iso.N - without_iso.S[-1] - without_iso.Sq[-1])
    cum_with = float(with_iso.N - with_iso.S[-1] - with_iso.Sq[-1])
    reduction = 100.0 * (peak_without - peak_with) / peak_without if peak_without > 0 else 0.0
    results["isolation"] = {
        "peak_without": peak_without,
        "peak_with": peak_with,
        "reduction_percent": reduction,
        "cumulative_without": cum_without,
        "cumulative_with": cum_with,
    }


def run_spatial(results):
    """Step 5: spatial Brownian motion model, frames and time series figure."""
    model = SpatialBrownianModel()
    with_iso = model.run_simulation()
    frame_count = save_spatial_frames(model.snapshots, model.grid_size,
                                      config.FRAME_DIR)
    no_model = SpatialBrownianModel({"v1": 0.0, "v2": 0.0})
    without_iso = no_model.run_simulation()
    plot_spatial_timeseries(with_iso, without_iso,
                            config.IMAGE_DIR / "spatial_brownian_timeseries.png")
    results["spatial"] = {
        "peak_without": float(without_iso["I"].max()),
        "peak_with": float(with_iso["I"].max()),
        "final_recovered_without": float(without_iso["R"][-1]),
        "final_recovered_with": float(with_iso["R"][-1]),
        "frames": frame_count,
    }


def collect_default_parameters():
    """Default parameter sets of all models, used for the JSON configuration file."""
    return {
        "N_Hubei": config.HUBEI_POPULATION,
        "incubation_days": config.INCUBATION_DAYS,
        "fit_dt": config.FIT_DT,
        "SI": dict(SI_DEFAULTS),
        "SIR": dict(SIR_DEFAULTS),
        "SEIR": dict(SEIR_DEFAULTS),
        "isolation_SEIR": dict(ISOLATION_DEFAULTS),
        "spatial_brownian": dict(SPATIAL_DEFAULTS),
    }


def _run_step(name, func, results):
    """Run one pipeline step; log and record failures without stopping."""
    try:
        func(results)
        logger.info("step '%s' finished", name)
    except Exception as exc:  # keep the pipeline going on any step failure
        logger.error("step '%s' failed: %s", name, exc)
        logger.debug(traceback.format_exc())
        results.setdefault("errors", []).append(name)


def main(argv=None):
    """Run the full project pipeline. Returns the process exit code."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config.ensure_output_dirs()
    results = {}
    try:
        io_utils.save_json(collect_default_parameters(),
                           config.CONFIG_DIR / "model_parameters.json")
    except Exception as exc:
        logger.error("could not write configuration file: %s", exc)

    _run_step("classic models", run_classic_models, results)
    _run_step("real data and estimation", run_real_data, results)
    _run_step("analysis", run_analysis, results)
    _run_step("isolation model", run_isolation, results)
    _run_step("spatial model", run_spatial, results)
    _run_step("report", lambda res: write_summary(res, config.REPORT_DIR / "analysis_summary.txt"),
              results)
    if results.get("errors"):
        logger.warning("completed with errors in: %s", ", ".join(results["errors"]))
        return 1
    logger.info("all outputs written to %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
