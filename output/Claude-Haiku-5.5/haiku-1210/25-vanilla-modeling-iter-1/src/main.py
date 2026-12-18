"""Command line entry point for the epidemic modelling project.

Runs the classic SI/SIR/SEIR models, the real-data pipeline and parameter
estimation, the isolation SEIR model, the spatial Brownian model, the
sensitivity and latent-period analyses, model comparison and the final report.

Usage:
    python src/main.py [--config path/to/config.json]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import (  # noqa: E402
    DATA_OUT_DIR, FRAMES_DIR, IMAGES_DIR, RAW_DATA_PATH, REPORTS_DIR, RESULTS_DIR,
    ensure_output_dirs, load_experiment_config, save_json, write_text_lines,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    ModelEvaluator, SensitivityAnalysis, compare_latent_infectiousness,
    summarize_epidemic, write_latent_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from report import build_analysis_report  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison, plot_seir, plot_si, plot_sir,
    plot_spatial_timeseries, save_spatial_frames,
)

logger = logging.getLogger("epidemic")

SPATIAL_STRATEGIES = {
    "no_isolation": (0.0, 0.0),
    "exposed_isolation_only": (1.0 / 5.0, 0.0),
    "infectious_isolation_only": (0.0, 1.0 / 3.0),
    "full_isolation": (1.0 / 5.0, 1.0 / 3.0),
}


def _stage(name, func, *args):
    """Run one pipeline stage; log failures and return None so the other stages continue."""
    logger.info("=== %s ===", name)
    try:
        return func(*args)
    except Exception:  # keep going; the failure is logged with its traceback
        logger.exception("Stage '%s' failed", name)
        return None


def demonstrate_parameter_checks():
    """Show that invalid SIR parameters are rejected with clear messages."""
    cases = {
        "negative beta": {"beta": -0.05},
        "gamma = 0 (division by zero)": {"gamma": 0.0},
        "abnormal initial conditions": {"S0": 5, "I0": 1, "R0": 0},
        "incorrect time parameter": {"days": 0},
        "abnormal population": {"N": -10},
    }
    for label, override in cases.items():
        try:
            SIRModel(override)
        except ValueError as exc:
            logger.info("Parameter check '%s' rejected: %s", label, exc)
        else:
            logger.warning("Parameter check '%s' was not detected", label)


def run_basic_models(exp):
    """SI, SIR and SEIR simulations with their figures."""
    si = SIModel(exp["si"]).run_simulation()
    plot_si(si, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    sir = SIRModel(exp["sir"]).run_simulation()
    plot_sir(sir, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    seir = SEIRModel(exp["seir"]).run_simulation()
    plot_seir(seir, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    demonstrate_parameter_checks()
    return {"si": si, "sir": sir, "seir": seir}


def run_isolation_model(exp, basic):
    """Seven-state isolation model with and without isolation measures."""
    iso_cfg = exp["isolation"]
    baseline_cfg = dict(iso_cfg)
    baseline_cfg.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0, "deltaH": 0.0})
    baseline = IsolationSEIRModel(baseline_cfg).run_simulation()
    isolated = IsolationSEIRModel(iso_cfg).run_simulation()
    plot_isolation_comparison(baseline, isolated,
                              os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    metrics = {
        "baseline": summarize_epidemic(baseline["time"], baseline["I"], baseline["R"]),
        "isolated": summarize_epidemic(isolated["time"], isolated["I"], isolated["R"]),
    }
    lines = ["SEIR model summary", "=" * 60]
    if basic and "seir" in basic:
        seir = basic["seir"]
        summary = summarize_epidemic(seir["time"], seir["I"], seir["R"])
        lines += ["Basic SEIR (PRD parameters)",
                  f"  R0 = {seir['R0_basic']:.3f}",
                  f"  peak infected = {summary['peak_infected']:.1f} (day {summary['peak_day']:.0f})",
                  f"  final recovered = {summary['final_recovered']:.1f}", ""]
    lines += ["Seven-state isolation model",
              f"  peak infected without isolation = {metrics['baseline']['peak_infected']:.1f} "
              f"(day {metrics['baseline']['peak_day']:.0f})",
              f"  peak infected with isolation    = {metrics['isolated']['peak_infected']:.1f} "
              f"(day {metrics['isolated']['peak_day']:.0f})",
              f"  peak hospitalised (with isolation) = {float(isolated['H'].max()):.1f}",
              f"  final recovered without isolation  = {metrics['baseline']['final_recovered']:.1f}",
              f"  final recovered with isolation     = {metrics['isolated']['final_recovered']:.1f}"]
    write_text_lines(os.path.join(DATA_OUT_DIR, "seir_summary.txt"), lines)
    return metrics


def run_spatial_model(exp):
    """Spatial Brownian simulations for four isolation strategies."""
    runs = {}
    for name, (v1, v2) in SPATIAL_STRATEGIES.items():
        model = SpatialBrownianModel({**exp["spatial"], "v1": v1, "v2": v2})
        runs[name] = model.run_simulation()
    full = runs["full_isolation"]
    plot_spatial_timeseries(full, runs["no_isolation"],
                            os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))
    frames = save_spatial_frames(full["snapshots"], exp["spatial"]["grid_size"], FRAMES_DIR)
    logger.info("Saved %d spatial animation frames to %s", frames, FRAMES_DIR)
    metrics = {}
    lines = ["Spatial Brownian-motion SEIR: isolation strategies", "=" * 66]
    for name, result in runs.items():
        summary = summarize_epidemic(result["time"], result["I"], result["R"])
        metrics[name] = summary
        lines.append(f"{name:<28} peak infected = {summary['peak_infected']:>8.1f} "
                     f"(day {summary['peak_day']:>5.0f}), final recovered = "
                     f"{summary['final_recovered']:>8.1f}")
    base = metrics["no_isolation"]["peak_infected"]
    if base > 0:
        lines.append("")
        for name, summary in metrics.items():
            lines.append(f"Peak reduction vs no isolation, {name}: "
                         f"{1.0 - summary['peak_infected'] / base:.1%}")
    write_text_lines(os.path.join(RESULTS_DIR, "spatial_isolation_summary.txt"), lines)
    for result in runs.values():
        result.pop("snapshots", None)
    return metrics


def run_data_pipeline(exp):
    """Load real data, write S/E/I/R files and estimate parameters."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.warning("Real-data stage skipped: %s could not be loaded", RAW_DATA_PATH)
        return None
    write_text_lines(os.path.join(RESULTS_DIR, "column_matching_log.txt"),
                     processor.match_log + [f"Mapping accuracy: {processor.match_accuracy:.0%}"]
                     + [f"Integrity note: {issue}" for issue in processor.integrity_issues])
    daily = processor.compute_daily_states(exp["population"])
    processor.write_standard_files(DATA_OUT_DIR)
    observed = {
        "S": daily["dailyS"].to_numpy(dtype=float),
        "E": daily["dailyE"].to_numpy(dtype=float),
        "I": daily["dailyI"].to_numpy(dtype=float),
        "R": daily["dailyR"].to_numpy(dtype=float),
    }
    estimator = ParameterEstimator(exp["population"])
    fits = {}
    attempts = (
        ("SI", lambda: estimator.fit_si(observed["I"])),
        ("SIR", lambda: estimator.fit_sir(observed["I"], observed["R"])),
        ("SEIR", lambda: estimator.fit_seir(observed["E"], observed["I"], observed["R"])),
    )
    for name, attempt in attempts:
        try:
            fits[name] = attempt()
        except Exception:
            logger.exception("Parameter fitting failed for %s", name)
    write_estimation_report(os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
                            fits, exp["population"], len(daily))
    return {"processor": processor, "observed": observed, "fits": fits,
            "rows": len(daily), "accuracy": processor.match_accuracy}


