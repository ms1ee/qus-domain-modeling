"""Main entry point: runs the complete PRD workflow.

Usage (from the project root):
    python src/main.py [--config path/to/config.json] [--log-level INFO]
"""

import argparse
import logging
import os
import sys

import numpy as np

import config
import model_evaluation as evaluation
import reporting
import visualization as viz
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel  # noqa: F401 (documented API)
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator
from validation import check_conservation

logger = logging.getLogger("epidemic_markov")


def _image(name):
    return os.path.join(config.IMAGES_DIR, name)


def run_classic_models(conf):
    """Run SI, SIR and SEIR models and save their figures (PRD 2.1)."""
    si_cfg = conf["si"]
    si_result = SIModel(si_cfg).run_simulation()
    viz.plot_si_result(si_result, _image("SI_model_result.png"), si_cfg["N"])

    sir_model = SIRModel(conf["sir"])
    sir_result = sir_model.run_simulation()
    viz.plot_sir_result(sir_result, _image("SIR_model_result.png"))
    logger.info("SIR basic reproduction number R0 = %.3f",
                sir_model.basic_reproduction_number())

    seir_model = SEIRModel(conf["seir"])
    seir_result = seir_model.run_simulation()
    viz.plot_seir_result(seir_result, _image("SEIR_model_result.png"))
    _write_seir_summary(seir_result, seir_model, os.path.join(
        config.PROCESSED_DIR, "seir_summary.txt"))

    for label, res in (("SI", si_result), ("SIR", sir_result),
                       ("SEIR", seir_result)):
        if not check_conservation(res["S"] + res.get("E", 0) + res.get("I", 0)
                                  + res.get("R", 0), si_cfg["N"] if label == "SI"
                                  else seir_model.N, rel_tol=1e-3):
            logger.warning("%s: population conservation deviates", label)
    return {"si": si_result, "sir": sir_result, "seir": seir_result,
            "sir_R0": sir_model.basic_reproduction_number()}


def _write_seir_summary(result, model, path):
    """Write data/seir_summary.txt with key SEIR outputs."""
    peak_index = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        f"N = {model.N}",
        f"basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"peak infectious I = {result['I'][peak_index]:.2f} at day {peak_index}",
        f"final susceptible S = {result['S'][-1]:.2f}",
        f"final recovered R = {result['R'][-1]:.2f}",
        f"days simulated = {len(result['time']) - 1}",
    ]
    reporting.write_text(path, "\n".join(lines) + "\n")


def run_real_data_pipeline(conf):
    """Load Hubei data, derive S/E/I/R, save files and estimate parameters (PRD 2.2)."""
    data_conf = conf["data"]
    population = data_conf["population"]
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_PATH):
        logger.error("real-data modelling skipped: data could not be loaded")
        return None
    states = processor.compute_states(population=population,
                                      latent_days=data_conf["latent_days"])
    issues = list(processor.issues) + processor.check_states(states, population)
    processor.save_processed(states, config.PROCESSED_DIR)
    observed = {name: states[name].to_numpy(dtype=float)
                for name in ("S", "E", "I", "R")}

    estimator = ParameterEstimator(observed, population,
                                   fit_dt=data_conf["dt_fit"])
    sir_fit = estimator.estimate_sir()
    seir_fit = estimator.estimate_seir()
    reporting.write_estimation_report(
        os.path.join(config.RESULTS_DIR, "parameter_estimation.txt"),
        sir_fit, seir_fit, estimator.n_days)

    configs = evaluation.build_fitted_configs(
        observed, population, sir_fit, seir_fit, estimator.n_days,
        data_conf["dt_fit"])
    sir_pred = SIRModel(configs["sir"]).run_simulation()
    viz.plot_observed_vs_fitted(observed, sir_pred,
                                _image("SIR_fit_vs_data.png"))
    return {"observed": observed, "sir_fit": sir_fit, "seir_fit": seir_fit,
            "configs": configs, "issues": issues, "n_days": estimator.n_days}


def run_isolation_model(conf):
    """Run the isolation SEIR model and save the comparison chart (PRD 2.3)."""
    comparison = evaluation.run_isolation_comparison(conf["isolation_seir"])
    viz.plot_isolation_comparison(comparison["baseline"], comparison["isolated"],
                                  _image("isolation_comparison.png"))
    base, iso = comparison["baseline"], comparison["isolated"]
    return {
        "baseline_peak": float(np.max(base["I"])),
        "isolated_peak": float(np.max(iso["I"])),
        "baseline_total": float(base["N"] - base["S"][-1]),
        "isolated_total": float(iso["N"] - iso["S"][-1]),
    }


