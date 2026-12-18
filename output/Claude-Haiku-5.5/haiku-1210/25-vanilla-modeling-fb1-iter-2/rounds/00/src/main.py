"""Main entry point.

Usage (from the project root):
    python src/main.py [--config overrides.json] [--seed 42] [--raw-data data/epidemic_data.xlsx]
                       [--skip-spatial]

The optional JSON configuration may contain the sections "SI", "SIR", "SEIR", "ISO" and
"SPATIAL", each a dictionary of parameter overrides for the corresponding model.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np

from config import (
    DATA_DIR,
    DATA_TRAIN_FRACTION,
    FRAMES_DIR,
    HUBEI_POPULATION,
    IMAGES_DIR,
    LOG_FILE_NAME,
    PROCESSED_DATA_DIR,
    RANDOM_SEED,
    RAW_DATA_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_output_dirs,
    load_json_config,
    save_json_config,
)
from data_processing import DataProcessor
from model_evaluation import (
    epidemic_metrics,
    evaluate_model_predictions,
    run_latent_period_comparison,
    run_sensitivity_analysis,
)
from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULTS, IsolationSEIRModel
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS, SEIRModel
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS, SIModel
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS, SIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS, SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
import visualization as viz
from report import write_analysis_summary, write_key_value_file, write_lines

logger = logging.getLogger("epidemic")

SIR_EDGE_CASES = [
    ("gamma = 0", {"gamma": 0}),
    ("negative beta", {"beta": -0.05}),
    ("negative gamma", {"gamma": -0.1}),
    ("zero days", {"days": 0}),
    ("negative population", {"N": -10}),
    ("initial conditions exceed N", {"S0": 9000}),
    ("time step larger than 1", {"dt": 5}),
]


def setup_logging(log_path):
    """Log to the console and to a run log file."""
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    file_handler = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(console)
    root.addHandler(file_handler)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--config", help="JSON file with parameter overrides")
    parser.add_argument("--seed", type=int, default=None, help="random seed (default 42)")
    parser.add_argument("--raw-data", default=str(RAW_DATA_PATH), help="Excel data file")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial simulation")
    return parser.parse_args(argv)


def build_configs(overrides):
    """Combine module defaults with the user's JSON overrides for each model section."""
    def section(key, defaults):
        extra = overrides.get(key, {})
        if not isinstance(extra, dict):
            raise ValueError(f"configuration section '{key}' must be a JSON object")
        merged = dict(defaults)
        merged.update(extra)
        return merged

    return {
        "SI": section("SI", SI_DEFAULTS),
        "SIR": section("SIR", SIR_DEFAULTS),
        "SEIR": section("SEIR", SEIR_DEFAULTS),
        "ISO": section("ISO", ISO_DEFAULTS),
        "SPATIAL": section("SPATIAL", SPATIAL_DEFAULTS),
    }


def _safe(name, status, func, *args, **kwargs):
    """Run one pipeline step; failures are logged and recorded instead of aborting the run."""
    try:
        result = func(*args, **kwargs)
        status[name] = "OK" if result is not None else "SKIPPED"
        return result
    except Exception as exc:  # the program must not crash because one step fails
        logger.exception("step '%s' failed", name)
        status[name] = f"FAILED: {exc}"
        return None


def run_si(cfg):
    model = SIModel(cfg)
    result = model.run_simulation()
    viz.plot_si(result, IMAGES_DIR / "SI_model_result.png")
    logger.info("SI model: final infected = %.2f", result["I"][-1])
    return {"result": result, "population": model.N}


def run_sir(cfg):
    model = SIRModel(cfg)
    result = model.run_simulation()
    viz.plot_sir(result, IMAGES_DIR / "SIR_model_result.png")
    r0 = model.basic_reproduction_number
    logger.info("SIR model: R0 = %.3f, peak infected = %.2f", r0, result["I"].max())
    return {"result": result, "R0": r0, "population": model.N}


def run_sir_edge_cases(cfg):
    """Feed invalid SIR parameters to the validator and record the error messages."""
    lines = ["SIR parameter edge cases (each should be rejected with a clear message)"]
    for label, override in SIR_EDGE_CASES:
        case_cfg = dict(cfg)
        case_cfg.update(override)
        try:
            SIRModel(case_cfg)
            message = "accepted (unexpected)"
        except ValueError as exc:
            message = f"rejected: {exc}"
        lines.append(f"- {label}: {message}")
        logger.info("edge case %s -> %s", label, message)
    write_lines(REPORTS_DIR / "sir_edge_case_log.txt", lines)
    return lines


def run_seir(cfg):
    model = SEIRModel(cfg)
    result = model.run_simulation()
    viz.plot_seir(result, IMAGES_DIR / "SEIR_model_result.png")
    metrics = epidemic_metrics(result, model.N)
    write_key_value_file(
        PROCESSED_DATA_DIR / "seir_summary.txt",
        "SEIR model summary",
        [
            ("population N", model.N),
            ("R0 (basic)", f"{result['R0_basic']:.4f}"),
            ("peak infected", f"{metrics['peak_infected']:.2f}"),
            ("peak day", f"{metrics['peak_day']:.1f}"),
            ("final epidemic size", f"{metrics['final_size']:.2f}"),
            ("final recovered", f"{result['R'][-1]:.2f}"),
        ],
    )
    return {"result": result, "metrics": metrics, "R0": result["R0_basic"], "population": model.N}


