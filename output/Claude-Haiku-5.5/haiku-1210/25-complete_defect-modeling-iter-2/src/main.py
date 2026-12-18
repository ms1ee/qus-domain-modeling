"""Main entry point: runs every model, the data pipeline, estimation, evaluation and reports.

Usage (from the project root):
    python src/main.py [--config CONFIG.json] [--skip-frames] [--log-level INFO]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import (CONFIG_DIR, FRAME_DIR, HUBEI_POPULATION, IMAGE_DIR,  # noqa: E402
                    ISOLATION_STRATEGIES, MAIN_ISOLATION_STRATEGY, PROCESSED_DATA_DIR,
                    RAW_DATA_FILE, REPORT_DIR, RESULTS_DIR, build_default_configuration,
                    ensure_output_directories, load_json_config, merge_config, save_json)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_models, latent_period_comparison,  # noqa: E402
                              sensitivity_analysis, write_latent_comparison,
                              write_model_comparison, write_sensitivity_outputs)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import estimate_seir, estimate_sir  # noqa: E402
from reporting import (write_analysis_summary, write_parameter_estimation,  # noqa: E402
                       write_seir_summary)
from validation import check_consistency  # noqa: E402
from visualization import (plot_isolation_comparison, plot_seir_result,  # noqa: E402
                           plot_si_result, plot_sir_result, plot_spatial_timeseries,
                           save_spatial_frames)

logger = logging.getLogger("epidemic")
SECTION = list[tuple[str, list[str]]]
SECTION_MODELS = ("si", "sir", "seir", "isolation_seir", "spatial")


def parse_args(argv=None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Infectious disease modelling pipeline")
    parser.add_argument("--config", type=str, default=None,
                        help="optional JSON file overriding default model parameters")
    parser.add_argument("--skip-frames", action="store_true",
                        help="do not write the spatial animation frames")
    parser.add_argument("--log-level", type=str, default="INFO",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    return parser.parse_args(argv)


def resolve_configs(path: str | None) -> dict:
    """Return the effective parameter sets: defaults overridden by an optional JSON file."""
    defaults = build_default_configuration()
    if path is None:
        return defaults
    overrides = load_json_config(path)
    resolved = dict(defaults)
    for section in SECTION_MODELS:
        section_overrides = overrides.get(section)
        if section_overrides is not None and not isinstance(section_overrides, dict):
            raise ValueError(f"configuration section '{section}' must be a JSON object")
        resolved[section] = merge_config(defaults[section], section_overrides)
    return resolved


def _peak(values: np.ndarray) -> tuple[float, int]:
    index = int(np.argmax(values))
    return float(values[index]), index


def _safe(name: str, sections: SECTION, func, *args, **kwargs):
    """Run one pipeline step; on expected errors log them, record them and continue."""
    try:
        return func(*args, **kwargs)
    except (ValueError, RuntimeError, OSError, FloatingPointError, KeyError) as exc:
        logger.error("%s failed: %s", name, exc)
        sections.append((name, [f"FAILED: {exc}"]))
        return None


def run_classic_models(configs: dict, sections: SECTION) -> dict:
    """SI, SIR and SEIR simulations with their figures."""
    outcome: dict = {}

    si = SIModel(configs["si"])
    si_result = si.run_simulation()
    plot_si_result(si_result, IMAGE_DIR / "SI_model_result.png")
    peak, peak_day = _peak(si_result["I"])
    sections.append(("SI model", [
        f"N = {si.N:.0f}, beta = {si.beta}, r = {si.r}, days = {si.days}",
        f"Final infectious = {si_result['I'][-1]:.2f}; peak = {peak:.2f} on day {peak_day}",
    ]))

    sir = SIRModel(configs["sir"])
    sir_result = sir.run_simulation()
    plot_sir_result(sir_result, IMAGE_DIR / "SIR_model_result.png")
    peak, peak_day = _peak(sir_result["I"])
    issues = check_consistency(sir_result, sir.N)
    sections.append(("SIR model", [
        f"N = {sir.N:.0f}, beta = {sir.beta}, gamma = {sir.gamma}, days = {sir.days}",
        f"Basic reproduction number R0 = beta/gamma = {sir.basic_reproduction_number():.4f}",
        f"Peak infectious = {peak:.2f} on day {peak_day}; final recovered = "
        f"{sir_result['R'][-1]:.2f}",
        "Consistency: " + ("OK" if not issues else "; ".join(issues)),
    ]))
    outcome["sir_result"] = sir_result

    seir_params = configs["seir"]
    seir = SEIRModel(seir_params)
    seir_result = seir.run_simulation()
    plot_seir_result(seir_result, IMAGE_DIR / "SEIR_model_result.png")
    write_seir_summary(PROCESSED_DATA_DIR / "seir_summary.txt", {
        "N": seir.N, "beta": seir.beta, "sigma": seir.sigma, "gamma": seir.gamma,
        "latent_infectiousness": seir.latent_infectiousness,
        "days": seir.days, "dt": seir.dt}, seir_result)
    peak, peak_day = _peak(seir_result["I"])
    sections.append(("SEIR model", [
        f"N = {seir.N:.0f}, beta = {seir.beta}, sigma = {seir.sigma}, gamma = {seir.gamma}",
        f"Basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"Peak infectious = {peak:.4f} on day {peak_day}",
    ]))
    return outcome


def run_data_pipeline(sections: SECTION) -> dict | None:
    """Load the Excel data, compute daily compartments and write the processed text files."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        sections.append(("Data preprocessing", [
            f"Raw data could not be loaded from {RAW_DATA_FILE}; data-based steps skipped."]))
        return None
    compartments = processor.compute_daily_compartments(population=HUBEI_POPULATION)
    processor.save_compartments(PROCESSED_DATA_DIR, compartments)
    body = [
        f"Records used: {len(processor.raw_data)} "
        f"({processor.raw_data['date'].min().date()} to {processor.raw_data['date'].max().date()})",
        f"Population used: {HUBEI_POPULATION}",
        "Columns mapped: " + ", ".join(f"{k} -> {v}" for k, v in
                                       processor.column_mapping.items()),
    ]
    body.extend(f"Issue: {issue}" for issue in processor.issues) if processor.issues else None
    sections.append(("Data preprocessing", body))
    return compartments


