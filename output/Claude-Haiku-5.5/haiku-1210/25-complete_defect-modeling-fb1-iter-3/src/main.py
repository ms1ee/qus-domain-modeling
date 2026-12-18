"""Main entry point: runs the models, data pipeline, evaluation and reporting.

Usage:
    python src/main.py [--config path/to/model_parameters.json] [--skip-spatial]
"""

import argparse
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import (CONFIG_FILE, IMAGES_DIR, PROCESSED_DATA_DIR,  # noqa: E402
                    RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR, SPATIAL_FRAMES_DIR,
                    ensure_output_directories, get_default_config, load_config,
                    save_config)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_latent_infectiousness,  # noqa: E402
                              evaluate_predictions, run_sensitivity_analysis,
                              summarize_sensitivity)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.isolation_strategy import PRESET_STRATEGIES  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (estimate_seir_parameters,  # noqa: E402
                                  estimate_si_parameters,
                                  estimate_sir_parameters)
from reporting import (write_analysis_summary, write_latent_comparison,  # noqa: E402
                       write_model_comparison, write_parameter_estimation,
                       write_seir_summary, write_sensitivity_summary,
                       write_spatial_comparison)
from validation import (check_result_consistency, check_parameters)  # noqa: E402
from visualization import (plot_isolation_comparison, plot_seir_model,  # noqa: E402
                           plot_si_model, plot_sir_model,
                           plot_spatial_timeseries, save_spatial_frame)

logger = logging.getLogger("epidemic_markov")


def _consistency_line(result, population, compartments, label):
    """Run a consistency check and return a report line."""
    check = check_result_consistency(result, population, compartments)
    if not check.passed:
        logger.warning("%s: %s", label, check.message)
    return f"Consistency check: {check.message}"


def run_si_stage(cfg, sections):
    """SI model simulation and figure."""
    model = SIModel(cfg["si"])
    result = model.run_simulation()
    plot_si_model(result, IMAGES_DIR / "SI_model_result.png")
    sections.append(("SI model", [
        f"Population N = {model.N:.0f}, days = {model.days}",
        f"Final susceptible = {result['S'][-1]:.2f}",
        f"Final infectious = {result['I'][-1]:.2f}",
        _consistency_line(result, model.N, ("S", "I"), "SI"),
    ]))


def run_sir_stage(cfg, sections):
    """SIR model simulation with phase diagram and time series figure."""
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    plot_sir_model(result, IMAGES_DIR / "SIR_model_result.png")
    r0 = model.basic_reproduction_number()
    sections.append(("SIR model", [
        f"beta = {model.beta}, gamma = {model.gamma}, days = {model.days}",
        f"Basic reproduction number R0 = beta/gamma = {r0:.4f}",
        f"Peak infectious = {np.max(result['I']):.2f} on day {int(np.argmax(result['I']))}",
        _consistency_line(result, model.N, ("S", "I", "R"), "SIR"),
    ]))


