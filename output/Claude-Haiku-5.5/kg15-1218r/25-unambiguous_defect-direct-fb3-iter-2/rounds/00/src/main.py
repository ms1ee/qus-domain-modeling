"""Main entry point: runs every module and writes all output files.

Usage (from the project root or any other directory):
    python src/main.py [--config path/to/model_parameters.json] [--verbose]

Every step is isolated: a failing step is logged with its traceback and the remaining
steps still run.
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from config import (
    CONFIG_FILE,
    FRAMES_DIR,
    IMAGES_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    SIR_DEFAULTS,
    ensure_output_dirs,
    load_config,
    save_config,
)
from data_processing import DataProcessor
from model_evaluation import (
    compare_model_predictions,
    run_isolation_strategy_comparison,
    run_latent_period_comparison,
    run_sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import run_parameter_estimation, write_estimation_report
from report import write_analysis_summary
from validation import check_result_consistency
from visualization import (
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def setup_logging(verbose: bool = False) -> None:
    """Configure console logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def run_step(name: str, func, *args, **kwargs):
    """Run one pipeline step; exceptions are logged and None is returned."""
    logger.info("=== %s ===", name)
    try:
        return func(*args, **kwargs)
    except Exception:  # one failing module must not stop the whole pipeline
        logger.exception("step '%s' failed", name)
        return None


def demonstrate_parameter_handling() -> None:
    """Show that unusual SIR parameters are handled without crashing."""
    cases = [
        ("zero recovery rate", {"gamma": 0.0}),
        ("negative transmission rate", {"beta": -0.05}),
        ("negative recovery rate", {"gamma": -0.1}),
    ]
    for label, override in cases:
        config = dict(SIR_DEFAULTS)
        config.update(override)
        try:
            result = SIRModel(config).run_simulation()
            logger.info("%s: simulated; final recovered = %.1f", label, result["R"][-1])
        except ValueError as exc:
            logger.warning("%s rejected with ValueError: %s", label, exc)


def run_basic_models(params: Dict) -> Dict:
    """Run SI, SIR and SEIR models and produce their figures."""
    outputs: Dict = {}
    si_result = SIModel(params["si"]).run_simulation()
    plot_si_result(si_result, IMAGES_DIR / "SI_model_result.png")
    outputs["SI"] = si_result

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, IMAGES_DIR / "SIR_model_result.png", sir_model.basic_reproduction_number)
    logger.info("SIR basic reproduction number R0 = %.4g", sir_model.basic_reproduction_number)
    outputs["SIR"] = sir_result

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_result, PROCESSED_DATA_DIR / "seir_summary.txt")
    outputs["SEIR"] = seir_result
    return outputs


def write_seir_summary(result: Dict, path) -> List[str]:
    """Write a short numerical summary of the SEIR simulation."""
    I = result["I"]
    peak = int(np.argmax(I))
    lines = [
        "SEIR model summary",
        f"Days simulated: {int(result['time'][-1])}",
        f"Basic reproduction number R0: {result['R0_basic']:.4g}",
        f"Peak infectious count: {I[peak]:.2f} on day {int(result['time'][peak])}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
    ]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return lines


