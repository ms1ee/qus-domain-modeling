"""Command-line entry point for the epidemic modelling pipeline.

Usage (from the project root):
    python src/main.py [--config config/model_config.json]
                       [--output output] [--write-default-config FILE]
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import (  # noqa: E402
    OUTPUT_DIR,
    PROJECT_ROOT,
    RAW_DATA_FILE,
    load_config,
    write_default_config,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_model_predictions,
    run_latent_period_comparison,
    run_sensitivity_analysis,
    run_spatial_isolation_comparison,
    scenario_metrics,
    sensitivity_elasticities,
    spatial_summary,
    write_sensitivity_csv,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from parameter_estimation import ParameterEstimator  # noqa: E402
from reporting import (  # noqa: E402
    write_analysis_summary,
    write_latent_period_comparison,
    write_model_comparison,
    write_parameter_estimation,
    write_seir_summary,
    write_sensitivity_summary,
    write_lines,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_si_model,
    plot_seir_model,
    plot_sir_model,
    plot_spatial_timeseries,
    save_spatial_frames,
)

LOGGER = logging.getLogger("epidemic")
FRAME_EVERY_DAYS = 5


def ensure_output_dirs(output_root):
    """Create the output directory tree and return its paths."""
    root = Path(output_root)
    dirs = {
        "root": root,
        "images": root / "images",
        "frames": root / "images" / "spatial_spread_frames",
        "data": root / "data",
        "results": root / "results",
        "reports": root / "reports",
    }
    for key in ("images", "frames", "data", "results", "reports"):
        dirs[key].mkdir(parents=True, exist_ok=True)
    return dirs


def run_classic_models(cfg, dirs):
    """SI, SIR and SEIR simulations with their figures."""
    lines = []
    si = SIModel(cfg["si"])
    si_result = si.run_simulation()
    plot_si_model(si_result, dirs["images"] / "SI_model_result.png")
    lines.append(f"SI: final infected = {si_result['I'][-1]:.2f} "
                 f"of N = {si.N:g}")

    sir = SIRModel(cfg["sir"])
    sir_result = sir.run_simulation()
    plot_sir_model(sir_result, sir.basic_reproduction_number,
                   dirs["images"] / "SIR_model_result.png")
    peak = int(sir_result["I"].argmax())
    lines.append(
        f"SIR: R0 = beta/gamma = {sir.basic_reproduction_number:.4f}; "
        f"peak I = {sir_result['I'][peak]:.2f} on day {peak}; "
        f"final R = {sir_result['R'][-1]:.2f}"
    )

    seir = SEIRModel(cfg["seir"])
    seir_result = seir.run_simulation()
    plot_seir_model(seir_result, dirs["images"] / "SEIR_model_result.png")
    write_seir_summary(dirs["data"] / "seir_summary.txt",
                       seir_result, seir.N)
    lines.append(
        f"SEIR: R0 = {seir_result['R0_basic']:.4f}; final R = "
        f"{seir_result['R'][-1]:.2f}"
    )
    return lines


def run_data_pipeline(cfg, dirs):
    """Load real data, write processed files, fit models and compare."""
    data_cfg = cfg["data"]
    population = data_cfg["population"]
    processor = DataProcessor()
    loaded = processor.load_raw_data(str(RAW_DATA_FILE))
    write_lines(dirs["reports"] / "data_matching_log.txt",
                processor.get_matching_log().splitlines() or ["(empty)"])
    if not loaded:
        raise RuntimeError(f"could not load data from {RAW_DATA_FILE}")

    daily = processor.preprocess(population, data_cfg["latent_days"])
    processor.write_processed_files(daily, dirs["data"])

    days = daily["day"].to_numpy()
    infected = daily["I"].to_numpy()
    removed = daily["R"].to_numpy()
    exposed = daily["E"].to_numpy()

    estimator = ParameterEstimator(method=data_cfg["estimation_method"])
    fits = estimator.fit_all(days, infected, removed, population,
                             initial_exposed=float(exposed[0]))
    write_parameter_estimation(dirs["results"] / "parameter_estimation.txt",
                               fits, population,
                               data_cfg["estimation_method"])
    metrics = compare_model_predictions(infected, removed, fits)
    write_model_comparison(dirs["results"] / "model_comparison.txt",
                           metrics)

    lines = [f"Data rows used: {len(days)}",
             f"Validation messages: {processor.validation_messages or 'none'}"]
    for name, result in fits.items():
        params = ", ".join(f"{e.parameter_name}={e.fitted_value:.4g}"
                           for e in result.estimates)
        lines.append(f"{name} fit ({'converged' if result.converged else 'not converged'}): "
                     f"{params}; RMSE(I)={result.rmse:.2f}")
    for target in ("I", "R"):
        subset = [m for m in metrics if m.target == target]
        if subset:
            best = min(subset, key=lambda m: m.mse)
            lines.append(f"Best prediction for {target}: {best.model_name} "
                         f"(MSE={best.mse:.4g}, MAE={best.mae:.4g})")
    return lines


def run_isolation_pipeline(cfg, dirs):
    """Seven-state isolation model under three isolation scenarios."""
    base = dict(cfg["isolation"])
    scenarios = {
        "No isolation": {**base, "q": 0.0, "alpha": 0.0},
        "PRD isolation (q=1e-6)": dict(base),
        "Intensified isolation (q=1e-5)": {**base, "q": 1e-5,
                                           "alpha": 0.05},
    }
    results = {}
    lines = []
    for name, scenario_cfg in scenarios.items():
        model = IsolationSEIRModel(scenario_cfg)
        model.solve_ode()
        results[name] = {"time": model.time, "I": model.I, "H": model.H,
                         "S": model.S, "R": model.R}
        metrics = scenario_metrics(model.time, model.I, model.R)
        total_ever = float(model.N - model.S[-1])
        lines.append(
            f"{name}: peak I = {metrics['peak_infected']:.2f} on day "
            f"{metrics['peak_day']:.0f}; peak H = {model.H.max():.2f}; "
            f"total ever infected = {total_ever:.2f}"
        )
    plot_isolation_comparison(results,
                              dirs["images"] / "isolation_comparison.png")
    base_peak = results["No isolation"]["I"].max()
    prd_peak = results["PRD isolation (q=1e-6)"]["I"].max()
    lines.append(
        f"PRD isolation changes peak I by {prd_peak - base_peak:+.2f}"
    )
    return lines


def run_spatial_pipeline(cfg, dirs):
    """Brownian spatial simulation with and without isolation."""
    population = cfg["spatial"]["num_individuals"]
    comparison = run_spatial_isolation_comparison(cfg["spatial"])
    plot_spatial_timeseries(comparison["isolation"],
                            comparison["no_isolation"],
                            dirs["images"] / "spatial_brownian_timeseries.png")
    save_spatial_frames(
        comparison["isolation"]["snapshots"], dirs["frames"],
        grid_size=cfg["spatial"]["grid_size"],
        frame_every=FRAME_EVERY_DAYS,
    )
    iso = spatial_summary(comparison["isolation"], population)
    base = spatial_summary(comparison["no_isolation"], population)
    lines = [
        f"Individuals: {population}",
        f"Without isolation: peak I = {base['peak_infected']:.1f} on day "
        f"{base['peak_day']:.0f}; total ever infected = "
        f"{base['total_ever_infected']:.1f}",
        f"With isolation: peak I = {iso['peak_infected']:.1f} on day "
        f"{iso['peak_day']:.0f}; total ever infected = "
        f"{iso['total_ever_infected']:.1f}",
        f"Isolation reduces total infections by "
        f"{base['total_ever_infected'] - iso['total_ever_infected']:.1f}",
    ]
    return lines


def run_evaluation(cfg, dirs):
    """Sensitivity analysis and latent-period comparison."""
    rows = run_sensitivity_analysis(cfg["seir"])
    write_sensitivity_csv(rows, dirs["results"] / "sensitivity_analysis.csv")
    elasticities = sensitivity_elasticities(rows)
    write_sensitivity_summary(dirs["results"] /
                              "sensitivity_analysis_summary.txt",
                              rows, elasticities)
    latent = run_latent_period_comparison(cfg["seir"])
    write_latent_period_comparison(dirs["results"] /
                                   "latent_period_comparison.txt", latent)
    lines = [f"{name}: elasticity of peak I = {value:.4f}"
             for name, value in elasticities.items()]
    lines.append(
        f"Latent infectiousness raises peak I from "
        f"{latent[0]['peak_infected']:.1f} to {latent[1]['peak_infected']:.1f}"
    )
    return lines


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Markov chain / Brownian motion epidemic modelling."
    )
    parser.add_argument("--config", type=Path, default=None,
                        help="JSON configuration file")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR,
                        help="output root directory")
    parser.add_argument("--write-default-config", type=Path, default=None,
                        help="write the default configuration and exit")
    parser.add_argument("--log-level", default="INFO")
    return parser


def main(argv=None):
    """Run every module of the pipeline. Returns a process exit code."""
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.write_default_config is not None:
        path = write_default_config(args.write_default_config)
        LOGGER.info("default configuration written to %s", path)
        return 0
    try:
        cfg = load_config(args.config)
    except ValueError as exc:
        LOGGER.error("configuration error: %s", exc)
        return 1

    dirs = ensure_output_dirs(args.output)
    steps = [
        ("Classic epidemic models", run_classic_models),
        ("Real data modelling and verification", run_data_pipeline),
        ("Improved isolation SEIR model", run_isolation_pipeline),
        ("Spatial Brownian transmission", run_spatial_pipeline),
        ("Model evaluation and analysis", run_evaluation),
    ]
    sections = []
    failures = 0
    for title, step in steps:
        try:
            lines = step(cfg, dirs)
        except Exception as exc:  # noqa: BLE001 - keep other steps running
            failures += 1
            LOGGER.exception("step '%s' failed", title)
            lines = [f"ERROR: {type(exc).__name__}: {exc}"]
        sections.append((title, lines))

    write_analysis_summary(dirs["reports"] / "analysis_summary.txt", sections)
    LOGGER.info("analysis summary written to %s",
                dirs["reports"] / "analysis_summary.txt")
    if failures:
        LOGGER.warning("%d step(s) failed; see the analysis summary", failures)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
