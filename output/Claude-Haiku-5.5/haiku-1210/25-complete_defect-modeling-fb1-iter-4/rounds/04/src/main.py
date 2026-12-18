"""Program entry point.

Runs the classic SI, SIR and SEIR models, the real-data preprocessing and
parameter estimation, the isolation SEIR model, the spatial Brownian motion
model, the evaluation modules, and writes every output file of PRD section 5.5.

Usage (from any directory):
    python src/main.py [--config path/to/overrides.json]

The optional JSON file may contain the keys "si", "sir", "seir", "isolation"
and "spatial", each holding parameter overrides for that model.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

import config as app_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_latent_infectiousness,
    evaluate_predictions,
    run_sensitivity_analysis,
    write_latent_period_comparison,
    write_model_comparison,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from models.base import merge_config  # noqa: E402
from models.isolation_seir_model import (  # noqa: E402
    DEFAULT_CONFIG as ISOLATION_DEFAULTS,
    IsolationSEIRModel,
    no_isolation_config,
)
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import (  # noqa: E402
    DEFAULT_CONFIG as SPATIAL_DEFAULTS,
    SpatialBrownianModel,
)
from parameter_estimation import ParameterEstimation  # noqa: E402
from report import write_analysis_summary  # noqa: E402
from validation import (  # noqa: E402
    all_passed,
    check_dataset_integrity,
    check_result_consistency,
    format_validation_results,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_timeseries,
    save_spatial_frames,
)

LOGGER = logging.getLogger("epidemic")
FRAME_INTERVAL = 5
SPATIAL_POPULATION_NOTE = "2500 individuals on a 50 x 50 grid"


def setup_logging() -> None:
    """Configure console logging."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Infectious disease models and analysis.")
    parser.add_argument(
        "--config", default=None,
        help="optional JSON file with parameter overrides per model",
    )
    return parser.parse_args(argv)