def run_parameter_estimation(compartments: dict, sections: SECTION) -> dict:
    """Fit SIR and SEIR models to the observed data."""
    i_obs = compartments["I"]
    r_obs = compartments["R"]
    sir_fit = estimate_sir(i_obs, r_obs, HUBEI_POPULATION)
    seir_fit = estimate_seir(i_obs, r_obs, HUBEI_POPULATION)
    estimates = {"SIR": sir_fit, "SEIR": seir_fit}
    write_parameter_estimation(RESULTS_DIR / "parameter_estimation.txt",
                               list(estimates.values()), HUBEI_POPULATION, i_obs.size)
    body = []
    for name, est in estimates.items():
        params = ", ".join(f"{k}={v:.5g}" for k, v in est.parameters.items())
        body.append(f"{name}: {params}; RMSE = {est.rmse:.2f}; converged = {est.converged}")
    sections.append(("Parameter estimation", body))
    return estimates


def run_model_comparison(compartments: dict, estimates: dict, sections: SECTION) -> None:
    """Compare prediction accuracy of the fitted models."""
    rows, conclusion = compare_models(compartments["I"], compartments["R"], estimates)
    write_model_comparison(rows, conclusion, RESULTS_DIR / "model_comparison.txt")
    body = [f"{row['model']}: MSE(total) = {row['mse_total']:.4g}, "
            f"MAE(total) = {row['mae_total']:.4g}" for row in rows]
    body.append(conclusion)
    sections.append(("Prediction accuracy and model comparison", body))


def run_latent_comparison(estimates: dict, compartments: dict, sections: SECTION) -> None:
    """Compare SEIR runs with and without transmission during the latent period."""
    seir_fit = estimates["SEIR"]
    params = {
        "N": HUBEI_POPULATION,
        "beta": seir_fit.parameters["beta"],
        "sigma": seir_fit.parameters["sigma"],
        "gamma": seir_fit.parameters["gamma"],
        "S0": None,
        "E0": 0,
        "I0": max(float(compartments["I"][0]), 1.0),
        "R0": float(compartments["R"][0]),
        "days": int(compartments["I"].size - 1),
        "dt": 1.0,
    }
    rows = latent_period_comparison(params, factor=0.5)
    write_latent_comparison(rows, RESULTS_DIR / "latent_period_comparison.txt")
    sections.append(("Latent-period infectiousness", [
        f"{row['scenario']}: peak infectious = {row['peak_infectious']:.2f}" for row in rows]))


def _cumulative_infections(res: dict) -> float:
    total = sum(res[k] for k in ("S", "E", "I", "Sq", "Eq", "H", "R"))
    return float((total - res["S"] - res["Sq"])[-1])


