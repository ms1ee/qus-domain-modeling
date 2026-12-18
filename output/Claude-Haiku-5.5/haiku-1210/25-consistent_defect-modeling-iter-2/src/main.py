"""Main entry point: runs all models, the real-data pipeline and the reports.

Usage:
    python src/main.py [--data data/epidemic_data.xlsx] [--output output]
                       [--config config/model_config.json] [--no-spatial]
"""

import argparse
import logging
import os
import sys

if __package__ in (None, ""):
    # Allow ``python src/main.py`` by making the src directory importable.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import load_model_config, save_model_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    analyze_isolation_strategies,
    run_latent_period_comparison,
    run_model_comparison,
    run_sensitivity_analysis,
    write_analysis_summary,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from utils import (  # noqa: E402
    PROJECT_ROOT,
    ensure_directories,
    setup_logging,
    write_lines,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Epidemic models with Markov chains "
                                                 "and Brownian motion")
    parser.add_argument("--data", default=os.path.join(PROJECT_ROOT, "data", "epidemic_data.xlsx"),
                        help="path to the Hubei COVID-19 Excel/CSV file")
    parser.add_argument("--output", default=os.path.join(PROJECT_ROOT, "output"),
                        help="output directory")
    parser.add_argument("--config", default=os.path.join(PROJECT_ROOT, "config", "model_config.json"),
                        help="JSON configuration file")
    parser.add_argument("--no-spatial", action="store_true",
                        help="skip the spatial Brownian simulation")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def build_output_layout(output_dir):
    """Create the output directory tree described in the PRD and return its paths."""
    base = os.path.abspath(output_dir)
    layout = {
        "output": base,
        "images": os.path.join(base, "images"),
        "frames": os.path.join(base, "images", "spatial_spread_frames"),
        "data": os.path.join(base, "data"),
        "results": os.path.join(base, "results"),
        "reports": os.path.join(base, "reports"),
    }
    ensure_directories(layout.values())
    return layout


def _run_stage(name, func, *args):
    """Run one pipeline stage; log and continue on failure."""
    logger.info("=== %s ===", name)
    try:
        return func(*args)
    except Exception:  # keep the remaining stages running
        logger.exception("Stage '%s' failed", name)
        return None


def run_classic_models(cfg, layout):
    """SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel(cfg["si"]).run_simulation()
    plot_si_result(si_result, os.path.join(layout["images"], "SI_model_result.png"))

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, os.path.join(layout["images"], "SIR_model_result.png"))

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, os.path.join(layout["images"], "SEIR_model_result.png"))

    seir_lines = [
        "SEIR model summary",
        "",
        f"population N = {seir_model.N}",
        f"beta = {seir_model.beta}, sigma = {seir_model.sigma}, "
        f"gamma = {seir_model.gamma}, r = {seir_model.r}",
        f"basic reproduction number R0 = {seir_model.R0_basic:.4f}",
        f"peak infectious = {seir_result['I'].max():.2f} on day {int(seir_result['I'].argmax())}",
        f"final susceptible = {seir_result['S'][-1]:.2f}",
        f"final recovered = {seir_result['R'][-1]:.2f}",
    ]
    write_lines(os.path.join(layout["data"], "seir_summary.txt"), seir_lines)

    report = [
        f"SI: final infectious = {si_result['I'][-1]:.2f}",
        f"SIR: R0 = {sir_model.basic_reproduction_number:.4f}, "
        f"peak infectious = {sir_result['I'].max():.2f}",
        f"SEIR: R0 = {seir_model.R0_basic:.4f}, "
        f"peak infectious = {seir_result['I'].max():.2f}",
    ]
    return {"report": report}


def run_real_data_pipeline(data_path, cfg, layout):
    """Preprocess real data, write standard files, fit parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        message = f"Real data could not be loaded from {data_path}"
        logger.error(message)
        return {"report": [message]}

    data_cfg = cfg["data"]
    population = int(data_cfg["population"])
    processor.save_raw_csv(os.path.join(layout["data"], "raw_epidemic_data.csv"))
    processor.compute_daily_series(population, int(data_cfg["latent_days"]))
    processor.write_standard_files(layout["data"])
    observed = processor.observed_arrays()

    est_cfg = cfg["estimation"]
    estimator = ParameterEstimator(est_cfg["method"], est_cfg["convergence_tolerance"])
    sir_fit = estimator.fit_sir(observed["I"], observed["R"], population)
    seir_fit = estimator.fit_seir(observed["I"], observed["R"], population)
    estimation_lines = write_estimation_report(
        [sir_fit, seir_fit], os.path.join(layout["results"], "parameter_estimation.txt"))

    comparison = run_model_comparison(
        observed["I"], observed["R"], population, sir_fit, seir_fit,
        os.path.join(layout["results"], "model_comparison.txt"))

    info = processor.dataset_info()
    report = [f"Data source: {info.get('source')} ({info.get('rows')} rows, "
              f"{info.get('columns')} columns)",
              f"Column matching accuracy: {100 * processor.matching_accuracy:.0f}%"]
    report += [f"Integrity note: {note}" for note in processor.integrity_notes]
    report += ["Parameter estimation:"] + [f"  {line}" for line in estimation_lines[2:]]
    report += ["Prediction accuracy:"] + [f"  {line}" for line in comparison["report"][2:]]
    return {"sir_fit": sir_fit, "seir_fit": seir_fit,
            "comparison": comparison, "report": report}


def _isolation_series(model):
    return {"time": model.time, "I": model.I, "H": model.H}


