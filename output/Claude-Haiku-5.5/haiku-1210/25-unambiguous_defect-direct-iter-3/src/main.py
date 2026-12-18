"""Main entry point: runs every model, the real-data pipeline and all analyses.

Usage:
    python src/main.py [--config config/model_config.json] [--log-level INFO]
"""

import argparse
import logging
import os
import sys

import numpy as np

import app_config as cfg_mod
from data_processing import DataProcessor, save_processed_series
from model_evaluation import (
    build_analysis_summary,
    compare_model_predictions,
    compare_spatial_isolation,
    latent_period_comparison,
    run_sensitivity_analysis,
    summarize_epidemic,
    write_sensitivity_summary,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_si, fit_sir, write_estimation_report
from validation import check_result_consistency, check_series_integrity
from visualization import (
    plot_isolation_comparison,
    plot_model_fit,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_frame,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")


def setup_logging(level=logging.INFO):
    """Configure console and run-log logging."""
    os.makedirs(cfg_mod.REPORTS_DIR, exist_ok=True)
    log_file = os.path.join(cfg_mod.REPORTS_DIR, "run_log.txt")
    handlers = [logging.StreamHandler(sys.stdout), logging.FileHandler(log_file, mode="w", encoding="utf-8")]
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def write_seir_summary(model, output, path):
    """Write key SEIR results to a text file."""
    infected = np.asarray(output["I"])
    peak = int(np.argmax(infected))
    lines = [
        "SEIR model summary",
        f"N = {model.N}",
        f"beta = {model.beta}, r = {model.r}, sigma = {model.sigma}, gamma = {model.gamma}",
        f"basic reproduction number R0 = {output['R0_basic']:.4f}",
        f"peak infectious = {infected[peak]:.2f} on day {peak}",
        f"final recovered = {output['R'][-1]:.2f}",
        f"final susceptible = {output['S'][-1]:.2f}",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def run_classic_models(params):
    """Run SI, SIR and SEIR models and produce their figures."""
    results = {}
    try:
        si = SIModel(params["si"])
        si_out = si.run_simulation()
        plot_si_result(si_out, os.path.join(cfg_mod.IMAGES_DIR, "SI_model_result.png"))
        results["si"] = si_out
        logger.info("SI model finished; final infectious = %.2f", si_out["I"][-1])
    except ValueError as exc:
        logger.error("SI model parameter error: %s", exc)

    try:
        sir = SIRModel(params["sir"])
        sir_out = sir.run_simulation()
        plot_sir_result(sir_out, os.path.join(cfg_mod.IMAGES_DIR, "SIR_model_result.png"))
        results["sir"] = sir_out
        results["sir_R0"] = sir.basic_reproduction_number()
        check_result_consistency(sir_out, sir.N)
        logger.info("SIR model finished; R0 = %.4f", results["sir_R0"])
    except ValueError as exc:
        logger.error("SIR model parameter error: %s", exc)

    # Demonstrate graceful handling of unusual parameter values.
    for unusual in ({"beta": -0.05}, {"gamma": 0.0}):
        try:
            trial = SIRModel(dict(params["sir"], **unusual))
            trial.run_simulation()
            logger.info("SIR run with %s completed (R0 = %s)", unusual, trial.basic_reproduction_number())
        except ValueError as exc:
            logger.warning("invalid SIR configuration %s rejected: %s", unusual, exc)

    try:
        seir = SEIRModel(params["seir"])
        seir_out = seir.run_simulation()
        plot_seir_result(seir_out, os.path.join(cfg_mod.IMAGES_DIR, "SEIR_model_result.png"))
        write_seir_summary(seir, seir_out, os.path.join(cfg_mod.PROCESSED_DATA_DIR, "seir_summary.txt"))
        results["seir"] = seir_out
        logger.info("SEIR model finished; R0 = %.4f", seir_out["R0_basic"])
    except ValueError as exc:
        logger.error("SEIR model parameter error: %s", exc)
    return results


def run_real_data_pipeline(params):
    """Load Hubei data, derive S/E/I/R, fit models and compare predictions."""
    data_cfg = params["data"]
    processor = DataProcessor()
    if not processor.load_raw_data(cfg_mod.RAW_DATA_FILE):
        logger.error("real-data pipeline skipped: data could not be loaded")
        return None
    try:
        series = processor.compute_daily_series(data_cfg["population"], data_cfg["incubation_days"])
    except ValueError as exc:
        logger.error("cannot compute daily series: %s", exc)
        return None

    check_series_integrity({k: v for k, v in series.items() if k != "date"})
    save_processed_series(series, [cfg_mod.DATA_DIR, cfg_mod.PROCESSED_DATA_DIR])
    processor.export_clean_data(os.path.join(cfg_mod.DATA_DIR, "clean_epidemic_data.xlsx"))

    N = float(data_cfg["population"])
    I_obs = series["I"]
    R_obs = series["R"]
    E_obs = series["E"]
    fits = []
    for builder in (
        lambda: fit_si(N, I_obs),
        lambda: fit_sir(N, I_obs, R_obs),
        lambda: fit_seir(N, E_obs, I_obs, R_obs),
    ):
        try:
            fits.append(builder())
        except ValueError as exc:
            logger.error("parameter estimation failed: %s", exc)

    write_estimation_report(fits, os.path.join(cfg_mod.RESULTS_DIR, "parameter_estimation.txt"), N)
    predictions = {fit["model"]: fit["predictions"]["I"] for fit in fits}
    comparison = compare_model_predictions(
        I_obs, predictions, os.path.join(cfg_mod.RESULTS_DIR, "model_comparison.txt")
    )
    if predictions:
        plot_model_fit(I_obs, predictions, os.path.join(cfg_mod.IMAGES_DIR, "model_fit_hubei.png"))
    return {"series": series, "fits": fits, "comparison": comparison}


def run_isolation_study(params):
    """Run the isolation SEIR model with and without isolation measures."""
    try:
        iso_model = IsolationSEIRModel(params["isolation"])
        iso_out = iso_model.solve_ode()
        baseline_cfg = dict(params["isolation"], q=0.0, alpha=0.0)
        base_model = IsolationSEIRModel(baseline_cfg)
        base_out = base_model.solve_ode()
    except ValueError as exc:
        logger.error("isolation model parameter error: %s", exc)
        return None
    plot_isolation_comparison(base_out, iso_out, os.path.join(cfg_mod.IMAGES_DIR, "isolation_comparison.png"))
    result = {
        "peak_with": float(np.max(iso_out["I"])),
        "peak_without": float(np.max(base_out["I"])),
        "final_recovered_with": float(iso_out["R"][-1]),
        "final_recovered_without": float(base_out["R"][-1]),
    }
    logger.info("isolation study: peak I with=%.1f without=%.1f",
                result["peak_with"], result["peak_without"])
    return result


def run_spatial_study(params, seed):
    """Run the spatial Brownian model, writing frames and time series."""
    np.random.seed(seed)
    try:
        model = SpatialBrownianModel(params["spatial"])
    except ValueError as exc:
        logger.error("spatial model parameter error: %s", exc)
        return None

    def frame_callback(day, individuals):
        path = os.path.join(cfg_mod.SPATIAL_FRAMES_DIR, f"frame_{day}.png")
        plot_spatial_frame(individuals, day, model.grid_size, path)

    records = model.run_simulation(frame_callback=frame_callback)
    plot_spatial_timeseries(records, os.path.join(cfg_mod.IMAGES_DIR, "spatial_brownian_timeseries.png"))
    comparison = compare_spatial_isolation(
        params["spatial"], seed, os.path.join(cfg_mod.RESULTS_DIR, "spatial_isolation_comparison.txt")
    )
    return {"records": records, "comparison": comparison}


def run_evaluation(params):
    """Run sensitivity analysis and the latent-period comparison."""
    sens_df = run_sensitivity_analysis(
        params["seir"],
        params["sensitivity"]["factors"],
        os.path.join(cfg_mod.RESULTS_DIR, "sensitivity_analysis.csv"),
    )
    write_sensitivity_summary(sens_df, os.path.join(cfg_mod.RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    latent_df = latent_period_comparison(
        params["seir"],
        params["latent"]["infectivity_values"],
        os.path.join(cfg_mod.RESULTS_DIR, "latent_period_comparison.txt"),
    )
    return {"sensitivity": sens_df, "latent": latent_df}


def main(argv=None):
    """Run the complete project pipeline. Returns a process exit code."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic study")
    parser.add_argument("--config", default=cfg_mod.CONFIG_FILE, help="JSON configuration file")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    args = parser.parse_args(argv)

    cfg_mod.ensure_directories()
    setup_logging(getattr(logging, str(args.log_level).upper(), logging.INFO))
    params = cfg_mod.load_config(args.config)
    if not os.path.isfile(args.config):
        cfg_mod.save_config(params, args.config)
    seed = int(params.get("random_seed", 42))
    np.random.seed(seed)

    ctx = {}
    try:
        ctx["classic"] = run_classic_models(params)
        ctx["real"] = run_real_data_pipeline(params)
        ctx["isolation"] = run_isolation_study(params)
        ctx["spatial"] = run_spatial_study(params, seed)
        if ctx["spatial"]:
            ctx["spatial_comparison"] = ctx["spatial"]["comparison"]
        evaluation = run_evaluation(params)
        ctx["sensitivity"] = evaluation["sensitivity"]
        ctx["latent"] = evaluation["latent"]
    except Exception:  # noqa: BLE001 - log unexpected failures and still write the report
        logger.exception("unexpected error in pipeline")
        ctx.setdefault("sensitivity", None)

    report_text = build_analysis_summary(ctx)
    report_path = os.path.join(cfg_mod.REPORTS_DIR, "analysis_summary.txt")
    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write(report_text)
    logger.info("analysis summary written to %s", report_path)
    logger.info("all outputs are under %s", cfg_mod.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
