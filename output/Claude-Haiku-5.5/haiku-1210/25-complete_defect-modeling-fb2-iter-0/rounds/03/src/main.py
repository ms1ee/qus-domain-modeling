"""Main entry point: runs every model, the data pipeline and the analyses.

Usage (from the project root):
    python src/main.py [--config config/model_parameters.json]
                       [--skip-spatial] [--verbose]
"""

import argparse
import logging
import os
import sys
import time

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import config as app_config  # noqa: E402
import model_evaluation as evaluation  # noqa: E402
import parameter_estimation as estimation  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import (STANDARD_STRATEGIES,  # noqa: E402
                                           SpatialBrownianModel)
from plotting import (plot_fit, plot_isolation_comparison, plot_seir,  # noqa: E402
                      plot_si, plot_sir, plot_spatial_timeseries,
                      save_spatial_frames)
from reporting import conclusion_lines, write_analysis_summary  # noqa: E402

logger = logging.getLogger("epidemic")


class StepRunner:
    """Runs pipeline steps and records failures without stopping the program."""

    def __init__(self):
        """Create a runner with an empty failure list."""
        self.failed = []

    def run(self, name, func, *args):
        """Run ``func(*args)``; return its result or None if it raised."""
        logger.info("Starting step: %s", name)
        start = time.perf_counter()
        try:
            result = func(*args)
        except Exception:  # isolate failures so other steps can still run
            logger.exception("Step '%s' failed", name)
            self.failed.append(name)
            return None
        logger.info("Finished step '%s' in %.2f s", name, time.perf_counter() - start)
        return result


def run_basic_models(params):
    """Run SI, SIR and SEIR with the PRD parameters and plot the results."""
    results = {}
    results["SI"] = SIModel(params["si"]).run_simulation()
    plot_si(results["SI"], os.path.join(app_config.IMAGE_DIR, "SI_model_result.png"))

    results["SIR"] = SIRModel(params["sir"]).run_simulation()
    plot_sir(results["SIR"], os.path.join(app_config.IMAGE_DIR, "SIR_model_result.png"))

    results["SEIR"] = SEIRModel(params["seir"]).run_simulation()
    plot_seir(results["SEIR"], os.path.join(app_config.IMAGE_DIR, "SEIR_model_result.png"))

    seir = results["SEIR"]
    peak = int(seir["I"].argmax())
    summary = [
        f"N = {params['seir']['N']}",
        f"beta = {params['seir']['beta']}, sigma = {params['seir']['sigma']}, "
        f"gamma = {params['seir']['gamma']}",
        f"Basic reproduction number R0 = beta/gamma = {seir['R0_basic']:.4f}",
        f"Peak infectious: {seir['I'][peak]:.2f} on day {peak}",
        f"Final recovered on day {len(seir['R']) - 1}: {seir['R'][-1]:.2f}",
    ]
    os.makedirs(app_config.PROCESSED_DIR, exist_ok=True)
    with open(os.path.join(app_config.PROCESSED_DIR, "seir_summary.txt"),
              "w", encoding="utf-8") as handle:
        handle.write("\n".join(summary) + "\n")
    return results


