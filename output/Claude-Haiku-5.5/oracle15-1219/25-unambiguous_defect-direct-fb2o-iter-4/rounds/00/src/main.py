"""Command line entry point: runs all models, the real-data study and writes reports.

Usage::

    python src/main.py [--skip-spatial]

Each stage is isolated in its own try/except block so that a failure in one
module (for example a missing data file) is logged and does not stop the rest.
"""

import argparse
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import visualization  # noqa: E402
from data_management import (  # noqa: E402
    backup_file,
    check_result_consistency,
    save_json,
    validate_configuration,
    write_text_lines,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    run_latent_period_comparison,
    run_sensitivity,
    run_spatial_isolation_comparison,
    write_latent_period_comparison,
    write_model_comparison,
    write_sensitivity_csv,
    write_sensitivity_summary,
    write_spatial_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    estimate_all,
    write_parameter_estimation,
)

logger = logging.getLogger("main")


def configure_logging():
    """Send INFO-level messages with timestamps to the console."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def ensure_directories():
    """Create every output and data directory used by the program."""
    for directory in config.ALL_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)


def build_configuration():
    """Assemble the parameter sets that are saved to the JSON configuration file."""
    return {
        "SI": dict(config.SI_CONFIG),
        "SIR": dict(config.SIR_CONFIG),
        "SEIR": dict(config.SEIR_CONFIG),
        "ISOLATION": dict(config.ISOLATION_CONFIG),
        "SPATIAL": dict(config.SPATIAL_CONFIG),
        "HUBEI_POPULATION": config.HUBEI_POPULATION,
    }


def new_report():
    """Create an empty report container with ordered sections."""
    return {
        "fit": [],
        "estimation": [],
        "accuracy": [],
        "sensitivity": [],
        "conclusions": [],
        "isolation": [],
        "notes": [],
    }


def run_classic_models(report):
    """Run SI, SIR and SEIR simulations and produce their figures."""
    si_model = SIModel(config.SI_CONFIG)
    si_result = si_model.run_simulation()
    visualization.plot_si_result(si_result, config.IMAGES_DIR / "SI_model_result.png")
    report["fit"].append(
        f"SI: final infected = {si_result['I'][-1]:.2f} after {si_model.days} days"
    )

    sir_model = SIRModel(config.SIR_CONFIG)
    sir_result = sir_model.run_simulation()
    visualization.plot_sir_result(
        sir_result, config.IMAGES_DIR / "SIR_model_result.png", sir_model.R0_basic
    )
    peak = float(sir_result["I"].max())
    report["fit"].append(
        f"SIR: R0 = {sir_model.R0_basic:.3f}, peak infected = {peak:.2f}"
    )
    # Demonstrate graceful handling of unusual parameter values.
    for label, overrides in (("gamma=0", {"gamma": 0.0}), ("beta=-0.01", {"beta": -0.01})):
        try:
            SIRModel(dict(config.SIR_CONFIG, **overrides))
        except ValueError as exc:
            logger.warning("Unusual SIR parameter (%s) rejected: %s", label, exc)
            report["notes"].append(f"SIR parameter check ({label}): {exc}")

    seir_model = SEIRModel(config.SEIR_CONFIG)
    seir_result = seir_model.run_simulation()
    visualization.plot_seir_result(seir_result, config.IMAGES_DIR / "SEIR_model_result.png")
    seir_issues = check_result_consistency(seir_result, seir_model.N)
    summary_lines = [
        "SEIR model summary",
        "=" * 30,
        f"R0 (beta*r/gamma) = {seir_result['R0_basic']:.4f}",
        f"Peak infected = {seir_result['I'].max():.2f} "
        f"on day {int(seir_result['time'][seir_result['I'].argmax()])}",
        f"Final recovered = {seir_result['R'][-1]:.2f}",
        f"Final susceptible = {seir_result['S'][-1]:.2f}",
        f"Consistency issues: {', '.join(seir_issues) if seir_issues else 'none'}",
    ]
    write_text_lines(config.OUTPUT_DATA_DIR / "seir_summary.txt", summary_lines)
    report["fit"].append(
        f"SEIR: R0 = {seir_result['R0_basic']:.3f}, peak infected = {seir_result['I'].max():.2f}"
    )

    latent_rows = run_latent_period_comparison(config.SEIR_CONFIG)
    write_latent_period_comparison(latent_rows, config.RESULTS_DIR / "latent_period_comparison.txt")
    report["notes"].append(
        "Latent-period comparison written (kappa = 0 standard SEIR, kappa = 1 fully infectious)."
    )


def run_real_data_analysis(report):
    """Load the Hubei data, derive compartments, fit models and compare predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        logger.error("Real-data analysis skipped: %s could not be loaded", config.RAW_DATA_FILE)
        report["notes"].append(f"Real-data analysis skipped: {config.RAW_DATA_FILE} not loadable")
        return
    write_text_lines(config.OUTPUT_DATA_DIR / "column_match_log.txt", processor.get_match_log())
    if processor.integrity_issues:
        report["notes"].append(
            "Raw data integrity issues: " + "; ".join(processor.integrity_issues)
        )

    sigma = config.SEIR_CONFIG["sigma"]
    population = config.HUBEI_POPULATION
    series = processor.compute_compartments(population, sigma)
    processor.save_processed(series, [config.DATA_DIR, config.OUTPUT_DATA_DIR])

    fits = estimate_all(series, population, sigma)
    days = len(series["I"]) - 1
    write_parameter_estimation(
        fits, config.RESULTS_DIR / "parameter_estimation.txt", population, sigma, days
    )
    for name, fit in fits.items():
        if "error" in fit:
            report["estimation"].append(f"{name}: failed ({fit['error']})")
        else:
            report["estimation"].append(
                f"{name}: " + ", ".join(
                    f"{k}={fit[k]:.5g}" for k in ("beta", "gamma") if k in fit
                ) + f", RMSE={fit['rmse']:.5g}"
            )

    rows = compare_models(fits, series, population, sigma)
    write_model_comparison(rows, config.RESULTS_DIR / "model_comparison.txt", population, sigma)
    for row in rows:
        if "error" in row:
            report["accuracy"].append(f"{row['model']}: not evaluated ({row['error']})")
        else:
            report["accuracy"].append(
                f"{row['model']}: MSE={row['mse']:.4g}, MAE={row['mae']:.4g}"
            )
    valid = [row for row in rows if "error" not in row]
    if valid:
        best = min(valid, key=lambda item: item["mse"])
        report["conclusions"].append(f"Best predictive model on real data: {best['model']}")
    report["notes"].append(f"Real data days used: {days}")