def build_model_configs(overrides: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Merge PRD defaults with optional user overrides for every model.

    Raises:
        ValueError: if an override section is not a JSON object.
    """
    sections = {
        "si": SI_DEFAULTS,
        "sir": SIR_DEFAULTS,
        "seir": SEIR_DEFAULTS,
        "isolation": ISOLATION_DEFAULTS,
        "spatial": SPATIAL_DEFAULTS,
    }
    configs: Dict[str, Dict[str, Any]] = {}
    for key, defaults in sections.items():
        override = overrides.get(key)
        if override is not None and not isinstance(override, dict):
            raise ValueError(f"configuration section '{key}' must be a JSON object")
        configs[key] = merge_config(defaults, override)
    return configs


def write_text(path: Path, lines: Sequence[str]) -> Path:
    """Write lines to a text file.

    Raises:
        OSError: if the file cannot be written.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path


def run_classic_models(cfgs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Run SI, SIR and SEIR models and save their figures."""
    si_result = SIModel(cfgs["si"]).run_simulation()
    plot_si_model(si_result, app_config.IMAGES_DIR / "SI_model_result.png")

    sir_model = SIRModel(cfgs["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, app_config.IMAGES_DIR / "SIR_model_result.png")
    LOGGER.info("SIR basic reproduction number R0 = %.4f", sir_model.basic_reproduction_number)

    seir_model = SEIRModel(cfgs["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, app_config.IMAGES_DIR / "SEIR_model_result.png")
    checks = check_result_consistency(seir_result, seir_model.N)
    summary = [
        f"N = {seir_model.N}",
        f"R0_basic (beta/gamma) = {seir_result['R0_basic']:.6g}",
        f"peak infectious I = {np.max(seir_result['I']):.6g} "
        f"on day {int(seir_result['time'][int(np.argmax(seir_result['I']))])}",
        f"final susceptible S = {seir_result['S'][-1]:.6g}",
        f"final recovered R = {seir_result['R'][-1]:.6g}",
        "Consistency checks:",
    ]
    summary.extend("  " + line for line in format_validation_results(checks))
    write_text(app_config.PROCESSED_DATA_DIR / "seir_summary.txt", summary)
    return {
        "SI": si_result,
        "SIR": sir_result,
        "SIR_R0": sir_model.basic_reproduction_number,
        "SEIR": seir_result,
        "SEIR_N": seir_model.N,
    }


def run_real_data_pipeline(cfgs: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Load Hubei data, derive S, E, I, R, export files and fit SIR and SEIR.

    Returns:
        Dictionary with the daily data, fits, predictions and validation
        results, or None if the data cannot be loaded.
    """
    processor = DataProcessor()
    if not processor.load_raw_data(app_config.RAW_DATA_FILE):
        LOGGER.error("cannot load raw data: %s", processor.last_error)
        return None
    integrity = check_dataset_integrity(processor.raw_frame, processor.column_mapping)
    if not all_passed(integrity):
        LOGGER.warning("data integrity checks reported issues")
    daily = processor.compute_daily_compartments(
        app_config.HUBEI_POPULATION, app_config.LATENT_DAYS
    )
    processor.export_text_files(app_config.PROCESSED_DATA_DIR)

    estimator = ParameterEstimation(daily, app_config.HUBEI_POPULATION)
    sir_fit = estimator.fit_sir()
    seir_fit = estimator.fit_seir()
    estimator.write_results(app_config.RESULTS_DIR / "parameter_estimation.txt")

    sir_pred = estimator.simulate_sir(sir_fit.params["beta"], sir_fit.params["gamma"])
    seir_pred = estimator.simulate_seir(
        seir_fit.params["beta"], seir_fit.params["sigma"], seir_fit.params["gamma"]
    )
    observed = {
        "I": daily["I"].to_numpy(dtype=float),
        "R": daily["R"].to_numpy(dtype=float),
    }
    predictions = {
        "SIR": {"I": sir_pred["I"], "R": sir_pred["R"]},
        "SEIR": {"I": seir_pred["I"], "R": seir_pred["R"]},
    }
    errors = evaluate_predictions(observed, predictions)
    fit_lines = [
        f"SIR fitted beta={sir_fit.params['beta']:.6g}, gamma={sir_fit.params['gamma']:.6g}, "
        f"normalized RMSE={sir_fit.normalized_rmse:.4g}, converged={sir_fit.converged}",
        f"SEIR fitted beta={seir_fit.params['beta']:.6g}, sigma={seir_fit.params['sigma']:.6g}, "
        f"gamma={seir_fit.params['gamma']:.6g}, normalized RMSE={seir_fit.normalized_rmse:.4g}, "
        f"converged={seir_fit.converged}",
    ]
    write_model_comparison(app_config.RESULTS_DIR / "model_comparison.txt", errors, fit_lines)
    return {
        "daily": daily,
        "integrity": integrity,
        "estimator": estimator,
        "sir_fit": sir_fit,
        "seir_fit": seir_fit,
        "errors": errors,
        "fit_lines": fit_lines,
    }


def run_isolation_model(cfgs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Run the seven-state isolation model with and without isolation measures."""
    iso_cfg = cfgs["isolation"]
    with_isolation = IsolationSEIRModel(iso_cfg)
    with_isolation.solve_ode()
    baseline = IsolationSEIRModel(no_isolation_config(iso_cfg))
    baseline.solve_ode()

    def arrays(model: IsolationSEIRModel) -> Dict[str, np.ndarray]:
        return {"S": model.S, "E": model.E, "I": model.I, "H": model.H, "R": model.R}

    plot_isolation_comparison(
        with_isolation.time,
        arrays(baseline),
        arrays(with_isolation),
        app_config.IMAGES_DIR / "isolation_comparison.png",
    )
    checks = check_result_consistency(
        {"S": with_isolation.S, "E": with_isolation.E, "I": with_isolation.I,
         "Sq": with_isolation.Sq, "Eq": with_isolation.Eq, "H": with_isolation.H,
         "R": with_isolation.R},
        with_isolation.N,
    )
    summary = {
        "peak_I_without": float(np.max(baseline.I)),
        "peak_I_with": float(np.max(with_isolation.I)),
        "ever_infected_without": float(baseline.N - baseline.S[-1]),
        "ever_infected_with": float(with_isolation.N - with_isolation.S[-1]
                                    - with_isolation.Sq[-1]),
        "hospitalised_without": float(baseline.H[-1]),
        "hospitalised_with": float(with_isolation.H[-1]),
        "checks": checks,
    }
    return summary


def run_spatial_model(cfgs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Run the spatial model for every isolation strategy and save the PRD figures."""
    strategy_summaries: List[Dict[str, Any]] = []
    full_result = None
    for strategy in app_config.ISOLATION_STRATEGIES:
        cfg = dict(cfgs["spatial"])
        cfg.update({
            "name": strategy["name"],
            "v1": strategy["exposed_isolation_rate"],
            "v2": strategy["infectious_isolation_rate"],
            "isolation_duration": strategy["isolation_duration_days"],
        })
        result = SpatialBrownianModel(cfg).run_simulation()
        total_ever = result["S"][0] - result["S"][-1] + result["I"][0]
        summary = {
            "strategy": strategy["name"],
            "peak_infectious": float(np.max(result["I"])),
            "peak_day": float(result["time"][int(np.argmax(result["I"]))]),
            "final_recovered": float(result["R"][-1]),
            "ever_infected": float(total_ever),
            "peak_isolated": float(np.max(result["isolated"])),
        }
        strategy_summaries.append(summary)
        if strategy["name"] == "full_isolation":
            full_result = result
    if full_result is None:
        raise ValueError("full_isolation strategy missing")
    plot_spatial_timeseries(full_result, app_config.IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(
        full_result,
        app_config.FRAMES_DIR,
        grid_size=cfgs["spatial"]["grid_size"],
        interval=FRAME_INTERVAL,
    )
    return {"strategies": strategy_summaries, "frames": frames}


def run_evaluation(cfgs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Sensitivity analysis and latent-period comparison of the SEIR model."""
    base = cfgs["seir"]
    sensitivity = run_sensitivity_analysis(base, scenario="PRD_default")
    supercritical = dict(base)
    supercritical["beta"] = 0.3
    sensitivity_super = run_sensitivity_analysis(supercritical, scenario="beta_0.3")
    import pandas as pd  # local import keeps module import light

    combined = pd.concat([sensitivity, sensitivity_super], ignore_index=True)
    write_sensitivity_csv(combined, app_config.RESULTS_DIR / "sensitivity_analysis.csv")
    write_sensitivity_summary(combined, app_config.RESULTS_DIR / "sensitivity_analysis_summary.txt")

    latent_records = compare_latent_infectiousness(
        base,
        beta_scenarios={"PRD_default": base["beta"], "beta_0.3": 0.3},
        infectivity=1.0,
    )
    write_latent_period_comparison(
        app_config.RESULTS_DIR / "latent_period_comparison.txt", latent_records
    )
    return {"sensitivity": combined, "latent": latent_records}


def build_report_sections(
    classic: Optional[Dict[str, Any]],
    real: Optional[Dict[str, Any]],
    isolation: Optional[Dict[str, Any]],
    spatial: Optional[Dict[str, Any]],
    evaluation: Optional[Dict[str, Any]],
) -> List[Tuple[str, List[str]]]:
    """Assemble the analysis report sections from available results."""
    sections: List[Tuple[str, List[str]]] = []

    fit_lines: List[str] = []
    if real is not None:
        fit_lines.extend(format_validation_results(real["integrity"]))
        for name in ("sir_fit", "seir_fit"):
            fit = real[name]
            fit_lines.append(
                f"{fit.model}: converged={fit.converged}, normalized RMSE={fit.normalized_rmse:.4g}"
            )
    sections.append(("Model fit assessment", fit_lines or ["real data not available"]))

    estimation_lines: List[str] = []
    if real is not None:
        for name in ("sir_fit", "seir_fit"):
            fit = real[name]
            for item in fit.estimates:
                estimation_lines.append(
                    f"{fit.model} {item.parameter_name} = {item.fitted_value:.6g} "
                    f"(standard error {item.error:.4g})"
                )
    sections.append(("Parameter estimation results",
                     estimation_lines or ["parameter estimation not available"]))

    accuracy_lines: List[str] = []
    if real is not None:
        for item in real["errors"]:
            accuracy_lines.append(
                f"{item.model} {item.variable} {item.metric_name} = {item.value:.6g}"
            )
    sections.append(("Prediction accuracy analysis",
                     accuracy_lines or ["prediction errors not available"]))

    sensitivity_lines: List[str] = []
    if evaluation is not None:
        sensitivity_lines.append(
            "Parameters beta, sigma and gamma were perturbed by -20%, -10%, +10%, +20%."
        )
        sensitivity_lines.append("See results/sensitivity_analysis_summary.txt for elasticities.")
    sections.append(("Sensitivity analysis results",
                     sensitivity_lines or ["sensitivity analysis not available"]))

    comparison_lines: List[str] = []
    if real is not None:
        comparison_lines.append("Model comparison (SIR versus SEIR on real data):")
        comparison_lines.extend(real["fit_lines"])
        comparison_lines.append("Smaller MSE/MAE indicates better agreement with the data.")
    sections.append(("Model comparison conclusions",
                     comparison_lines or ["model comparison not available"]))

    if isolation is not None:
        iso_lines = [
            f"Peak infectious without isolation: {isolation['peak_I_without']:.6g}",
            f"Peak infectious with isolation: {isolation['peak_I_with']:.6g}",
            f"Ever infected without isolation: {isolation['ever_infected_without']:.6g}",
            f"Ever infected with isolation: {isolation['ever_infected_with']:.6g}",
            f"Isolation {'reduces' if isolation['peak_I_with'] < isolation['peak_I_without'] else 'does not reduce'} the peak.",
        ]
        sections.append(("Isolation mechanism results", iso_lines))

    if spatial is not None:
        spatial_lines = [SPATIAL_POPULATION_NOTE]
        for item in spatial["strategies"]:
            spatial_lines.append(
                f"{item['strategy']}: peak infectious {item['peak_infectious']:.4g} "
                f"(day {item['peak_day']:.0f}), ever infected {item['ever_infected']:.4g}, "
                f"peak isolated {item['peak_isolated']:.4g}"
            )
        sections.append(("Spatial Brownian motion results", spatial_lines))
    return sections


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the whole program. Returns 0 when every stage succeeded, 1 otherwise."""
    setup_logging()
    args = parse_args(argv)
    app_config.ensure_directories()

    overrides: Dict[str, Any] = {}
    if args.config:
        try:
            overrides = app_config.load_json_config(args.config)
        except ValueError as exc:
            LOGGER.error("%s", exc)
            return 1
    try:
        cfgs = build_model_configs(overrides)
    except ValueError as exc:
        LOGGER.error("invalid configuration: %s", exc)
        return 1
    try:
        app_config.save_json_config(
            {**cfgs, "isolation_strategies": app_config.ISOLATION_STRATEGIES},
            app_config.CONFIG_DIR / "model_parameters.json",
        )
    except ValueError as exc:
        LOGGER.warning("%s", exc)

    failures = 0
    classic: Optional[Dict[str, Any]] = None
    real: Optional[Dict[str, Any]] = None
    isolation: Optional[Dict[str, Any]] = None
    spatial: Optional[Dict[str, Any]] = None
    evaluation: Optional[Dict[str, Any]] = None

    stages = [
        ("classic models", lambda: run_classic_models(cfgs)),
        ("real data pipeline", lambda: run_real_data_pipeline(cfgs)),
        ("isolation SEIR model", lambda: run_isolation_model(cfgs)),
        ("spatial Brownian model", lambda: run_spatial_model(cfgs)),
        ("evaluation", lambda: run_evaluation(cfgs)),
    ]
    results: Dict[str, Any] = {}
    for name, stage in stages:
        LOGGER.info("Running stage: %s", name)
        try:
            results[name] = stage()
            if results[name] is None:
                failures += 1
        except (ValueError, OSError, RuntimeError, np.linalg.LinAlgError) as exc:
            failures += 1
            LOGGER.error("stage '%s' failed: %s", name, exc)
        except Exception as exc:  # keep going so the other outputs are still produced
            failures += 1
            LOGGER.exception("unexpected error in stage '%s': %s", name, exc)

    classic = results.get("classic models")
    real = results.get("real data pipeline")
    isolation = results.get("isolation SEIR model")
    spatial = results.get("spatial Brownian model")
    evaluation = results.get("evaluation")

    try:
        sections = build_report_sections(classic, real, isolation, spatial, evaluation)
        write_analysis_summary(app_config.REPORTS_DIR / "analysis_summary.txt", sections)
        LOGGER.info("Analysis summary written.")
    except OSError as exc:
        failures += 1
        LOGGER.error("cannot write analysis summary: %s", exc)

    if failures:
        LOGGER.warning("Completed with %d failed stage(s).", failures)
        return 1
    LOGGER.info("All stages completed. Outputs are in %s", app_config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