def run_data_analysis(raw_path, estimator):
    """Load the Hubei data, export standard files, estimate parameters and evaluate models."""
    processor = DataProcessor()
    if not processor.load_raw_data(raw_path):
        logger.warning("real-data modules skipped: could not load %s", raw_path)
        processor.write_match_log(REPORTS_DIR / "column_matching_log.txt")
        return None
    processor.write_match_log(REPORTS_DIR / "column_matching_log.txt")
    files = processor.export_standard_files(PROCESSED_DATA_DIR, HUBEI_POPULATION)
    observed = processor.observed_series(HUBEI_POPULATION)
    estimates = estimator.fit_all(observed, HUBEI_POPULATION)
    write_estimation_report(RESULTS_DIR / "parameter_estimation.txt", estimates, estimator,
                            len(observed["I"]), HUBEI_POPULATION)
    comparison = evaluate_model_predictions(observed, HUBEI_POPULATION, estimator,
                                            RESULTS_DIR / "model_comparison.txt",
                                            DATA_TRAIN_FRACTION)
    return {
        "processor": processor,
        "files": files,
        "estimates": estimates,
        "comparison": comparison,
        "n_days": len(observed["I"]),
    }


def run_isolation(cfg):
    with_model = IsolationSEIRModel(cfg)
    with_result = with_model.solve_ode()
    no_cfg = dict(cfg)
    no_cfg.update({"q": 0.0, "alpha": 0.0, "lambda_val": 0.0})
    without_model = IsolationSEIRModel(no_cfg)
    without_result = without_model.solve_ode()
    viz.plot_isolation_comparison(with_result, without_result, IMAGES_DIR / "isolation_comparison.png")
    logger.info("isolation: peak I with = %.1f, without = %.1f",
                with_result["I"].max(), without_result["I"].max())
    return {"with": with_result, "without": without_result, "population": with_model.N}


def run_spatial(cfg):
    strategies = {
        "no isolation": (0.0, 0.0),
        "exposed isolation only": (SPATIAL_DEFAULTS["v1"], 0.0),
        "infectious isolation only": (0.0, SPATIAL_DEFAULTS["v2"]),
        "full isolation": (SPATIAL_DEFAULTS["v1"], SPATIAL_DEFAULTS["v2"]),
    }
    results = {}
    for label, (v1, v2) in strategies.items():
        strategy_cfg = dict(cfg)
        strategy_cfg.update({"v1": v1, "v2": v2})
        model = SpatialBrownianModel(strategy_cfg)
        record = label == "full isolation"
        results[label] = model.run_simulation(record_snapshots=record)
        if record:
            full_model_snapshots = results[label]["snapshots"]
            grid_size = model.grid_size
    population = int(cfg["num_individuals"])
    viz.plot_spatial_timeseries({k: v for k, v in results.items()},
                                IMAGES_DIR / "spatial_brownian_timeseries.png", population)
    for index, snapshot in enumerate(full_model_snapshots):
        viz.save_spatial_frame(snapshot, grid_size, FRAMES_DIR / f"frame_{index}.png")
    logger.info("spatial: wrote %d frames", len(full_model_snapshots))
    return {"results": results, "population": population}


def _fmt_list(pairs):
    return [f"{k}: {v}" for k, v in pairs]