def run_sensitivity_analysis(report):
    """Sensitivity of the SEIR peak and final size to its key parameters."""
    rows = run_sensitivity(config.SEIR_CONFIG)
    write_sensitivity_csv(rows, config.RESULTS_DIR / "sensitivity_analysis.csv")
    write_sensitivity_summary(rows, config.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    report["sensitivity"].append(f"{len(rows)} sensitivity cases evaluated")
    for name in ("beta", "sigma", "gamma", "r"):
        subset = [row for row in rows if row["parameter"] == name]
        if subset:
            low = min(subset, key=lambda r: r["factor"])
            high = max(subset, key=lambda r: r["factor"])
            report["sensitivity"].append(
                f"{name}: peak infected ranges {low['peak_infected']:.1f} - "
                f"{high['peak_infected']:.1f} over factors {low['factor']}-{high['factor']}"
            )


def run_isolation_analysis(report):
    """Compare the seven-state model with and without isolation (q = 0 baseline)."""
    isolated_model = IsolationSEIRModel(config.ISOLATION_CONFIG)
    isolated_model.solve_ode()
    baseline_model = IsolationSEIRModel(dict(config.ISOLATION_CONFIG, q=0.0))
    baseline_model.solve_ode()

    def collect(model):
        return {
            "time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
        }

    isolated = collect(isolated_model)
    baseline = collect(baseline_model)
    visualization.plot_isolation_comparison(
        baseline, isolated, config.IMAGES_DIR / "isolation_comparison.png"
    )
    issues = check_result_consistency(
        isolated, isolated_model.N, keys=("S", "E", "I", "Sq", "Eq", "H", "R")
    )
    report["isolation"].append(
        f"Peak infected without isolation = {baseline['I'].max():.2f}, "
        f"with isolation = {isolated['I'].max():.2f}"
    )
    report["isolation"].append(
        f"Final recovered without isolation = {baseline['R'][-1]:.2f}, "
        f"with isolation = {isolated['R'][-1]:.2f}"
    )
    if issues:
        report["notes"].append("Isolation model consistency issues: " + "; ".join(issues))


def run_spatial_analysis(report):
    """Spatial Brownian simulations with and without isolation, plus figures."""
    summary = run_spatial_isolation_comparison(config.SPATIAL_CONFIG)
    visualization.plot_spatial_frames(
        summary["frames"], config.FRAMES_DIR, config.SPATIAL_CONFIG["grid_size"]
    )
    visualization.plot_spatial_timeseries(
        summary["isolated_series"], config.IMAGES_DIR / "spatial_brownian_timeseries.png"
    )
    write_spatial_comparison(summary, config.RESULTS_DIR / "spatial_isolation_comparison.txt")
    without = summary["without_isolation"]
    with_iso = summary["with_isolation"]
    report["isolation"].append(
        f"Spatial model: total infected without isolation = {without['total_infected']:.0f}, "
        f"with isolation = {with_iso['total_infected']:.0f}"
    )
    issues = check_result_consistency(
        summary["isolated_series"], summary["population"]
    )
    if issues:
        report["notes"].append("Spatial model consistency issues: " + "; ".join(issues))


def write_analysis_summary(report):
    """Write the consolidated analysis report to output/reports."""
    lines = ["Analysis summary", "=" * 40, ""]
    sections = (
        ("Model fit assessment", "fit"),
        ("Parameter estimation results", "estimation"),
        ("Prediction accuracy analysis", "accuracy"),
        ("Sensitivity analysis results", "sensitivity"),
        ("Isolation and spatial analysis", "isolation"),
        ("Model comparison conclusions", "conclusions"),
        ("Notes and validation", "notes"),
    )
    for title, key in sections:
        lines.append(title)
        lines.append("-" * len(title))
        entries = report[key] or ["(no entries)"]
        lines.extend(f"  - {entry}" for entry in entries)
        lines.append("")
    return write_text_lines(config.REPORTS_DIR / "analysis_summary.txt", lines)


def main(argv=None):
    """Run the full pipeline. Returns the process exit code."""
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion epidemic study")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the (slower) spatial Brownian simulation")
    args = parser.parse_args(argv)

    configure_logging()
    ensure_directories()
    configuration = build_configuration()

    issues = validate_configuration(configuration)
    for issue in issues:
        logger.warning("Configuration issue: %s", issue)
    if config.CONFIG_FILE.exists():
        backup_file(config.CONFIG_FILE, config.BACKUP_DIR)
    save_json(configuration, config.CONFIG_FILE)

    report = new_report()
    stages = [
        ("classic models", lambda: run_classic_models(report)),
        ("real data analysis", lambda: run_real_data_analysis(report)),
        ("sensitivity analysis", lambda: run_sensitivity_analysis(report)),
        ("isolation SEIR model", lambda: run_isolation_analysis(report)),
    ]
    if not args.skip_spatial:
        stages.append(("spatial Brownian model", lambda: run_spatial_analysis(report)))

    failures = 0
    for name, stage in stages:
        try:
            logger.info("Running stage: %s", name)
            stage()
        except Exception as exc:  # keep the pipeline going; report the failure
            failures += 1
            logger.exception("Stage '%s' failed: %s", name, exc)
            report["notes"].append(f"Stage '{name}' failed: {exc}")

    write_analysis_summary(report)
    logger.info("Pipeline finished with %d failed stage(s)", failures)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
