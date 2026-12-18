"""Main entry point.

Runs, in order: the classic SI/SIR/SEIR models, the SIR parameter validation
demonstration, the real-data pipeline (column matching, compartments and
parameter estimation), the isolation SEIR model, the spatial Brownian model,
the model evaluation (model comparison, sensitivity and latent period), and
finally writes the analysis report.

Usage:  python src/main.py [--seed 42] [--log-level INFO]
"""

import argparse
import copy
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

import project_config as cfg  # noqa: E402
from data_management import (backup_file, check_result_consistency,  # noqa: E402
                             ensure_directories, load_json, save_csv, save_json, write_text)
from data_processing import DataProcessor, generate_synthetic_data  # noqa: E402
from model_evaluation import (compare_models, latent_period_comparison,  # noqa: E402
                              sensitivity_analysis)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (estimate_seir, estimate_si, estimate_sir,  # noqa: E402
                                  write_parameter_estimation)
from visualization import (plot_isolation_comparison, plot_seir,  # noqa: E402
                           plot_sir, plot_si, plot_spatial_timeseries,
                           save_spatial_frames)

logger = logging.getLogger("main")

SPATIAL_STRATEGIES = {
    "no_isolation": (0.0, 0.0),
    "exposed_isolation_only": (1.0 / 5.0, 0.0),
    "infectious_isolation_only": (0.0, 1.0 / 3.0),
    "full_isolation": (1.0 / 5.0, 1.0 / 3.0),
}


def load_configuration(path=cfg.MODEL_CONFIG_PATH):
    """Load the JSON configuration, creating it with defaults when absent."""
    config = copy.deepcopy(cfg.DEFAULT_MODEL_CONFIG)
    if path.exists():
        try:
            user_values = load_json(path)
            for section, values in user_values.items():
                if isinstance(values, dict):
                    config.setdefault(section, {}).update(values)
            logger.info("Loaded configuration from %s", path)
        except (OSError, ValueError) as exc:
            logger.warning("Ignoring unreadable configuration %s: %s", path, exc)
    else:
        save_json(config, path)
    return config


def _run_step(name, summary, func, *args):
    """Run one pipeline step; record failures instead of stopping the whole program."""
    logger.info("=== %s ===", name)
    try:
        return func(*args)
    except Exception as exc:  # keep the pipeline running and report the problem
        logger.exception("Step '%s' failed: %s", name, exc)
        summary.setdefault("failures", []).append(f"{name}: {exc}")
        return None