def run_model_comparison(data):
    """Compare fitted models' predictions with the observed series (MSE and MAE)."""
    if not data or not data["fits"]:
        return None
    observed = {"I": data["observed"]["I"], "R": data["observed"]["R"]}
    predictions = {name: fit.predictions for name, fit in data["fits"].items()}
    rows = ModelEvaluator().compare(observed, predictions)
    ModelEvaluator.write_comparison(os.path.join(RESULTS_DIR, "model_comparison.txt"), rows,
                                    notes=[f"Observations: {data['rows']} days"])
    return rows


def run_sensitivity(exp):
    """One-at-a-time sensitivity analysis of the SEIR model."""
    sens = exp["sensitivity"]
    analysis = SensitivityAnalysis(exp["seir"], sens["parameters"], sens["perturbation_ratio"])
    rows = analysis.run()
    analysis.write_csv(os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"))
    analysis.write_summary(os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    return rows


def run_latent_comparison(exp):
    """Compare SEIR with and without transmission during the incubation period."""
    results = compare_latent_infectiousness(exp["seir"])
    write_latent_comparison(os.path.join(RESULTS_DIR, "latent_period_comparison.txt"), results)
    return results


def write_report(context):
    """Write output/reports/analysis_summary.txt."""
    return build_analysis_report(context, os.path.join(REPORTS_DIR, "analysis_summary.txt"))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain epidemic models with Brownian motion")
    parser.add_argument("--config", default=None,
                        help="optional JSON file overriding the default experiment parameters")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        experiment = load_experiment_config(args.config)
    except ValueError as exc:
        logger.error("%s", exc)
        return 1
    ensure_output_dirs()
    save_json(experiment, os.path.join(DATA_OUT_DIR, "model_config.json"))

    basic = _stage("classic SI/SIR/SEIR models", run_basic_models, experiment)
    data = _stage("real data and parameter estimation", run_data_pipeline, experiment)
    isolation = _stage("isolation SEIR model", run_isolation_model, experiment, basic)
    spatial = _stage("spatial Brownian model", run_spatial_model, experiment)
    sensitivity = _stage("sensitivity analysis", run_sensitivity, experiment)
    latent = _stage("latent-period comparison", run_latent_comparison, experiment)
    comparison = _stage("model comparison", run_model_comparison, data)
    _stage("analysis report", write_report, {
        "data": data, "comparison": comparison, "sensitivity": sensitivity,
        "isolation": isolation, "spatial": spatial, "latent": latent,
    })
    logger.info("Finished. Outputs are in the output/ directory.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
