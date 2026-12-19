"""Main entry point for the epidemic modelling pipeline.

Usage:
    python src/main.py [--data PATH] [--output DIR] [--config JSON] [--no-frames]

The pipeline runs the classic SI/SIR/SEIR simulations, the Hubei data
processing and parameter estimation, the isolation SEIR study, the spatial
Brownian-motion study, the sensitivity and latent-period analyses, and writes
the analysis report. A failing step is logged and the remaining steps run.
"""

import argparse
import logging
import os
import sys
from datetime import date

import numpy as np

import config as app_config
import model_evaluation
import validation
import visualization
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimates

LOGGER = logging.getLogger("epidemic")


def setup_logging():
    """Configure console logging for the pipeline."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")


def build_paths(output_dir):
    """Create the output directory tree and return the key paths."""
    paths = {
        "root": output_dir,
        "images": os.path.join(output_dir, "images"),
        "frames": os.path.join(output_dir, "images", "spatial_spread_frames"),
        "data": os.path.join(output_dir, "data"),
        "results": os.path.join(output_dir, "results"),
        "reports": os.path.join(output_dir, "reports"),
    }
    for path in paths.values():
        os.makedirs(path, exist_ok=True)
    return paths


def run_step(name, func, failures, *args, **kwargs):
    """Run one pipeline step; on any error log it, record it and return None."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # keep the remaining steps running
        LOGGER.error("%s failed: %s", name, exc, exc_info=True)
        failures.append(f"{name}: {exc}")
        return None


def write_seir_summary(path, result, model):
    """Write a short text summary of the SEIR run to ``path``."""
    peak_index = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        f"N = {model.N:.0f}, beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}",
        f"Basic reproduction number beta/gamma = {result['R0_basic']:.4f}",
        f"Peak infected = {result['I'][peak_index]:.2f} on day {peak_index}",
        f"Final recovered = {result['R'][-1]:.2f} ({result['R'][-1] / model.N:.4%} of N)",
        f"Final susceptible = {result['S'][-1]:.2f}",
    ]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def run_classic_models(cfg, paths):
    """Run the SI, SIR and SEIR models and produce their figures."""
    images = paths["images"]
    si_result = SIModel(cfg["si"]).run_simulation()
    visualization.plot_si_result(si_result, os.path.join(images, "SI_model_result.png"))

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    visualization.plot_sir_result(sir_result, os.path.join(images, "SIR_model_result.png"),
                                  sir_model.basic_reproduction_number())

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    visualization.plot_seir_result(seir_result, os.path.join(images, "SEIR_model_result.png"))
    write_seir_summary(os.path.join(paths["data"], "seir_summary.txt"), seir_result, seir_model)
    return {
        "SI_peak": float(np.max(si_result["I"])),
        "SIR_R0": float(sir_model.basic_reproduction_number()),
        "SIR_peak": float(np.max(sir_result["I"])),
        "SEIR_R0": float(seir_result["R0_basic"]),
        "SEIR_peak": float(np.max(seir_result["I"])),
    }


def run_data_pipeline(cfg, paths):
    """Process the Hubei data, estimate parameters and compare model predictions."""
    data_cfg = cfg["data"]
    processor = DataProcessor(population=data_cfg["population"],
                              incubation_days=data_cfg["incubation_days"])
    if not processor.load_raw_data(cfg["data_file"]):
        raise FileNotFoundError(processor.last_error)
    for note in processor.cleaning_notes:
        LOGGER.warning("data cleaning: %s", note)
    for issue in processor.check_integrity():
        LOGGER.warning("data integrity: %s", issue)

    processor.compute_daily_states()
    processor.save_processed(paths["data"])
    states = processor.get_compartments()
    for issue in validation.check_result_consistency(states, data_cfg["population"]):
        LOGGER.warning("state consistency: %s", issue)

    estimator = ParameterEstimator(states, dt=data_cfg["fit_dt"])
    fits, fit_errors = estimator.fit_all()
    write_estimates(os.path.join(paths["results"], "parameter_estimation.txt"),
                    fits, fit_errors)

    observed = states["I"]
    predictions = {fit.model_name: fit.fitted["I"] for fit in fits}
    metrics = model_evaluation.evaluate_predictions(observed, predictions)
    model_evaluation.write_model_comparison(
        os.path.join(paths["results"], "model_comparison.txt"), metrics, observed.size)
    return {"fits": fits, "fit_errors": fit_errors, "metrics": metrics,
            "notes": processor.cleaning_notes}