def run_spatial_model(conf):
    """Run the spatial Brownian model and save frames and time series (PRD 2.4)."""
    spatial_cfg = conf["spatial"]
    result = SpatialBrownianModel(spatial_cfg).run_simulation()
    viz.plot_spatial_timeseries(result, _image("spatial_brownian_timeseries.png"))
    viz.plot_spatial_frames(result["snapshots"], spatial_cfg["grid_size"],
                            config.FRAMES_DIR)
    return result


def main(argv=None):
    """Command-line entry point. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=None,
                        help="optional JSON configuration file")
    parser.add_argument("--log-level", default="INFO",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian model (slowest step)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        conf = config.load_config(args.config)
    except (OSError, ValueError) as exc:
        logger.error("configuration error: %s", exc)
        return 1

    config.ensure_output_dirs()
    config.save_config(conf, config.CONFIG_PATH)
    failures = []
    ctx = {"failures": failures}

    def step(name, func, *func_args):
        """Run one pipeline step; record failures without aborting the run."""
        try:
            return func(*func_args)
        except Exception as exc:  # keep the remaining steps running
            logger.exception("step '%s' failed: %s", name, exc)
            failures.append(f"{name}: {exc}")
            return None

    classic = step("classic models", run_classic_models, conf)
    if classic:
        ctx.update(sir_result=classic["sir"], seir_result=classic["seir"],
                   sir_R0=classic["sir_R0"])

    real = step("real data pipeline", run_real_data_pipeline, conf)
    if real:
        ctx["issues"] = real["issues"]
        ctx["fits"] = {"sir": real["sir_fit"], "seir": real["seir_fit"]}
        comparison = step("prediction comparison", evaluation.compare_model_predictions,
                          real["observed"], conf["data"]["population"],
                          real["sir_fit"], real["seir_fit"], real["n_days"],
                          conf["data"]["dt_fit"])
        if comparison is not None:
            reporting.write_model_comparison(
                os.path.join(config.RESULTS_DIR, "model_comparison.txt"), comparison)
            ctx["comparison"] = comparison
        sens_cfgs = real["configs"]
        factors = conf["evaluation"]["sensitivity_factors"]
        sensitivity = step("sensitivity analysis", evaluation.run_sensitivity_analysis,
                           sens_cfgs["sir"], sens_cfgs["seir"], factors)
        if sensitivity is not None:
            sensitivity.to_csv(os.path.join(config.RESULTS_DIR,
                                            "sensitivity_analysis.csv"), index=False)
            lines = evaluation.summarize_sensitivity(sensitivity)
            reporting.write_sensitivity_summary(
                os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"),
                lines)
            ctx["sensitivity_lines"] = lines
    else:
        # Sensitivity analysis still runs on the PRD default parameters.
        sensitivity = step("sensitivity analysis", evaluation.run_sensitivity_analysis,
                           conf["sir"], conf["seir"],
                           conf["evaluation"]["sensitivity_factors"])
        if sensitivity is not None:
            sensitivity.to_csv(os.path.join(config.RESULTS_DIR,
                                            "sensitivity_analysis.csv"), index=False)
            lines = evaluation.summarize_sensitivity(sensitivity)
            reporting.write_sensitivity_summary(
                os.path.join(config.RESULTS_DIR, "sensitivity_analysis_summary.txt"),
                lines)
            ctx["sensitivity_lines"] = lines

    seir_cfg = conf["seir"]
    latent = step("latent period comparison", evaluation.run_latent_period_comparison,
                  seir_cfg, conf["evaluation"]["latent_infectivity"])
    if latent is not None:
        reporting.write_latent_comparison(
            os.path.join(config.RESULTS_DIR, "latent_period_comparison.txt"), latent)
        ctx["latent"] = latent

    isolation = step("isolation model", run_isolation_model, conf)
    if isolation:
        ctx["isolation"] = isolation

    if not args.skip_spatial:
        step("spatial model", run_spatial_model, conf)
        spatial = step("spatial isolation strategies",
                       evaluation.compare_isolation_strategies, conf["spatial"],
                       conf["evaluation"]["spatial_repeats"])
        if spatial is not None:
            ctx["spatial"] = spatial
    else:
        logger.info("spatial model skipped (--skip-spatial)")

    summary = reporting.build_analysis_summary(ctx)
    reporting.write_text(os.path.join(config.REPORTS_DIR, "analysis_summary.txt"),
                         summary)
    logger.info("pipeline finished with %d failed step(s)", len(failures))
    return 0 if not failures else 2


if __name__ == "__main__":
    sys.exit(main())