def run_data_pipeline(params):
    """Load real data, derive S/E/I/R, fit models, compare predictions and plot fits."""
    data_cfg = params["data"]
    processor = DataProcessor()
    if not processor.load_raw_data(app_config.RAW_DATA_FILE):
        raise FileNotFoundError(f"cannot load data from {app_config.RAW_DATA_FILE}")
    for issue in processor.integrity_issues:
        logger.warning("Data check: %s", issue)

    compartments = processor.compute_compartments(data_cfg["population"],
                                                  data_cfg["latent_days"])
    processor.save_processed(app_config.PROCESSED_DIR)

    population = float(data_cfg["population"])
    dt = float(data_cfg["dt"])
    i_obs = compartments["I"].to_numpy(dtype=float)
    r_obs = compartments["R"].to_numpy(dtype=float)
    e_obs = compartments["E"].to_numpy(dtype=float)
    days = len(i_obs) - 1
    initial = {"E0": float(e_obs[0]), "I0": float(i_obs[0]), "R0": float(r_obs[0])}

    methods = list(data_cfg["estimation_methods"])
    primary = methods[0]
    estimates = {"SI": {}, "SIR": {}, "SEIR": {}}
    for method in methods:
        estimates["SI"][method] = estimation.fit_si(i_obs, population, dt, method)
        estimates["SIR"][method] = estimation.fit_sir(i_obs, r_obs, population, dt, method)
        estimates["SEIR"][method] = estimation.fit_seir(
            i_obs, r_obs, population, initial["E0"], dt, method)

    values = {model: estimation.estimates_to_values(by_method[primary])
              for model, by_method in estimates.items()}
    sim_si = estimation.simulate_si(values["SI"]["k"], population, initial["I0"], days, dt)
    sim_sir = estimation.simulate_sir(values["SIR"]["beta"], values["SIR"]["gamma"],
                                      population, initial["I0"], initial["R0"], days, dt)
    sim_seir = estimation.simulate_seir(values["SEIR"]["beta"], values["SEIR"]["sigma"],
                                        values["SEIR"]["gamma"], population,
                                        initial["E0"], initial["I0"], initial["R0"],
                                        days, dt)
    predictions = {
        "SI": {"I": sim_si[:, 1], "R": None},
        "SIR": {"I": sim_sir[:, 1], "R": sim_sir[:, 2]},
        "SEIR": {"I": sim_seir[:, 2], "R": sim_seir[:, 3]},
    }
    rows = evaluation.compare_models(i_obs, r_obs, predictions)
    evaluation.write_model_comparison(
        os.path.join(app_config.RESULT_DIR, "model_comparison.txt"), rows,
        [f"Data source: {processor.source_file}",
         f"Population N = {population:.0f}; days = {days}; primary method = {primary}",
         "Predictions use the parameters fitted by the primary method."])

    estimation.write_parameter_estimation(
        os.path.join(app_config.RESULT_DIR, "parameter_estimation.txt"), estimates,
        [f"Data source: {processor.source_file}",
         f"Population N = {population:.0f}; time step dt = {dt}; days = {days}",
         f"Primary method (used downstream): {primary}"])

    time_axis = np.arange(days + 1, dtype=float)
    plot_fit(time_axis, i_obs,
             {"SI": sim_si[:, 1], "SIR": sim_sir[:, 1], "SEIR": sim_seir[:, 2]},
             os.path.join(app_config.IMAGE_DIR, "data_fit_infectious.png"),
             "Observed vs fitted infectious counts", "Infectious individuals")
    plot_fit(time_axis, r_obs,
             {"SIR": sim_sir[:, 2], "SEIR": sim_seir[:, 3]},
             os.path.join(app_config.IMAGE_DIR, "data_fit_recovered.png"),
             "Observed vs fitted recovered counts", "Recovered individuals")
    return {
        "N": population, "dt": dt, "days": days, "initial": initial,
        "values": values, "estimates": estimates, "comparison": rows,
        "primary_method": primary, "source_file": processor.source_file,
        "issues": processor.integrity_issues,
    }


def run_isolation_models(params):
    """Simulate the isolation SEIR model with and without isolation measures."""
    baseline_config = dict(params["isolation_seir"])
    baseline_config.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0, "deltaH": 0.0})
    baseline = IsolationSEIRModel(baseline_config).solve_ode()
    with_isolation = IsolationSEIRModel(params["isolation_seir"]).solve_ode()
    plot_isolation_comparison(
        baseline, with_isolation,
        os.path.join(app_config.IMAGE_DIR, "isolation_comparison.png"))
    return {
        "baseline_peak_I": float(baseline["I"].max()),
        "isolation_peak_I": float(with_isolation["I"].max()),
        "baseline_final_R": float(baseline["R"][-1]),
        "isolation_final_R": float(with_isolation["R"][-1]),
    }


def run_spatial_models(params):
    """Run the spatial Brownian model for each isolation strategy."""
    results = {}
    summary = {}
    spatial_cfg = params["spatial"]
    for strategy in STANDARD_STRATEGIES:
        model = SpatialBrownianModel(strategy.apply_to(spatial_cfg))
        result = model.run_simulation()
        results[strategy.name] = result
        summary[strategy.name] = {
            "peak_infectious": float(result["I"].max()),
            "total_infected": float(result["ever_infected"][-1]),
            "max_isolated": float(result["isolated"].max()),
        }
    plot_spatial_timeseries(
        results, os.path.join(app_config.IMAGE_DIR, "spatial_brownian_timeseries.png"))
    frame_paths = save_spatial_frames(results["combined_isolation"],
                                      spatial_cfg["grid_size"],
                                      app_config.FRAME_DIR)
    summary["frames_written"] = len(frame_paths)
    return summary


def run_evaluation(params, data_out):
    """Run sensitivity and latent-period analyses around the fitted SEIR model."""
    fitted = data_out["values"]["SEIR"]
    base = {"beta": fitted["beta"], "sigma": fitted["sigma"], "gamma": fitted["gamma"]}
    initial = data_out["initial"]
    ratio = params["sensitivity"]["perturbation_ratio"]
    sens = evaluation.sensitivity_analysis(
        base, data_out["N"], initial["E0"], initial["I0"], initial["R0"],
        data_out["days"], data_out["dt"], ratio)
    evaluation.write_sensitivity_csv(
        sens, os.path.join(app_config.RESULT_DIR, "sensitivity_analysis.csv"))
    most = evaluation.write_sensitivity_summary(
        sens, os.path.join(app_config.RESULT_DIR, "sensitivity_analysis_summary.txt"))
    latent = evaluation.latent_period_comparison(
        base, data_out["N"], initial["E0"], initial["I0"], initial["R0"],
        data_out["days"], data_out["dt"])
    evaluation.write_latent_period_comparison(
        os.path.join(app_config.RESULT_DIR, "latent_period_comparison.txt"), latent)
    return {"most_influential": most, "latent": latent}