def run_seir_stage(cfg, sections):
    """SEIR model simulation, figure and summary file."""
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    plot_seir_model(result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(PROCESSED_DATA_DIR / "seir_summary.txt", result, model.N)
    sections.append(("SEIR model", [
        f"R0 = beta/gamma = {result['R0_basic']:.4f}",
        f"Final epidemic size = {model.N - result['S'][-1]:.2f}",
        _consistency_line(result, model.N, ("S", "E", "I", "R"), "SEIR"),
    ]))


def run_data_stage(cfg, sections, estimates_out):
    """Preprocess real data, estimate parameters and compare predictions."""
    data_cfg = cfg["data"]
    processor = DataProcessor(population=data_cfg["population"],
                              incubation_lag=data_cfg["incubation_lag_days"])
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.warning("raw data unavailable; skipping data-driven stages")
        sections.append(("Real data modelling", ["Raw data file could not be loaded."]))
        return
    daily = processor.compute_daily_states()
    processor.export_processed(daily, PROCESSED_DATA_DIR)
    population = processor.population
    e_obs = daily["E"].to_numpy(dtype=float)
    i_obs = daily["I"].to_numpy(dtype=float)
    r_obs = daily["R"].to_numpy(dtype=float)
    method = data_cfg["estimation_method"]

    results = [
        estimate_si_parameters(i_obs, population, method=method),
        estimate_sir_parameters(i_obs, r_obs, population, method=method),
        estimate_seir_parameters(e_obs, i_obs, r_obs, population, method=method),
    ]
    write_parameter_estimation(RESULTS_DIR / "parameter_estimation.txt", results,
                               processor.source_file)
    predictions = {res.model: res.predictions["I"] for res in results}
    metrics = evaluate_predictions(i_obs, predictions)
    write_model_comparison(RESULTS_DIR / "model_comparison.txt", metrics,
                           "active infectious cases (I) from the Hubei data")
    estimates_out.update({"results": results, "metrics": metrics})
    sections.append(("Real data modelling and parameter estimation", [
        f"Rows loaded: {len(daily)}; population N = {population:.0f}",
        *[f"{res.model}: " + ", ".join(f"{e.name}={e.fittedValue:.4g}"
                                       for e in res.estimates)
          + f" (RMSE of I = {res.rmse:.4g})" for res in results],
    ]))
    sections.append(("Prediction accuracy", [
        f"{m.model}: MSE = {m.mse:.4g}, MAE = {m.mae:.4g}" for m in metrics.values()
    ]))


def run_isolation_stage(cfg, sections):
    """Compare the seven-state isolation model with and without isolation."""
    isolated_cfg = dict(cfg["isolation_seir"])
    baseline_cfg = dict(isolated_cfg)
    baseline_cfg.update({"q": 0.0, "alpha": 0.0})  # no isolation measures
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(isolated_cfg)
    isolated.solve_ode()
    plot_isolation_comparison(
        {"time": baseline.time, "I": baseline.I, "E": baseline.E},
        {"time": isolated.time, "I": isolated.I, "E": isolated.E},
        IMAGES_DIR / "isolation_comparison.png")
    base_peak = float(np.max(baseline.I))
    iso_peak = float(np.max(isolated.I))
    base_size = float(baseline.N - baseline.S[-1])
    iso_size = float(isolated.N - isolated.S[-1])
    reduction = 100.0 * (base_size - iso_size) / base_size if base_size > 0 else 0.0
    sections.append(("Isolation mechanism SEIR model", [
        f"Peak infectious without isolation = {base_peak:.2f}",
        f"Peak infectious with isolation = {iso_peak:.2f}",
        f"Cumulative infections without isolation = {base_size:.2f}",
        f"Cumulative infections with isolation = {iso_size:.2f}",
        f"Reduction in cumulative infections = {reduction:.2f}%",
        _consistency_line({"S": isolated.S, "E": isolated.E, "I": isolated.I,
                           "Sq": isolated.Sq, "Eq": isolated.Eq, "H": isolated.H,
                           "R": isolated.R}, isolated.N,
                          ("S", "E", "I", "Sq", "Eq", "H", "R"), "isolation SEIR"),
    ]))


def run_spatial_stage(cfg, sections):
    """Spatial Brownian simulation, animation frames, and strategy comparison."""
    base = dict(cfg["spatial"])
    interval = max(1, int(base.get("frame_interval", 5)))
    SPATIAL_FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    def frame_callback(day, individuals):
        if day % interval == 0:
            save_spatial_frame(individuals, day, base["grid_size"],
                               SPATIAL_FRAMES_DIR / f"frame_{day}.png")

    model = SpatialBrownianModel(base)
    history = model.run_simulation(frame_callback=frame_callback)
    plot_spatial_timeseries(history, IMAGES_DIR / "spatial_brownian_timeseries.png")

    rows = []
    for strategy in PRESET_STRATEGIES:
        strategy_cfg = dict(base)
        strategy_cfg.update(strategy.to_spatial_config())
        run_model = SpatialBrownianModel(strategy_cfg)
        run = run_model.run_simulation()
        ever_infected = float(run_model.num_individuals - run["S"][-1])
        rows.append({"name": strategy.name, "final_infected": ever_infected,
                     "peak_infected": float(np.max(run["I"])),
                     "peak_day": int(np.argmax(run["I"]))})
    write_spatial_comparison(RESULTS_DIR / "spatial_isolation_comparison.txt", rows)
    no_iso = rows[0]["final_infected"]
    lines = [f"{row['name']}: ever infected = {row['final_infected']:.0f}, "
             f"peak infected = {row['peak_infected']:.0f} on day {row['peak_day']}"
             for row in rows]
    if no_iso > 0:
        best = min(rows, key=lambda row: row["final_infected"])
        lines.append(f"Strongest inhibition: {best['name']} "
                     f"({100.0 * (no_iso - best['final_infected']) / no_iso:.1f}% fewer "
                     f"infections than no isolation)")
    sections.append(("Brownian motion spatial model", [
        f"Grid {base['grid_size']} x {base['grid_size']}, "
        f"individuals = {base['num_individuals']}, sigma = {base['sigma']}, "
        f"beta = {base['beta']}, days = {base['days']}",
        f"Frames saved every {interval} day(s)",
        *lines,
    ]))


def run_evaluation_stage(cfg, sections):
    """Sensitivity analysis and latent-period infectiousness comparison."""
    sensitivity = run_sensitivity_analysis(cfg["sir"], cfg["seir"])
    sensitivity.to_csv(RESULTS_DIR / "sensitivity_analysis.csv", index=False)
    summary = summarize_sensitivity(sensitivity)
    write_sensitivity_summary(RESULTS_DIR / "sensitivity_analysis_summary.txt", summary)
    comparison = compare_latent_infectiousness(cfg["seir"], latent_factor=0.5)
    write_latent_comparison(RESULTS_DIR / "latent_period_comparison.txt", comparison)
    sections.append(("Sensitivity analysis", summary))
    diff_lines = [f"{label}: final epidemic size = {m['final_size']:.2f}"
                  for label, m in comparison.items()]
    sections.append(("Latent period infectiousness", diff_lines))


def _run_stage(name, func, *args):
    """Run one stage, logging failures so later stages can still run."""
    try:
        func(*args)
        logger.info("stage '%s' completed", name)
        return True
    except Exception:  # keep the pipeline running; report the failure
        logger.exception("stage '%s' failed", name)
        return False


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Markov chain epidemic model suite")
    parser.add_argument("--config", type=Path, default=CONFIG_FILE,
                        help="JSON configuration file (created with defaults if missing)")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulation")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the complete program. Returns a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = parse_args(argv)
    ensure_output_directories()
    try:
        if not args.config.exists():
            save_config(get_default_config(), args.config)
            logger.info("created default configuration at %s", args.config)
        cfg = load_config(args.config)
    except ValueError as exc:
        logger.error("configuration error: %s", exc)
        return 1

    for section, keys in (("si", ("beta", "r")), ("sir", ("beta", "gamma")),
                          ("seir", ("beta", "sigma", "gamma"))):
        check = check_parameters(cfg[section], positive=(), non_negative=keys)
        if not check.passed:
            logger.error("%s parameters invalid: %s", section, check.message)
            return 1

    sections = []
    estimates = {}
    failures = 0
    failures += not _run_stage("SI", run_si_stage, cfg, sections)
    failures += not _run_stage("SIR", run_sir_stage, cfg, sections)
    failures += not _run_stage("SEIR", run_seir_stage, cfg, sections)
    failures += not _run_stage("data", run_data_stage, cfg, sections, estimates)
    failures += not _run_stage("isolation", run_isolation_stage, cfg, sections)
    if not args.skip_spatial:
        failures += not _run_stage("spatial", run_spatial_stage, cfg, sections)
    failures += not _run_stage("evaluation", run_evaluation_stage, cfg, sections)

    if failures:
        sections.append(("Stage failures", [f"{failures} stage(s) failed; see log."]))
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("analysis summary written to %s", REPORTS_DIR / "analysis_summary.txt")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