def run_isolation_model(cfg, layout):
    """Seven-state isolation SEIR model with and without isolation."""
    iso_cfg = cfg["isolation_seir"]
    baseline_cfg = dict(iso_cfg)
    baseline_cfg["q"] = 0.0
    baseline_cfg["alpha"] = 0.0

    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()

    plot_isolation_comparison(_isolation_series(baseline), _isolation_series(isolated),
                              os.path.join(layout["images"], "isolation_comparison.png"))

    peak_base = float(baseline.I.max())
    peak_iso = float(isolated.I.max())
    reduction = 100.0 * (1.0 - peak_iso / peak_base) if peak_base > 0 else 0.0
    total_base = float(baseline.N - baseline.S[-1] - baseline.Sq[-1])
    total_iso = float(isolated.N - isolated.S[-1] - isolated.Sq[-1])
    report = [
        f"Peak infectious without isolation: {peak_base:.1f}",
        f"Peak infectious with isolation: {peak_iso:.1f} (reduction {reduction:.2f}%)",
        f"Total infected without isolation: {total_base:.1f}",
        f"Total infected with isolation: {total_iso:.1f}",
    ]
    return {"report": report}


def run_spatial_model(cfg, layout):
    """Spatial Brownian SEIR simulation, frames, time series and strategy study."""
    spatial_cfg = cfg["spatial"]
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation()

    plot_spatial_timeseries(result, os.path.join(layout["images"], "spatial_brownian_timeseries.png"))
    frames = save_spatial_frames(result["snapshots"], layout["frames"], int(spatial_cfg["grid_size"]),
                                 int(spatial_cfg.get("frame_interval", 5)),
                                 int(spatial_cfg.get("dpi", 120)))
    rows = analyze_isolation_strategies(
        spatial_cfg, os.path.join(layout["results"], "spatial_isolation_strategies.txt"))

    report = [
        f"Spatial model: peak infectious = {int(result['I'].max())} "
        f"on day {int(result['I'].argmax())}",
        f"Spatial model: final recovered = {int(result['R'][-1])}",
        f"Frames written: {len(frames)}",
    ]
    for row in rows:
        report.append(f"Isolation strategy {row['strategy']}: total infected "
                      f"{row['total_infected']} ({row['total_reduction_pct']:.2f}% reduction)")
    return {"report": report}


def run_sensitivity(cfg, layout):
    """Parameter sensitivity analysis of the SEIR model."""
    ratios = [float(r) for r in cfg["sensitivity"]["ratios"]]
    lines = run_sensitivity_analysis(
        cfg["seir"], ratios,
        os.path.join(layout["results"], "sensitivity_analysis.csv"),
        os.path.join(layout["results"], "sensitivity_analysis_summary.txt"))
    return {"report": lines[2:]}


def run_latent(cfg, layout):
    """Latent-period infectiousness comparison."""
    factor = cfg["latent_period"]["latent_transmission_factor"]
    outcome = run_latent_period_comparison(
        cfg["seir"], factor, os.path.join(layout["results"], "latent_period_comparison.txt"))
    return {"report": outcome["report"][2:]}


def main(argv=None):
    """Run the complete program. Returns the process exit code."""
    args = parse_args(argv)
    setup_logging(logging.DEBUG if args.verbose else logging.INFO)

    cfg = load_model_config(args.config)
    if not os.path.isfile(args.config):
        save_model_config(args.config, cfg)
    layout = build_output_layout(args.output)
    logger.info("Output directory: %s", layout["output"])

    classic = _run_stage("classic models", run_classic_models, cfg, layout)
    real = _run_stage("real data pipeline", run_real_data_pipeline, args.data, cfg, layout)
    isolation = _run_stage("isolation model", run_isolation_model, cfg, layout)
    spatial = None
    if not args.no_spatial:
        spatial = _run_stage("spatial model", run_spatial_model, cfg, layout)
    sensitivity = _run_stage("sensitivity analysis", run_sensitivity, cfg, layout)
    latent = _run_stage("latent period comparison", run_latent, cfg, layout)

    sections = [
        ("1. Classic model results", (classic or {}).get("report", ["Stage failed or skipped."])),
        ("2. Real data modelling and parameter estimation",
         (real or {}).get("report", ["Stage failed or skipped."])),
        ("3. Improved isolation SEIR model", (isolation or {}).get("report", ["Stage failed or skipped."])),
        ("4. Spatial Brownian model and isolation strategies",
         (spatial or {}).get("report", ["Stage failed or skipped or disabled."])),
        ("5. Sensitivity analysis", (sensitivity or {}).get("report", ["Stage failed or skipped."])),
        ("6. Latent period infectiousness", (latent or {}).get("report", ["Stage failed or skipped."])),
    ]
    if real and "sir_fit" in real:
        sections.append(("7. Model fit assessment", [
            f"Best model by prediction error: {real['comparison']['best_model']}",
            f"SIR fitted beta={real['sir_fit'].fitted_beta:.6f}, "
            f"gamma={real['sir_fit'].fitted_gamma:.6f}, MSE={real['sir_fit'].mse:.6g}",
            f"SEIR fitted beta={real['seir_fit'].fitted_beta:.6f}, "
            f"sigma={real['seir_fit'].fitted_sigma:.6f}, "
            f"gamma={real['seir_fit'].fitted_gamma:.6f}, MSE={real['seir_fit'].mse:.6g}",
        ]))
    write_analysis_summary(os.path.join(layout["reports"], "analysis_summary.txt"), sections)
    logger.info("Analysis summary written to %s",
                os.path.join(layout["reports"], "analysis_summary.txt"))
    logger.info("Program finished.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