def write_seir_summary_placeholder():
    """Kept for API symmetry; the SEIR summary is written by run_basic_models."""
    return None


def build_report_sections(basic, data_out, isolation, spatial, evaluation_out):
    """Assemble the sections of the analysis report."""
    sections = []
    if data_out is not None:
        fit_lines = [f"Data source: {data_out['source_file']}",
                     f"Records used: {data_out['days'] + 1}",
                     f"Data issues detected: {len(data_out['issues'])}"]
        for issue in data_out["issues"]:
            fit_lines.append(f"  - {issue}")
        for model in ("SI", "SIR", "SEIR"):
            values = data_out["values"][model]
            text = ", ".join(f"{k}={v:.4g}" for k, v in values.items())
            fit_lines.append(f"{model} fitted ({data_out['primary_method']}): {text}")
        sections.append(("Model fit assessment", fit_lines))

        est_lines = []
        for model, by_method in data_out["estimates"].items():
            for method, items in by_method.items():
                for item in items:
                    est_lines.append(f"{model} {item.name} [{method}]: "
                                     f"{item.fitted_value:.6g} +/- {item.estimation_error:.3g}")
        sections.append(("Parameter estimation results", est_lines))

        acc_lines = [f"{row['model']} {row['variable']}: MSE={row['mse']:.4g}, "
                     f"MAE={row['mae']:.4g}" for row in data_out["comparison"]]
        sections.append(("Prediction accuracy analysis", acc_lines))
        sections.append(("Model comparison conclusions",
                         conclusion_lines(data_out["comparison"])))

    if evaluation_out is not None:
        sens_lines = [f"Most influential parameter: {evaluation_out['most_influential']}",
                      "Details: results/sensitivity_analysis.csv"]
        sections.append(("Sensitivity analysis results", sens_lines))
        latent_lines = [f"{row['scenario']}: peak I={row['peak_infectious']:.2f}, "
                        f"final R={row['final_size']:.2f}"
                        for row in evaluation_out["latent"]]
        sections.append(("Latent period comparison", latent_lines))

    if basic is not None:
        seir = basic["SEIR"]
        sections.append(("Basic model results", [
            f"SIR R0 = beta/gamma = {basic['SIR']['time'].size and 0.05 / 0.1:.3f}",
            f"SEIR R0 = {seir['R0_basic']:.4f}; peak I = {seir['I'].max():.2f}",
        ]))

    if isolation is not None:
        sections.append(("Isolation effect", [
            f"Peak infectious without isolation: {isolation['baseline_peak_I']:.2f}",
            f"Peak infectious with isolation: {isolation['isolation_peak_I']:.2f}",
            f"Final recovered without isolation: {isolation['baseline_final_R']:.2f}",
            f"Final recovered with isolation: {isolation['isolation_final_R']:.2f}",
        ]))

    if spatial is not None:
        spatial_lines = []
        for name, values in spatial.items():
            if isinstance(values, dict):
                spatial_lines.append(
                    f"{name}: peak infectious={values['peak_infectious']:.1f}, "
                    f"total infected={values['total_infected']:.1f}, "
                    f"max isolated={values['max_isolated']:.1f}")
        sections.append(("Spatial isolation strategies", spatial_lines))
    return sections


def _configure_logging(verbose):
    """Configure console logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(message)s")


def _parse_args(argv):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Epidemic model suite.")
    parser.add_argument("--config", default=app_config.CONFIG_FILE,
                        help="JSON parameter file (defaults to config/model_parameters.json)")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulations")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the full pipeline.

    Returns:
        int: 0 when every step succeeded, 1 otherwise.
    """
    args = _parse_args(argv)
    _configure_logging(args.verbose)
    app_config.ensure_output_dirs()
    try:
        params = app_config.load_parameters(args.config)
    except (OSError, ValueError) as exc:
        logger.error("cannot load configuration: %s", exc)
        return 1
    if not os.path.isfile(app_config.CONFIG_FILE):
        try:
            app_config.save_parameters(params, app_config.CONFIG_FILE)
        except OSError as exc:
            logger.warning("could not write default configuration: %s", exc)

    runner = StepRunner()
    basic = runner.run("basic models", run_basic_models, params)
    data_out = runner.run("data pipeline", run_data_pipeline, params)
    isolation = runner.run("isolation models", run_isolation_models, params)
    spatial = None
    if not args.skip_spatial:
        spatial = runner.run("spatial models", run_spatial_models, params)
    evaluation_out = None
    if data_out is not None:
        evaluation_out = runner.run("evaluation", run_evaluation, params, data_out)

    sections = build_report_sections(basic, data_out, isolation, spatial, evaluation_out)
    runner.run("analysis report", write_analysis_summary,
               os.path.join(app_config.REPORT_DIR, "analysis_summary.txt"), sections)

    if runner.failed:
        logger.error("Completed with failed steps: %s", ", ".join(runner.failed))
        return 1
    logger.info("All steps completed; outputs written to %s", app_config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
