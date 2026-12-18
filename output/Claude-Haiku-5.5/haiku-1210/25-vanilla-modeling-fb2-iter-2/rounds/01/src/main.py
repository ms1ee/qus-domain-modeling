"""Main entry point: runs all models, the data pipeline, evaluations and writes outputs.

Usage:  python src/main.py
"""

import logging
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config_manager import (  # noqa: E402
    CONFIG_FILE, FRAME_DIR, IMAGE_DIR, DATA_OUT_DIR, RAW_DATA_FILE, RESULT_DIR,
    REPORT_DIR, backup_raw_data, ensure_directories, load_config, save_config,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models, latent_period_comparison, predict_with_estimates,
    run_sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from reporting import write_analysis_summary  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison, plot_seir_result, plot_si_result, plot_sir_result,
    plot_spatial_timeseries, save_spatial_frames,
)

logger = logging.getLogger("main")

SPATIAL_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "combined_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def _run_step(name, func, *args):
    """Run one pipeline stage; log and swallow failures so other stages continue."""
    try:
        result = func(*args)
        logger.info("[done] %s", name)
        return result
    except Exception as exc:  # keep the pipeline alive, report the cause
        logger.error("[failed] %s: %s", name, exc)
        return None


def demonstrate_sir_validation(sir_config):
    """Show that invalid SIR parameters are detected with clear messages."""
    invalid_cases = [
        {"gamma": 0.0},      # division by zero in R0 = beta/gamma
        {"beta": -0.05},     # negative transmission rate
        {"N": -5},           # abnormal population
        {"days": 0},         # incorrect time parameter
        {"dt": 2.0},         # time step out of range
        {"I0": 20000},       # abnormal initial condition
    ]
    for case in invalid_cases:
        try:
            SIRModel({**sir_config, **case})
        except ValueError as exc:
            logger.warning("validation caught for %s: %s", case, exc)
        else:
            logger.warning("expected validation error for %s but none was raised", case)


def run_si(config):
    result = SIModel(config["si"]).run_simulation()
    plot_si_result(result, os.path.join(IMAGE_DIR, "SI_model_result.png"))
    return result


