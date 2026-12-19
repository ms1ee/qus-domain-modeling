"""Main entry point: runs every model, the real-data pipeline and the evaluation studies."""

import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import (IMAGES_DIR, ISOLATION_STRATEGIES, PARAMETER_FILE,  # noqa: E402
                    PROCESSED_DIR, RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR,
                    SPATIAL_FRAMES_DIR, ensure_directories, get_default_parameters,
                    load_parameters, save_parameters)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_latent_infectiousness,  # noqa: E402
                              evaluate_predictive_accuracy,
                              run_sensitivity_analysis, write_analysis_summary)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import fit_seir, fit_sir, write_estimation_report  # noqa: E402
from validation import check_parameters, check_result_consistency  # noqa: E402
from visualization import (plot_isolation_comparison, plot_seir_result,  # noqa: E402
                           plot_si_result, plot_sir_result,
                           plot_spatial_timeseries, save_spatial_frames)

LOGGER = logging.getLogger("main")


def _write_seir_summary(result, path):
    """Write key SEIR outputs to output/data/seir_summary.txt."""
    peak = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        f"Basic reproduction number R0 = beta/gamma = {result['R0_basic']:.4f}",
        f"Peak infectious = {result['I'][peak]:.2f} on day {peak}",
        f"Final susceptible = {result['S'][-1]:.2f}",
        f"Final recovered = {result['R'][-1]:.2f}",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_stage(name, func, status):
    """Run one pipeline stage, recording success or failure without aborting the program."""
    try:
        output = func()
        status[name] = "ok"
        return output
    except Exception as exc:  # keep the pipeline going on partial failure
        LOGGER.exception("Stage '%s' failed", name)
        status[name] = f"failed: {exc}"
        return None