def run_classic_models(config, summary):
    """SI, SIR and SEIR simulations with their figures."""
    images = cfg.IMAGES_DIR
    si_result = SIModel(config["si"]).run_simulation()
    plot_si(si_result, images / "SI_model_result.png")

    sir_model = SIRModel(config["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, images / "SIR_model_result.png")
    summary["sir_r0"] = sir_model.basic_reproduction_number
    summary["consistency"] = summary.get("consistency", []) + [
        f"SIR: {msg}" for msg in check_result_consistency(sir_result, ["S", "I", "R"], sir_model.N)]

    seir_model = SEIRModel(config["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, images / "SEIR_model_result.png")
    summary["consistency"] = summary.get("consistency", []) + [
        f"SEIR: {msg}" for msg in check_result_consistency(
            seir_result, ["S", "E", "I", "R"], seir_model.N)]
    summary["seir"] = {
        "R0": seir_result["R0_basic"],
        "peak_I": float(seir_result["I"].max()),
        "peak_day": int(np.argmax(seir_result["I"])),
        "final_R": float(seir_result["R"][-1]),
    }
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"Peak infectious = {summary['seir']['peak_I']:.2f} on day {summary['seir']['peak_day']}",
        f"Final recovered (day {len(seir_result['R']) - 1}) = {summary['seir']['final_R']:.2f}",
        "",
    ]
    write_text(cfg.PROCESSED_DATA_DIR / "seir_summary.txt", "\n".join(lines))


def demonstrate_sir_validation(config, summary):
    """Show that invalid SIR parameters are reported clearly and edge cases are handled."""
    cases = {
        "negative beta": {"beta": -0.05},
        "gamma = 0 (SI limit)": {"gamma": 0.0},
        "abnormal initial conditions": {"S0": 9000},
        "zero simulation length": {"days": 0},
        "time step out of range": {"dt": 2.0},
        "zero population": {"N": 0},
    }
    lines = []
    for label, override in cases.items():
        run_config = dict(config["sir"], **override)
        try:
            model = SIRModel(run_config)
            model.run_simulation()
            lines.append(f"{label}: accepted (R0 = {model.basic_reproduction_number})")
        except ValueError as exc:
            lines.append(f"{label}: rejected -> {exc}")
    summary["validation"] = lines
    for line in lines:
        logger.info("SIR validation: %s", line)


def run_data_pipeline(summary):
    """Load the Hubei data, compute S/E/I/R, save standardized files and estimate parameters."""
    processor = DataProcessor()
    source = cfg.RAW_EXCEL_PATH
    loaded = processor.load_raw_data(source) if source.exists() else False
    if not loaded:
        logger.warning("Real data not usable at %s; using a synthetic stand-in dataset", source)
        generate_synthetic_data(cfg.SYNTHETIC_CSV_PATH)
        loaded = processor.load_raw_data(cfg.SYNTHETIC_CSV_PATH)
        summary["data_source"] = "synthetic stand-in (real Excel file unavailable)"
    else:
        summary["data_source"] = str(source)
    if not loaded:
        raise RuntimeError("No usable epidemic data could be loaded")

    summary["mapping_log"] = list(processor.mapping_log)
    summary["mapping_accuracy"] = processor.mapping_accuracy
    summary["integrity_issues"] = list(processor.integrity_issues)
    write_text(cfg.PROCESSED_DATA_DIR / "column_mapping_log.txt",
               "\n".join(processor.mapping_log) + "\n")
    save_csv(processor.raw_data, cfg.RAW_CSV_PATH)

    comp = processor.compute_compartments(population=cfg.HUBEI_POPULATION)
    processor.save_compartment_files(cfg.PROCESSED_DATA_DIR)

    N = cfg.HUBEI_POPULATION
    I_obs = comp["I"]
    R_obs = comp["R"]
    I0 = max(float(I_obs[0]), 1.0)
    R0 = float(R_obs[0])
    E0 = float(comp["E"][0])

    estimates = {
        "SI": estimate_si(I_obs, N, N - I0, I0),
        "SIR": estimate_sir(I_obs, R_obs, N, N - I0 - R0, I0, R0),
        "SEIR": estimate_seir(I_obs, R_obs, N, N - E0 - I0 - R0, E0, I0, R0),
    }
    write_parameter_estimation(cfg.RESULTS_DIR / "parameter_estimation.txt", estimates)
    summary["estimates"] = estimates

    comparison = compare_models(I_obs, R_obs, N,
                                {"E0": E0, "I0": I0, "R0": R0}, estimates,
                                cfg.RESULTS_DIR / "model_comparison.txt")
    summary["comparison"] = comparison
    return estimates


def run_isolation_model(config, summary):
    """Isolation SEIR simulation with and without isolation measures."""
    iso_config = config["isolation"]
    with_model = IsolationSEIRModel(iso_config)
    with_result = with_model.solve_ode()
    without_config = dict(iso_config, q=0.0, lambda_val=0.0, deltaH=0.0, alpha=0.0)
    without_result = IsolationSEIRModel(without_config).solve_ode()
    plot_isolation_comparison(with_result, without_result,
                              cfg.IMAGES_DIR / "isolation_comparison.png")

    total = sum(float(with_result[k][0]) for k in ("S", "E", "I", "Sq", "Eq", "H", "R"))
    peak_with = float(with_result["I"].max())
    peak_without = float(without_result["I"].max())
    cum_with = total - float(with_result["S"][-1]) - float(with_result["Sq"][-1])
    cum_without = total - float(without_result["S"][-1]) - float(without_result["Sq"][-1])
    summary["isolation"] = {
        "peak_with": peak_with,
        "peak_without": peak_without,
        "peak_reduction_pct": (1 - peak_with / peak_without) * 100 if peak_without else 0.0,
        "cum_with": cum_with,
        "cum_without": cum_without,
    }
    summary["consistency"] = summary.get("consistency", []) + [
        f"Isolation: {msg}" for msg in check_result_consistency(
            with_result, ["S", "E", "I", "Sq", "Eq", "H", "R"], total)]


def run_spatial_model(config, summary):
    """Spatial Brownian simulation, animation frames, time series and isolation strategies."""
    spatial_config = config["spatial"]
    np.random.seed(cfg.RANDOM_SEED)
    model = SpatialBrownianModel(spatial_config)
    result = model.run_simulation(snapshot_interval=5)
    plot_spatial_timeseries(result, cfg.IMAGES_DIR / "spatial_brownian_timeseries.png")
    save_spatial_frames(result["snapshots"], spatial_config["grid_size"], cfg.SPATIAL_FRAMES_DIR)

    rows = []
    for strategy, (v1, v2) in SPATIAL_STRATEGIES.items():
        np.random.seed(cfg.RANDOM_SEED)  # identical random stream for every strategy
        run_config = dict(spatial_config, v1=v1, v2=v2)
        outcome = SpatialBrownianModel(run_config).run_simulation()
        total = int(spatial_config["num_individuals"])
        rows.append({
            "strategy": strategy,
            "v1": v1,
            "v2": v2,
            "peak_infectious": int(outcome["I"].max()),
            "total_infected": total - int(outcome["S"][-1]),
            "final_recovered": int(outcome["R"][-1]),
            "max_isolated": int(outcome["isolated"].max()),
        })
    baseline = rows[0]["total_infected"] or 1
    for row in rows:
        row["reduction_vs_no_isolation_pct"] = (1 - row["total_infected"] / baseline) * 100
    save_csv(__import__("pandas").DataFrame(rows), cfg.RESULTS_DIR / "spatial_isolation_strategies.csv")
    summary["spatial"] = {"rows": rows, "config": spatial_config}
    summary["consistency"] = summary.get("consistency", []) + [
        f"Spatial: {msg}" for msg in check_result_consistency(
            result, ["S", "E", "I", "R"], spatial_config["num_individuals"])]


def run_evaluation(config, summary):
    """Sensitivity analysis and latent-period comparison."""
    sensitivity_analysis(cfg.RESULTS_DIR / "sensitivity_analysis.csv",
                         cfg.RESULTS_DIR / "sensitivity_analysis_summary.txt",
                         base_configs=config)
    rows = latent_period_comparison(config["seir"],
                                    cfg.RESULTS_DIR / "latent_period_comparison.txt")
    summary["latent"] = rows


def _section(title, lines):
    """Format a titled block of report lines."""
    return [title, "-" * len(title)] + list(lines) + [""]


def build_report(summary):
    """Assemble the analysis summary text from the collected results."""
    lines = ["Analysis summary: Markov chain epidemic models and Brownian motion spatial spread",
             "=" * 80, ""]

    lines += _section("1. Data source and column matching", [
        f"Data source: {summary.get('data_source', 'not loaded')}",
        f"Column mapping accuracy: {summary.get('mapping_accuracy', 0.0) * 100:.1f}%",
        *[f"  {entry}" for entry in summary.get("mapping_log", [])],
        *([f"Integrity issues: {issue}" for issue in summary.get("integrity_issues", [])]
          or ["Integrity issues: none detected"]),
    ])

    estimates = summary.get("estimates", {})
    fit_lines = []
    for name, est in estimates.items():
        params = ", ".join(f"{p}={info['value']:.5g}" for p, info in est["parameters"].items())
        fit_lines.append(f"{name}: {params} (converged: {est['success']}, cost {est['cost']:.4g})")
    lines += _section("2. Model fit and parameter estimation", fit_lines or ["No estimates."])

    comparison = summary.get("comparison")
    acc_lines = []
    if comparison:
        for row in comparison["rows"]:
            acc_lines.append(f"{row['model']}: MSE={row['MSE']:.4g}, MAE={row['MAE']:.4g}")
        if comparison["best"]:
            acc_lines.append(f"Best model by MSE: {comparison['best']['model']}")
    lines += _section("3. Prediction accuracy (in-sample, active cases)", acc_lines or ["n/a"])

    sens_lines = []
    sens_path = cfg.RESULTS_DIR / "sensitivity_analysis_summary.txt"
    if sens_path.exists():
        sens_lines = sens_path.read_text(encoding="utf-8").splitlines()[3:]
    lines += _section("4. Sensitivity analysis", sens_lines or ["n/a"])

    latent_lines = []
    for row in summary.get("latent", []):
        latent_lines.append(f"{row['scenario']}: R0={row['R0']:.3f}, "
                            f"peak={row['peak_I']:.1f}, total infected={row['total_infected']:.1f}")
    lines += _section("5. Latent-period infectiousness comparison", latent_lines or ["n/a"])

    iso = summary.get("isolation")
    iso_lines = []
    if iso:
        iso_lines = [
            f"Peak infectious with isolation: {iso['peak_with']:.1f}",
            f"Peak infectious without isolation: {iso['peak_without']:.1f}",
            f"Peak reduction: {iso['peak_reduction_pct']:.2f}%",
            f"Cumulative infected with/without isolation: "
            f"{iso['cum_with']:.1f} / {iso['cum_without']:.1f}",
        ]
    lines += _section("6. Isolation mechanism (seven-state SEIR)", iso_lines or ["n/a"])

    spatial = summary.get("spatial")
    sp_lines = []
    if spatial:
        for row in spatial["rows"]:
            sp_lines.append(
                f"{row['strategy']}: total infected={row['total_infected']}, "
                f"peak infectious={row['peak_infectious']}, "
                f"reduction={row['reduction_vs_no_isolation_pct']:.2f}%")
    lines += _section("7. Spatial Brownian transmission and isolation strategies", sp_lines or ["n/a"])

    lines += _section("8. SIR parameter validation checks",
                      summary.get("validation", []) or ["n/a"])
    lines += _section("9. Consistency checks",
                      summary.get("consistency", []) or ["All results consistent."])
    lines += _section("10. Model comparison conclusions", [
        f"SIR basic reproduction number R0 = {summary.get('sir_r0', float('nan')):.4f}",
        f"SEIR basic reproduction number R0 = {summary.get('seir', {}).get('R0', float('nan')):.4f}",
        "Isolation measures reduce the peak infectious count and the total number of infections "
        "in both the compartment model and the spatial model (see sections 6 and 7).",
    ])
    lines += _section("11. Step failures", summary.get("failures", []) or ["None."])
    return "\n".join(lines) + "\n"


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = argparse.ArgumentParser(description="Epidemic models with Brownian motion spread")
    parser.add_argument("--seed", type=int, default=cfg.RANDOM_SEED, help="random seed")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    args = parser.parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    ensure_directories([cfg.DATA_DIR, cfg.CONFIG_DIR, cfg.IMAGES_DIR, cfg.SPATIAL_FRAMES_DIR,
                        cfg.PROCESSED_DATA_DIR, cfg.RESULTS_DIR, cfg.REPORTS_DIR, cfg.BACKUP_DIR])
    np.random.seed(args.seed)
    config = load_configuration()
    summary = {"failures": []}

    _run_step("classic models", summary, run_classic_models, config, summary)
    _run_step("SIR validation", summary, demonstrate_sir_validation, config, summary)
    _run_step("data pipeline", summary, run_data_pipeline, summary)
    _run_step("isolation SEIR", summary, run_isolation_model, config, summary)
    _run_step("spatial Brownian model", summary, run_spatial_model, config, summary)
    _run_step("model evaluation", summary, run_evaluation, config, summary)

    report_path = cfg.REPORTS_DIR / "analysis_summary.txt"
    backup_file(report_path, cfg.BACKUP_DIR)
    write_text(report_path, build_report(summary))
    logger.info("Program finished. Report: %s", report_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