def run_isolation_study(cfg, paths):
    """Simulate the seven-state isolation model with and without isolation."""
    iso_cfg = cfg["isolation"]
    isolated = IsolationSEIRModel(iso_cfg).run_simulation()
    baseline_cfg = dict(iso_cfg)
    baseline_cfg.update(q=0.0, alpha=0.0, lambda_val=0.0, deltaI=0.0, deltaH=0.0)
    baseline = IsolationSEIRModel(baseline_cfg).run_simulation()
    visualization.plot_isolation_comparison(
        baseline, isolated, os.path.join(paths["images"], "isolation_comparison.png"))
    peak_base = float(np.max(baseline["I"]))
    peak_iso = float(np.max(isolated["I"]))
    reduction = (peak_base - peak_iso) / peak_base * 100.0 if peak_base > 0 else 0.0
    return {"peak_without": peak_base, "peak_with": peak_iso, "reduction_pct": reduction,
            "final_recovered_without": float(baseline["R"][-1]),
            "final_recovered_with": float(isolated["R"][-1])}


def run_spatial_study(cfg, paths, save_frames):
    """Run the spatial Brownian-motion model with and without isolation."""
    sp_cfg = dict(cfg["spatial"])
    with_iso = SpatialBrownianModel(sp_cfg)
    res_iso = with_iso.run_simulation()

    no_iso_cfg = dict(sp_cfg)
    no_iso_cfg.update(v1=0.0, v2=0.0, record_history=False)
    res_no = SpatialBrownianModel(no_iso_cfg).run_simulation()

    visualization.plot_spatial_timeseries(
        res_iso, os.path.join(paths["images"], "spatial_brownian_timeseries.png"),
        baseline=res_no)
    frame_count = 0
    if save_frames:
        frames = visualization.save_spatial_frames(with_iso.history, sp_cfg["grid_size"],
                                                   paths["frames"])
        frame_count = len(frames)
    return {"peak_with": float(np.max(res_iso["I"])),
            "peak_without": float(np.max(res_no["I"])),
            "final_R_with": float(res_iso["R"][-1]),
            "final_R_without": float(res_no["R"][-1]),
            "frames": frame_count}


def run_sensitivity_and_latent(cfg, paths):
    """Run the sensitivity analysis and the latent-period comparison."""
    sens = cfg["sensitivity"]
    base = sens["base_seir"]
    rows = model_evaluation.run_sensitivity_analysis(base, sens["parameters"],
                                                     sens["variations"])
    model_evaluation.write_sensitivity_csv(
        os.path.join(paths["results"], "sensitivity_analysis.csv"), rows)
    model_evaluation.write_sensitivity_summary(
        os.path.join(paths["results"], "sensitivity_analysis_summary.txt"), rows, base)
    comparisons = model_evaluation.run_latent_period_comparison(base)
    model_evaluation.write_latent_comparison(
        os.path.join(paths["results"], "latent_period_comparison.txt"), comparisons, base)
    return {"ranking": model_evaluation.rank_parameters(rows), "latent": comparisons}