def run_data_pipeline(params: Dict) -> Optional[Dict]:
    """Load real data, derive S/E/I/R, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.error("real-data modelling skipped: data file could not be used")
        return None
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(REPORTS_DIR / "field_matching_log.txt", "w", encoding="utf-8") as fh:
        fh.write("\n".join(processor.match_log) + "\n")

    population = params["data"]["population"]
    processed = processor.compute_daily_values(population, params["data"]["latent_days"])
    processor.save_processed_data(PROCESSED_DATA_DIR)
    check_result_consistency(
        {k: processed[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")},
        total=population,
        compartments=("S", "E", "I", "R"),
    )

    estimation = run_parameter_estimation(processed, population, params["data"]["estimation_dt"])
    fit_lines = write_estimation_report(estimation, RESULTS_DIR / "parameter_estimation.txt")
    comparison_lines = compare_model_predictions(estimation, RESULTS_DIR / "model_comparison.txt")
    return {"estimation": estimation, "fit_lines": fit_lines, "comparison_lines": comparison_lines}


def run_isolation(params: Dict) -> Optional[Dict]:
    """Run the seven-state isolation model with and without isolation measures."""
    isolation_cfg = dict(params["isolation"])
    baseline_cfg = dict(isolation_cfg, q=0.0, alpha=0.0)

    with_isolation = IsolationSEIRModel(isolation_cfg)
    with_isolation.solve_ode()
    without = IsolationSEIRModel(baseline_cfg)
    without.solve_ode()

    plot_isolation_comparison(
        with_isolation.time,
        {"S": without.S, "I": without.I, "Sq": without.Sq},
        {"S": with_isolation.S, "I": with_isolation.I, "Sq": with_isolation.Sq},
        isolation_cfg["N"],
        IMAGES_DIR / "isolation_comparison.png",
    )
    peak_base = int(np.argmax(without.I))
    peak_iso = int(np.argmax(with_isolation.I))
    return {
        "peak_without": float(without.I[peak_base]),
        "peak_day_without": int(without.time[peak_base]),
        "peak_with": float(with_isolation.I[peak_iso]),
        "peak_day_with": int(with_isolation.time[peak_iso]),
        "total_without": float(isolation_cfg["N"] - without.S[-1] - without.Sq[-1]),
        "total_with": float(isolation_cfg["N"] - with_isolation.S[-1] - with_isolation.Sq[-1]),
    }


def run_spatial(params: Dict) -> Dict:
    """Run the spatial Brownian motion model, saving the time series and animation frames."""
    model = SpatialBrownianModel(params["spatial"])
    result = model.run_simulation()
    plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frame_paths = save_spatial_frames(model.snapshots, model.grid_size, FRAMES_DIR)
    logger.info("spatial model: %d frames written", len(frame_paths))
    return {"result": result, "frames": len(frame_paths)}


def main(argv: Optional[List[str]] = None) -> int:
    """Run the complete project pipeline; returns a process exit code."""
    parser = argparse.ArgumentParser(description="Markov chain epidemic models with Brownian motion")
    parser.add_argument("--config", type=Path, default=None,
                        help="JSON file with parameter overrides (default: output/config/model_parameters.json)")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    setup_logging(args.verbose)
    ensure_output_dirs()
    params = load_config(args.config if args.config is not None else CONFIG_FILE)
    save_config(CONFIG_FILE, params)

    report_sections: Dict[str, List[str]] = {}

    run_step("Demonstrate handling of unusual parameters", demonstrate_parameter_handling)
    basic = run_step("Classic models (SI, SIR, SEIR)", run_basic_models, params)
    data = run_step("Real data modelling and parameter estimation", run_data_pipeline, params)
    isolation = run_step("Isolation SEIR model", run_isolation, params)
    spatial = run_step("Spatial Brownian motion model", run_spatial, params)

    sensitivity_lines = run_step(
        "Sensitivity analysis",
        run_sensitivity_analysis,
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    latent_lines = run_step(
        "Latent-period infectiousness comparison",
        run_latent_period_comparison,
        RESULTS_DIR / "latent_period_comparison.txt",
    )
    spatial_iso = run_step(
        "Spatial isolation strategy comparison",
        run_isolation_strategy_comparison,
        params["spatial"],
        RESULTS_DIR / "spatial_isolation_effect.txt",
    )

    if data is not None:
        report_sections["1. Model fit assessment and parameter estimation"] = data["fit_lines"]
        report_sections["2. Prediction accuracy analysis"] = data["comparison_lines"]
    else:
        report_sections["1. Model fit assessment and parameter estimation"] = [
            "Real-data modelling unavailable (see log)."]
        report_sections["2. Prediction accuracy analysis"] = []
    report_sections["3. Sensitivity analysis results"] = sensitivity_lines or []
    conclusions: List[str] = []
    if basic is not None:
        conclusions.append(
            f"Classic SEIR basic reproduction number R0 = "
            f"{basic['SEIR']['R0_basic']:.3g}; SIR R0 = {SIRModel(params['sir']).basic_reproduction_number:.3g}."
        )
    if isolation is not None:
        conclusions.append(
            f"Isolation SEIR: peak infectious {isolation['peak_without']:.0f} without isolation vs "
            f"{isolation['peak_with']:.0f} with isolation; total infected "
            f"{isolation['total_without']:.0f} vs {isolation['total_with']:.0f}."
        )
    if spatial is not None:
        conclusions.append(
            f"Spatial model: {spatial['frames']} animation frames and time series generated."
        )
    report_sections["4. Model comparison conclusions"] = conclusions + (latent_lines or [])
    if spatial_iso is not None:
        report_sections["5. Isolation inhibition (spatial model)"] = spatial_iso[0]

    run_step("Analysis summary report", write_analysis_summary,
             REPORTS_DIR / "analysis_summary.txt", report_sections)
    logger.info("pipeline finished; outputs are in %s", Path(REPORTS_DIR).parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