def run_classic_models(params):
    """SI, SIR and SEIR simulations with their figures."""
    si_model = SIModel(params["si"])
    si_result = si_model.run_simulation()
    for issue in check_result_consistency(si_result, si_model.N, ("S", "I")):
        LOGGER.warning("SI consistency: %s", issue)
    plot_si_result(si_result, IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    for issue in check_result_consistency(sir_result, sir_model.N, ("S", "I", "R")):
        LOGGER.warning("SIR consistency: %s", issue)
    plot_sir_result(sir_result, IMAGES_DIR / "SIR_model_result.png")
    LOGGER.info("SIR basic reproduction number R0 = %.4f", sir_model.basic_reproduction_number)

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    for issue in check_result_consistency(seir_result, seir_model.N, ("S", "E", "I", "R")):
        LOGGER.warning("SEIR consistency: %s", issue)
    plot_seir_result(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    _write_seir_summary(seir_result, PROCESSED_DIR / "seir_summary.txt")
    return {"SI_final_I": float(si_result["I"][-1]),
            "SIR_R0": sir_model.basic_reproduction_number,
            "SEIR_R0": seir_result["R0_basic"]}


def run_real_data_pipeline(params):
    """Load the Hubei data, derive S/E/I/R, estimate parameters and compare models."""
    data_cfg = params["data"]
    population = float(data_cfg["population"])
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        raise RuntimeError(f"cannot load raw data from {RAW_DATA_FILE}")

    series = processor.compute_seir_series(population, int(data_cfg["incubation_days"]))
    processor.save_series(series, PROCESSED_DIR)
    for issue in check_result_consistency(series, population, ("S", "E", "I", "R")):
        LOGGER.warning("Processed data consistency: %s", issue)

    I_obs = series["I"]
    R_obs = series["R"]
    E0 = float(series["E"][0])
    sir_fit = fit_sir(I_obs, R_obs, population)
    seir_fit = fit_seir(I_obs, R_obs, population, E0)
    write_estimation_report(RESULTS_DIR / "parameter_estimation.txt", sir_fit, seir_fit,
                            population, len(I_obs))

    accuracy = evaluate_predictive_accuracy(I_obs, R_obs, population, E0,
                                            int(data_cfg["holdout_days"]),
                                            RESULTS_DIR / "model_comparison.txt")
    latent_rows = compare_latent_infectiousness(seir_fit, I_obs, R_obs, population,
                                                RESULTS_DIR / "latent_period_comparison.txt")
    return {"sir_fit": sir_fit, "seir_fit": seir_fit, "accuracy": accuracy,
            "latent_rows": latent_rows, "n_points": len(I_obs),
            "population": population}


def run_isolation_study(params):
    """Compare transmission with and without the isolation mechanisms."""
    base = dict(params["isolation_seir"])
    scenarios = {
        "without_isolation": {**base, "q": 0.0, "lambda_val": 0.0,
                              "deltaH": 0.0, "alpha": 0.0},
        "with_isolation": dict(base),
        "strengthened_isolation": {**base, "q": 0.001},
    }
    curves = {}
    lines = []
    for name, cfg in scenarios.items():
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        curves[name] = {"time": model.time, "I": model.I, "H": model.H}
        peak = int(np.argmax(model.I))
        infected_total = model.N - model.S[-1]
        lines.append(f"Isolation scenario '{name}': peak infectious={model.I[peak]:.2f} "
                     f"on day {peak}, cumulative infected={infected_total:.2f}")
    plot_isolation_comparison(curves, IMAGES_DIR / "isolation_comparison.png")
    return lines


def run_spatial_study(params):
    """Spatial Brownian simulations for each isolation strategy and frame export."""
    base = dict(params["spatial"])
    histories = {}
    lines = []
    for name, strategy in ISOLATION_STRATEGIES.items():
        cfg = dict(base)
        cfg.update(strategy)
        model = SpatialBrownianModel(cfg)
        result = model.run_simulation()
        histories[name] = result
        peak = int(np.argmax(result["I"]))
        cumulative = cfg["num_individuals"] - result["S"][-1]
        lines.append(f"Spatial strategy '{name}' (v1={strategy['v1']:.3f}, "
                     f"v2={strategy['v2']:.3f}): peak infectious={result['I'][peak]:.0f} "
                     f"on day {peak}, cumulative infected={cumulative:.0f}, "
                     f"peak isolated={result['isolated'].max():.0f}")
    plot_spatial_timeseries(histories, IMAGES_DIR / "spatial_brownian_timeseries.png")
    save_spatial_frames(histories["combined_isolation"]["snapshots"],
                        base["grid_size"], SPATIAL_FRAMES_DIR, every=5)
    return lines


def run_sensitivity_study(params):
    """One-at-a-time sensitivity analysis of the SEIR model."""
    sens_cfg = params["sensitivity"]
    return run_sensitivity_analysis(params["seir"], sens_cfg["perturbations"],
                                    RESULTS_DIR / "sensitivity_analysis.csv",
                                    RESULTS_DIR / "sensitivity_analysis_summary.txt",
                                    float(sens_cfg["summary_perturbation"]))


def build_conclusions(accuracy, latent_rows):
    """Plain-language conclusions for the analysis report."""
    lines = []
    if accuracy:
        lines.append(f"Best forecasting model on holdout window: {accuracy['best_model']}.")
    if latent_rows:
        base_peak = latent_rows[0]["peak_I"]
        inf_peak = latent_rows[-1]["peak_I"]
        lines.append(f"Infectious latent period raises the peak from {base_peak:.1f} "
                     f"(non-infectious) to {inf_peak:.1f} (fully infectious).")
    lines.append("Isolation reduces transmission when its rates are non-negligible; "
                 "the PRD baseline isolation rate q=1e-6 has a very small effect.")
    return lines


def main(argv=None):
    """Run the full study; return 0 when every stage succeeded, 1 otherwise."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ensure_directories()
    status = {}

    if PARAMETER_FILE.exists():
        params = load_parameters(PARAMETER_FILE)
    else:
        params = get_default_parameters()
        save_parameters(params, PARAMETER_FILE)

    try:
        check_parameters(params["seir"], {"beta": (0, 10), "sigma": (0, 10), "gamma": (0, 10)})
        status["parameter_check"] = "ok"
    except ValueError as exc:
        LOGGER.error("Parameter check failed: %s", exc)
        status["parameter_check"] = f"failed: {exc}"

    run_stage("classic_models", lambda: run_classic_models(params), status)
    real = run_stage("real_data", lambda: run_real_data_pipeline(params), status)
    iso_lines = run_stage("isolation_study", lambda: run_isolation_study(params), status) or []
    spatial_lines = run_stage("spatial_study", lambda: run_spatial_study(params), status) or []
    sens = run_stage("sensitivity", lambda: run_sensitivity_study(params), status)

    context = {"status": status, "isolation_lines": iso_lines,
               "spatial_lines": spatial_lines}
    if real:
        context["estimation"] = {"SIR": real["sir_fit"], "SEIR": real["seir_fit"]}
        context["accuracy"] = real["accuracy"]
        context["fit_lines"] = [
            f"SIR RMSE(I)={real['sir_fit']['rmse_I']:.2f}, RMSE(R)={real['sir_fit']['rmse_R']:.2f}",
            f"SEIR RMSE(I)={real['seir_fit']['rmse_I']:.2f}, "
            f"RMSE(R)={real['seir_fit']['rmse_R']:.2f}",
        ]
        context["conclusions"] = build_conclusions(real["accuracy"], real["latent_rows"])
    if sens:
        context["sensitivity_lines"] = [
            f"{name}: " + ", ".join(f"{m}={v:.4f}" for m, v in metrics.items())
            for name, metrics in sens["indices"].items()
        ]
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", context)

    failed = [stage for stage, state in status.items() if state != "ok"]
    LOGGER.info("Pipeline finished. Stages with problems: %s", failed or "none")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