def build_sections(status, si, sir, seir, edge, data, sensitivity, latent, iso, spatial):
    """Assemble the sections of the analysis summary."""
    sections = []

    classic = []
    if si:
        classic.append(f"SI: final infected at day {len(si['result']['I']) - 1} = "
                       f"{si['result']['I'][-1]:.2f} of N = {si['population']}")
    if sir:
        classic.append(f"SIR: R0 = beta/gamma = {sir['R0']:.3f}; peak infected = "
                       f"{sir['result']['I'].max():.2f}")
    if seir:
        classic.append(f"SEIR: R0 = {seir['R0']:.3f}; peak infected = {seir['metrics']['peak_infected']:.2f} "
                       f"on day {seir['metrics']['peak_day']:.1f}")
    if edge:
        classic.extend(edge)
    sections.append(("Classic model results", classic))

    data_lines = []
    if data:
        dp = data["processor"]
        data_lines.append(f"Column mapping accuracy: {dp.mapping_accuracy:.1%}")
        data_lines.append(f"Daily records used: {data['n_days']}")
        data_lines.append(f"Standard files: {', '.join(Path(p).name for p in data['files'].values())}")
        if dp.integrity_issues:
            data_lines.extend(f"Integrity note: {issue}" for issue in dp.integrity_issues)
    else:
        data_lines.append("Real-data analysis skipped: data file missing or unmatched columns.")
    sections.append(("Data preprocessing", data_lines))

    est_lines = []
    fit_lines = []
    if data:
        for name, est in data["estimates"].items():
            params = ", ".join(f"{k} = {v:.5g}" for k, v in est.fitted_parameters.items())
            est_lines.append(f"{name}: {params}; R0 = "
                             f"{est.basic_reproduction_number:.3f}" if est.basic_reproduction_number
                             else f"{name}: {params}")
            fit_lines.append(f"{name}: RMSE on infectious series = {est.estimation_error:.2f} "
                             f"(converged: {est.success})")
    sections.append(("Parameter estimation", est_lines))
    sections.append(("Model fit assessment", fit_lines))

    pred_lines = []
    best_line = []
    if data and data["comparison"]:
        for row in data["comparison"]:
            pred_lines.append(f"{row['model']}: train MSE = {row['train_mse']:.2f}, "
                              f"test MSE = {row['test_mse']:.2f}, test MAE = {row['test_mae']:.2f}")
        best = min(data["comparison"], key=lambda r: r["test_mse"])
        best_line.append(f"Best out-of-sample model: {best['model']} (test MSE {best['test_mse']:.2f})")
    sections.append(("Prediction accuracy", pred_lines))
    sections.append(("Model comparison conclusions", best_line))

    sens_lines = []
    if sensitivity:
        ranked = sorted(sensitivity.items(),
                        key=lambda item: -abs(item[1]["peak_infected"])
                        if item[1]["peak_infected"] == item[1]["peak_infected"] else 0.0)
        for key, values in ranked[:6]:
            sens_lines.append(f"{key}: peak-infected elasticity = {values['peak_infected']:.3f}")
    sections.append(("Sensitivity analysis", sens_lines))

    latent_lines = []
    if latent:
        latent_lines.append(f"Peak infected with latent infectiousness = {latent['peak_infected_with']:.2f}")
        latent_lines.append(f"Peak infected without latent infectiousness = {latent['peak_infected_without']:.2f}")
    sections.append(("Latent period comparison", latent_lines))

    iso_lines = []
    if iso:
        peak_with = iso["with"]["I"].max()
        peak_without = iso["without"]["I"].max()
        reduction = 100.0 * (1.0 - peak_with / peak_without) if peak_without else float("nan")
        iso_lines.append(f"Peak infectious with isolation = {peak_with:.1f}; without = {peak_without:.1f}")
        iso_lines.append(f"Peak reduction due to isolation = {reduction:.2f}%")
    sections.append(("Isolation mechanism effect", iso_lines))

    spatial_lines = []
    if spatial:
        for label, res in spatial["results"].items():
            final_size = spatial["population"] - res["S"][-1]
            spatial_lines.append(f"{label}: peak infectious = {res['I'].max():.0f}, "
                                 f"final size = {final_size:.0f}")
    sections.append(("Spatial transmission with Brownian motion", spatial_lines))

    sections.append(("Pipeline status", [f"{k}: {v}" for k, v in status.items()]))
    return sections


def main(argv=None):
    args = parse_args(argv)
    ensure_output_dirs()
    setup_logging(REPORTS_DIR / LOG_FILE_NAME)
    logger.info("epidemic modelling pipeline started")

    overrides = load_json_config(args.config) if args.config else {}
    seed = args.seed if args.seed is not None else RANDOM_SEED
    np.random.seed(seed)
    configs = build_configs(overrides)
    configs["SPATIAL"]["seed"] = seed

    estimator = ParameterEstimator(**overrides.get("ESTIMATION", {})) \
        if isinstance(overrides.get("ESTIMATION", {}), dict) else ParameterEstimator()

    status = {}
    si = _safe("SI model", status, run_si, configs["SI"])
    sir = _safe("SIR model", status, run_sir, configs["SIR"])
    seir = _safe("SEIR model", status, run_seir, configs["SEIR"])
    edge = _safe("SIR edge cases", status, run_sir_edge_cases, configs["SIR"])
    data = _safe("real-data analysis", status, run_data_analysis, args.raw_data, estimator)
    sensitivity = _safe("sensitivity analysis", status, run_sensitivity_analysis,
                        RESULTS_DIR / "sensitivity_analysis.csv",
                        RESULTS_DIR / "sensitivity_analysis_summary.txt")
    latent = _safe("latent period comparison", status, run_latent_period_comparison,
                   RESULTS_DIR / "latent_period_comparison.txt")
    iso = _safe("isolation model", status, run_isolation, configs["ISO"])
    spatial = None
    if args.skip_spatial:
        status["spatial model"] = "SKIPPED (--skip-spatial)"
    else:
        spatial = _safe("spatial model", status, run_spatial, configs["SPATIAL"])

    sections = build_sections(status, si, sir, seir, edge, data, sensitivity, latent, iso, spatial)
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    save_json_config(REPORTS_DIR / "model_config.json", {
        "seed": seed,
        "data_file": str(args.raw_data),
        "SI": configs["SI"],
        "SIR": configs["SIR"],
        "SEIR": configs["SEIR"],
        "ISO": configs["ISO"],
        "SPATIAL": configs["SPATIAL"],
    })
    logger.info("pipeline finished; outputs written under %s", Path(IMAGES_DIR).parent)
    failures = [name for name, state in status.items() if state.startswith("FAILED")]
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