def run_isolation_study(configs: dict, sections: SECTION) -> None:
    """Seven-state isolation SEIR model with and without isolation measures."""
    full_cfg = configs["isolation_seir"]
    baseline_cfg = merge_config(full_cfg, {"q": 0.0, "alpha": 0.0, "lambda_val": 0.0})
    baseline = IsolationSEIRModel(baseline_cfg).run_simulation()
    isolated = IsolationSEIRModel(full_cfg).run_simulation()
    plot_isolation_comparison(baseline, isolated, IMAGE_DIR / "isolation_comparison.png")
    base_peak, base_day = _peak(baseline["I"])
    iso_peak, iso_day = _peak(isolated["I"])
    base_cum = _cumulative_infections(baseline)
    iso_cum = _cumulative_infections(isolated)
    reduction = (base_cum - iso_cum) / base_cum * 100.0 if base_cum > 0 else float("nan")
    sections.append(("Isolation mechanism (seven-state SEIR)", [
        f"Without isolation: peak I = {base_peak:.1f} (day {base_day}), "
        f"cumulative infected = {base_cum:.1f}",
        f"With isolation:    peak I = {iso_peak:.1f} (day {iso_day}), "
        f"cumulative infected = {iso_cum:.1f}",
        f"Reduction of cumulative infections: {reduction:.2f}%",
    ]))


def run_spatial_study(configs: dict, skip_frames: bool, sections: SECTION) -> None:
    """Spatial Brownian simulation for every isolation strategy."""
    summaries: list[str] = []
    main_result = None
    baseline_total = None
    for name, strategy in ISOLATION_STRATEGIES.items():
        cfg = merge_config(configs["spatial"], strategy)
        model = SpatialBrownianModel(cfg)
        res = model.run_simulation()
        peak, peak_day = _peak(res["I"])
        total_infected = float(model.num_individuals - res["S"][-1])
        if name == "no_isolation":
            baseline_total = total_infected
        reduction = ""
        if baseline_total:
            reduction = f", reduction vs no isolation = " \
                        f"{(baseline_total - total_infected) / baseline_total * 100:.2f}%"
        summaries.append(f"{name}: peak I = {peak:.1f} (day {peak_day}), "
                         f"total ever infected = {total_infected:.0f}{reduction}")
        if name == MAIN_ISOLATION_STRATEGY:
            main_result = res
    if main_result is None:
        raise RuntimeError(f"strategy {MAIN_ISOLATION_STRATEGY} missing")
    plot_spatial_timeseries(main_result, IMAGE_DIR / "spatial_brownian_timeseries.png")
    if not skip_frames:
        count = save_spatial_frames(main_result["snapshots"],
                                    configs["spatial"]["grid_size"], FRAME_DIR)
        summaries.append(f"{count} spatial frames written to {FRAME_DIR.name}/")
    sections.append(("Spatial Brownian transmission model", summaries))


def run_sensitivity(compartments: dict | None, estimates: dict | None,
                    sections: SECTION) -> None:
    """Sensitivity analysis of the SIR model around fitted (or default) parameters."""
    base = None
    if estimates is not None and compartments is not None:
        sir_fit = estimates["SIR"]
        base = {
            "N": HUBEI_POPULATION,
            "beta": sir_fit.parameters["beta"],
            "gamma": sir_fit.parameters["gamma"],
            "S0": None,
            "I0": max(float(compartments["I"][0]), 1.0),
            "R0": float(compartments["R"][0]),
            "days": 150,
            "dt": 1.0,
        }
    df = sensitivity_analysis(base)
    write_sensitivity_outputs(df, RESULTS_DIR / "sensitivity_analysis.csv",
                              RESULTS_DIR / "sensitivity_analysis_summary.txt")
    sections.append(("Sensitivity analysis", [
        "Base scenario: " + ("fitted SIR parameters" if base else "PRD default SIR parameters"),
        f"Rows written: {len(df)}",
    ]))


def main(argv=None) -> int:
    """Run the full pipeline and return a process exit code."""
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_directories()
    try:
        configs = resolve_configs(args.config)
    except (OSError, ValueError) as exc:
        logger.error("invalid configuration: %s", exc)
        return 1
    save_json(configs, CONFIG_DIR / "model_parameters.json")

    sections: SECTION = []
    _safe("Classic models", sections, run_classic_models, configs, sections)

    compartments = _safe("Data preprocessing", sections, run_data_pipeline, sections)
    estimates = None
    if compartments is not None:
        estimates = _safe("Parameter estimation", sections,
                          run_parameter_estimation, compartments, sections)
        if estimates is not None:
            _safe("Model comparison", sections,
                  run_model_comparison, compartments, estimates, sections)
            _safe("Latent-period comparison", sections,
                  run_latent_comparison, estimates, compartments, sections)

    _safe("Isolation SEIR model", sections, run_isolation_study, configs, sections)
    _safe("Spatial Brownian model", sections, run_spatial_study,
          configs, args.skip_frames, sections)
    _safe("Sensitivity analysis", sections, run_sensitivity,
          compartments, estimates, sections)

    write_analysis_summary(REPORT_DIR / "analysis_summary.txt", sections)
    logger.info("pipeline finished; outputs in %s", REPORT_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