def write_analysis_report(path, summary):
    """Write the analysis summary report to ``path``."""
    lines = [
        "Analysis summary",
        f"Generated on: {date.today().isoformat()}",
        "",
        "1. Classic model fit assessment",
    ]
    for key, value in summary.get("classic", {}).items():
        lines.append(f"   {key} = {value:.4f}")

    lines += ["", "2. Parameter estimation results"]
    for fit in summary.get("fits", []):
        params = ", ".join(f"{e.parameter_name}={e.value:.4g} (SE {e.error:.3g})"
                           for e in fit.estimates)
        lines.append(f"   {fit.model_name}: {params}; converged={fit.success}")
        for key, value in fit.rmse.items():
            lines.append(f"      RMSE({key}) = {value:.4g}")
    for name, message in summary.get("fit_errors", {}).items():
        lines.append(f"   {name}: fitting failed ({message})")

    lines += ["", "3. Prediction accuracy (in-sample, active infected I)"]
    for metric in summary.get("metrics", []):
        lines.append(f"   {metric.model_name}: MSE = {metric.mse:.4g}, MAE = {metric.mae:.4g}")

    lines += ["", "4. Sensitivity analysis (elasticity of peak infected)"]
    for name, elasticity in summary.get("ranking", []):
        lines.append(f"   {name}: {elasticity:.4f}")

    lines += ["", "5. Isolation and spatial results"]
    iso = summary.get("isolation")
    if iso:
        lines.append(f"   Isolation SEIR peak infected: without {iso['peak_without']:.2f}, "
                     f"with {iso['peak_with']:.2f} (reduction {iso['reduction_pct']:.2f}%)")
    spatial = summary.get("spatial")
    if spatial:
        lines.append(f"   Spatial peak infected: without isolation {spatial['peak_without']:.2f}, "
                     f"with isolation {spatial['peak_with']:.2f}")
        lines.append(f"   Spatial final recovered: without isolation {spatial['final_R_without']:.2f}, "
                     f"with isolation {spatial['final_R_with']:.2f}")
        lines.append(f"   Animation frames written: {spatial['frames']}")

    lines += ["", "6. Model comparison conclusions"]
    metrics = summary.get("metrics", [])
    if metrics:
        best = min(metrics, key=lambda m: m.mse)
        lines.append(f"   Lowest MSE on the real data: {best.model_name} (MSE {best.mse:.4g}).")
        lines.append("   Predictions are in-sample; out-of-sample validation is not performed.")
    else:
        lines.append("   Real-data comparison not available.")

    lines += ["", "Warnings and failed steps"]
    failures = summary.get("failures", [])
    if failures:
        lines += [f"   - {item}" for item in failures]
    else:
        lines.append("   none")

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Epidemic model analysis pipeline")
    parser.add_argument("--data", help="path to the Hubei Excel data file")
    parser.add_argument("--output", help="output directory (default: output)")
    parser.add_argument("--config", help="JSON configuration file overriding the defaults")
    parser.add_argument("--no-frames", action="store_true",
                        help="skip writing the spatial animation frames")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the whole pipeline. Returns the process exit code."""
    setup_logging()
    args = parse_args(argv)
    try:
        cfg = app_config.load_config(args.config)
    except (OSError, ValueError) as exc:
        LOGGER.error("cannot load configuration: %s", exc)
        return 1
    if args.data:
        cfg["data_file"] = args.data
    if args.output:
        cfg["output_dir"] = args.output

    paths = build_paths(cfg["output_dir"])
    app_config.save_config(os.path.join(paths["root"], "config.json"), cfg)
    np.random.seed(int(cfg["random_seed"]))

    failures = []
    summary = {"failures": failures}

    summary["classic"] = run_step("classic models", run_classic_models, failures, cfg, paths) or {}
    data_result = run_step("data pipeline", run_data_pipeline, failures, cfg, paths)
    if data_result:
        summary.update(fits=data_result["fits"], fit_errors=data_result["fit_errors"],
                       metrics=data_result["metrics"])
        failures.extend(f"data cleaning: {note}" for note in data_result["notes"])
    summary["isolation"] = run_step("isolation study", run_isolation_study,
                                    failures, cfg, paths)
    summary["spatial"] = run_step("spatial study", run_spatial_study, failures,
                                  cfg, paths, not args.no_frames)
    sens_result = run_step("sensitivity and latent analysis", run_sensitivity_and_latent,
                           failures, cfg, paths)
    if sens_result:
        summary["ranking"] = sens_result["ranking"]

    report_path = os.path.join(paths["reports"], "analysis_summary.txt")
    run_step("analysis report", write_analysis_report, failures, report_path, summary)
    LOGGER.info("pipeline finished; report written to %s", report_path)
    if failures:
        LOGGER.warning("%d step(s) reported problems; see the report", len(failures))
    return 0


if __name__ == "__main__":
    sys.exit(main())
