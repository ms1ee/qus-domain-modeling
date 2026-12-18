"""Main entry point: runs every model, the data pipeline and all analyses.

Usage (from the project root):
    python src/main.py [--params config/model_parameters.json] [--data data/epidemic_data.xlsx]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

import config
import model_evaluation as evaluation
import parameter_estimation as pe
import reporting
import visualization as viz
from data_processing import DataProcessor
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger("main")


def _record_error(summary: dict, step: str, exc: Exception) -> None:
    logger.exception("step '%s' failed: %s", step, exc)
    summary["errors"].append(f"{step}: {exc}")


def run_classic_models(params: dict, summary: dict) -> None:
    """SI, SIR and SEIR simulations with their figures."""
    si_res = SIModel(params["si"]).run_simulation()
    viz.plot_si_model(si_res, config.IMAGE_DIR / "SI_model_result.png")

    sir_model = SIRModel(params["sir"])
    sir_res = sir_model.run_simulation()
    viz.plot_sir_model(sir_res, sir_model.basic_reproduction_number,
                       config.IMAGE_DIR / "SIR_model_result.png")

    seir_model = SEIRModel(params["seir"])
    seir_res = seir_model.run_simulation()
    viz.plot_seir_model(seir_res, config.IMAGE_DIR / "SEIR_model_result.png")
    reporting.write_seir_summary(
        config.PROCESSED_DIR / "seir_summary.txt", seir_res, seir_model.N
    )
    summary["seir"] = seir_res


def run_data_pipeline(data_path: Path, summary: dict) -> None:
    """Load real data, derive S/E/I/R, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        summary["errors"].append(f"could not load raw data from {data_path}")
        return
    processed = processor.preprocess(population=config.HUBEI_POPULATION)
    processor.save_compartments(config.PROCESSED_DIR)
    series = processor.get_series()
    summary["data_warnings"] = list(processor.warnings)

    estimator = pe.ParameterEstimator(series, config.HUBEI_POPULATION)
    fits = estimator.estimate_all()
    pe.write_parameter_estimation(
        config.RESULTS_DIR / "parameter_estimation.txt",
        fits,
        config.HUBEI_POPULATION,
        len(processed),
    )
    summary["fits"] = fits

    observed = {"I": series["I"], "R": series["R"]}
    predictions = {fit["model"]: fit["predicted"] for fit in fits}
    comparison = evaluation.compare_models(observed, predictions)
    evaluation.write_model_comparison(comparison, config.RESULTS_DIR / "model_comparison.txt")
    summary["comparison"] = comparison


def run_evaluation(params: dict, summary: dict) -> None:
    """Sensitivity analysis and latent-period infectiousness comparison."""
    sens = evaluation.sensitivity_analysis(params["seir"])
    evaluation.write_sensitivity_csv(sens, config.RESULTS_DIR / "sensitivity_analysis.csv")
    evaluation.write_sensitivity_summary(
        sens, config.RESULTS_DIR / "sensitivity_analysis_summary.txt"
    )
    summary["sensitivity_lines"] = (
        (config.RESULTS_DIR / "sensitivity_analysis_summary.txt")
        .read_text(encoding="utf-8")
        .splitlines()
    )

    latent = evaluation.latent_period_comparison(params["seir"])
    evaluation.write_latent_period_comparison(
        latent, config.RESULTS_DIR / "latent_period_comparison.txt"
    )


def run_isolation(params: dict, summary: dict) -> None:
    """Seven-state isolation model with and without isolation measures."""
    with_iso = IsolationSEIRModel(params["isolation"])
    with_iso.solve_ode()

    no_cfg = dict(params["isolation"], q=0.0, lambda_val=0.0, alpha=0.0)
    without_iso = IsolationSEIRModel(no_cfg)
    without_iso.solve_ode()

    viz.plot_isolation_comparison(
        with_iso, without_iso, config.IMAGE_DIR / "isolation_comparison.png"
    )
    peak_with = float(np.max(with_iso.I))
    peak_without = float(np.max(without_iso.I))
    reduction = 0.0 if peak_without <= 0 else 100.0 * (peak_without - peak_with) / peak_without
    summary["isolation"] = {
        "peak_I_with": peak_with,
        "peak_I_without": peak_without,
        "reduction_pct": reduction,
    }


def run_spatial(params: dict, summary: dict) -> None:
    """Spatial Brownian simulation with and without isolation strategies."""
    spatial_cfg = dict(params["spatial"])

    model = SpatialBrownianModel(dict(spatial_cfg, enable_isolation=True))
    res = model.run_simulation()
    viz.plot_spatial_frames(
        res["snapshots"], model.grid_size, config.FRAME_DIR, stride=model.frame_stride
    )
    viz.plot_spatial_timeseries(res, config.IMAGE_DIR / "spatial_brownian_timeseries.png")

    no_model = SpatialBrownianModel(dict(spatial_cfg, enable_isolation=False))
    res_no = no_model.run_simulation()

    summary["spatial"] = {
        "peak_I_isolation": float(np.max(res["I"])),
        "peak_I_no_isolation": float(np.max(res_no["I"])),
        "final_R_isolation": float(res["R"][-1]),
        "final_R_no_isolation": float(res_no["R"][-1]),
    }


def main(argv: list[str] | None = None) -> int:
    """Run the full pipeline. Returns 0 on success, 1 if any step failed."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian epidemic models")
    parser.add_argument("--params", type=Path, default=config.PARAMETER_FILE,
                        help="JSON parameter file (defaults are used if missing)")
    parser.add_argument("--data", type=Path, default=config.EPIDEMIC_DATA_FILE,
                        help="Excel file with Hubei COVID-19 data")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    summary: dict = {"errors": []}

    try:
        config.ensure_output_dirs()
        if not config.PARAMETER_FILE.exists():
            config.save_default_config(config.PARAMETER_FILE)
    except OSError as exc:
        logger.error("cannot prepare output directories: %s", exc)
        return 1

    try:
        params = config.load_parameters(args.params)
    except ValueError as exc:
        logger.error("%s; using default parameters", exc)
        summary["errors"].append(str(exc))
        params = config.default_parameters()

    steps = [
        ("classic models", lambda: run_classic_models(params, summary)),
        ("data pipeline", lambda: run_data_pipeline(args.data, summary)),
        ("evaluation", lambda: run_evaluation(params, summary)),
        ("isolation model", lambda: run_isolation(params, summary)),
        ("spatial model", lambda: run_spatial(params, summary)),
    ]
    for name, func in steps:
        try:
            func()
        except Exception as exc:  # noqa: BLE001 - keep the pipeline going
            _record_error(summary, name, exc)

    try:
        reporting.write_analysis_summary(config.REPORTS_DIR / "analysis_summary.txt", summary)
    except Exception as exc:  # noqa: BLE001
        _record_error(summary, "analysis summary", exc)

    if summary["errors"]:
        logger.warning("completed with %d error(s)", len(summary["errors"]))
        return 1
    logger.info("all steps completed; outputs written to %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