def run_sir(config):
    demonstrate_sir_validation(config["sir"])
    model = SIRModel(config["sir"])
    logger.info("SIR basic reproduction number R0 = beta/gamma = %.3f",
                model.basic_reproduction_number)
    result = model.run_simulation()
    plot_sir_result(result, os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    return result


def run_seir(config):
    model = SEIRModel(config["seir"])
    result = model.run_simulation()
    plot_seir_result(result, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    os.makedirs(DATA_OUT_DIR, exist_ok=True)
    summary_path = os.path.join(DATA_OUT_DIR, "seir_summary.txt")
    peak = int(result["I"].argmax())
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("SEIR model summary\n")
        handle.write(f"N = {model.N}, days = {model.days}\n")
        handle.write(f"R0 (beta*r/gamma) = {result['R0_basic']:.4f}\n")
        handle.write(f"peak infectious = {result['I'][peak]:.2f} on day {peak}\n")
        handle.write(f"final susceptible = {result['S'][-1]:.2f}\n")
        handle.write(f"final recovered = {result['R'][-1]:.2f}\n")
    return {"R0": result["R0_basic"], "peak": float(result["I"][peak]), "peak_day": peak,
            "final_R": float(result["R"][-1])}


def run_data_pipeline(config):
    """Load Hubei data, derive S, E, I, R and write standardized files."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.warning("data pipeline skipped: %s could not be loaded", RAW_DATA_FILE)
        return None
    processor.write_mapping_log(os.path.join(DATA_OUT_DIR, "field_mapping_log.txt"))
    data_cfg = config["data"]
    compartments = processor.compute_compartments(
        population=data_cfg["population"],
        latent_period_days=data_cfg["latent_period_days"])
    processor.write_compartment_files(DATA_OUT_DIR)
    logger.info("standardized compartment files written to %s", DATA_OUT_DIR)
    return {"processor": processor, "compartments": compartments}


def run_estimation(config, data_info):
    if data_info is None:
        logger.warning("parameter estimation skipped: no data")
        return None
    data_cfg = config["data"]
    comp = data_info["compartments"]
    N = data_cfg["population"]
    observed = {key: comp[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
    estimator = ParameterEstimator(algorithm=data_cfg["algorithm"],
                                   maxIterations=data_cfg["max_iterations"],
                                   tolerance=data_cfg["tolerance"])
    sir_est = estimator.fit_sir(observed["I"], observed["R"], N)
    seir_est = estimator.fit_seir(observed["E"], observed["I"], observed["R"], N)
    write_estimation_report(
        [sir_est, seir_est], os.path.join(RESULT_DIR, "parameter_estimation.txt"),
        description=f"Hubei Province COVID-19 data, {len(observed['I'])} days, N={N}")
    return {"SIR": sir_est, "SEIR": seir_est, "observed": observed, "N": N}


def run_model_comparison(config, estimates):
    if estimates is None:
        logger.warning("model comparison skipped: no estimates")
        return None
    predictions = predict_with_estimates(estimates["observed"], estimates["SIR"],
                                         estimates["SEIR"], estimates["N"])
    return compare_models(estimates["observed"], predictions,
                          os.path.join(RESULT_DIR, "model_comparison.txt"))


def run_isolation(config):
    iso_cfg = config["isolation"]
    no_iso_cfg = dict(iso_cfg, q=0.0, alpha=0.0, deltaH=0.0)
    with_model = IsolationSEIRModel(iso_cfg)
    with_model.solve_ode()
    without_model = IsolationSEIRModel(no_iso_cfg)
    without_model.solve_ode()
    with_arrays = {k: getattr(with_model, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    without_arrays = {k: getattr(without_model, k)
                      for k in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    plot_isolation_comparison(with_model.time, with_arrays, without_arrays,
                              os.path.join(IMAGE_DIR, "isolation_comparison.png"))
    peak_with = float(np.max(with_arrays["I"] + with_arrays["H"]))
    peak_without = float(np.max(without_arrays["I"] + without_arrays["H"]))
    return {
        "peak_with": peak_with,
        "peak_without": peak_without,
        "final_R_with": float(with_arrays["R"][-1]),
        "final_R_without": float(without_arrays["R"][-1]),
        "reduction_pct": (peak_without - peak_with) / peak_without * 100.0
        if peak_without > 0 else 0.0,
    }


def run_spatial(config):
    """Run the spatial model for each isolation strategy; save the combined-strategy
    time series and animation frames."""
    base = config["spatial"]
    summaries = {}
    for name, strategy in SPATIAL_STRATEGIES.items():
        model = SpatialBrownianModel(dict(base, **strategy))
        history = model.run_simulation()
        peak_index = int(history["I"].argmax())
        summaries[name] = {
            "peak_infectious": float(history["I"][peak_index]),
            "peak_day": peak_index,
            "final_recovered": float(history["R"][-1]),
            "final_susceptible": float(history["S"][-1]),
            "attack_rate_pct": (model.num_individuals - history["S"][-1])
            / model.num_individuals * 100.0,
        }
        if name == "combined_isolation":
            plot_spatial_timeseries(history,
                                    os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"))
            frames = save_spatial_frames(model.snapshots, model.grid_size, FRAME_DIR)
            logger.info("wrote %d spatial animation frames to %s", len(frames), FRAME_DIR)
        logger.info("spatial strategy %s: peak I=%.0f", name,
                    summaries[name]["peak_infectious"])
    return summaries


def run_sensitivity(config):
    seir_cfg = config["seir"]
    return run_sensitivity_analysis(
        seir_cfg,
        csv_path=os.path.join(RESULT_DIR, "sensitivity_analysis.csv"),
        summary_path=os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"),
        perturbation=config["data"]["perturbation"])


def run_latent(config):
    return latent_period_comparison(config["seir"],
                                    os.path.join(RESULT_DIR, "latent_period_comparison.txt"))


def build_report_sections(config, seir_summary, estimates, comparison, isolation,
                          spatial, sensitivity, latent):
    """Assemble the analysis report sections from the stage results."""
    sections = []

    fit_lines = []
    if seir_summary:
        fit_lines.append(f"SEIR R0 = {seir_summary['R0']:.3f}; peak infectious "
                         f"{seir_summary['peak']:.1f} on day {seir_summary['peak_day']}")
    sections.append(("Model fit assessment", fit_lines))

    est_lines = []
    if estimates:
        for key in ("SIR", "SEIR"):
            est = estimates[key]
            text = (f"{key}: beta={est.estimatedBeta:.5f}, gamma={est.estimatedGamma:.5f}, "
                    f"RMSE={est.fitError:.2f}, converged={est.converged}")
            if est.estimatedSigma is not None:
                text = text.replace("RMSE", f"sigma={est.estimatedSigma:.5f}, RMSE")
            est_lines.append(text)
    sections.append(("Parameter estimation results", est_lines))

    pred_lines = []
    if comparison:
        for name, values in comparison["metrics"].items():
            pred_lines.append(f"{name}: I MSE={values['I'].mse:.4e} MAE={values['I'].mae:.2f}; "
                              f"R MSE={values['R'].mse:.4e} MAE={values['R'].mae:.2f}")
    sections.append(("Prediction accuracy analysis", pred_lines))

    sens_lines = []
    if sensitivity is not None and len(sensitivity):
        for name, group in sensitivity.groupby("parameter", sort=False):
            spread = group["rel_change_final_recovered_pct"].abs().mean()
            sens_lines.append(f"{name}: mean |change in final recovered| = {spread:.2f}%")
    sections.append(("Sensitivity analysis results", sens_lines))

    comp_lines = []
    if comparison:
        comp_lines.append(f"Best model by mean MSE: {comparison['best']}")
    if latent:
        for item in latent:
            comp_lines.append(
                f"latent infectiousness {item.latent_infectiousness}: peak I="
                f"{item.peak_infectious:.1f}, final R={item.final_recovered:.1f}")
    if isolation:
        comp_lines.append(
            f"Isolation: peak infectious+hospitalised {isolation['peak_without']:.2f} -> "
            f"{isolation['peak_with']:.2f} ({isolation['reduction_pct']:.2f}% reduction)")
    if spatial:
        for name, values in spatial.items():
            comp_lines.append(f"Spatial {name}: peak I={values['peak_infectious']:.0f}, "
                              f"attack rate={values['attack_rate_pct']:.1f}%")
    sections.append(("Model comparison conclusions", comp_lines))
    return sections


def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    start = time.time()
    ensure_directories()
    config = load_config(CONFIG_FILE)
    save_config(config, CONFIG_FILE)
    backup_raw_data()

    _run_step("SI model", run_si, config)
    _run_step("SIR model", run_sir, config)
    seir_summary = _run_step("SEIR model", run_seir, config)
    data_info = _run_step("data pipeline", run_data_pipeline, config)
    estimates = _run_step("parameter estimation", run_estimation, config, data_info)
    comparison = _run_step("model comparison", run_model_comparison, config, estimates)
    isolation = _run_step("isolation SEIR", run_isolation, config)
    spatial = _run_step("spatial Brownian model", run_spatial, config)
    sensitivity = _run_step("sensitivity analysis", run_sensitivity, config)
    latent = _run_step("latent period comparison", run_latent, config)

    sections = build_report_sections(config, seir_summary, estimates, comparison,
                                     isolation, spatial, sensitivity, latent)
    _run_step("analysis report", write_analysis_summary,
              os.path.join(REPORT_DIR, "analysis_summary.txt"), sections)
    logger.info("pipeline finished in %.1f seconds", time.time() - start)


if __name__ == "__main__":
    import numpy as np  # used by run_isolation
    main()
