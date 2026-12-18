"""Main entry point.

Runs the SI, SIR and SEIR models, the real-data pipeline (column matching,
preprocessing, parameter estimation, model comparison), the isolation SEIR
model, the spatial Brownian model with isolation strategies, the sensitivity
and latent-period analyses, and writes the analysis report.

Usage:  python src/main.py
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

_SRC_DIR = Path(__file__).resolve().parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import config_manager as cfgm  # noqa: E402
import model_evaluation as evaluation  # noqa: E402
import visualization as viz  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULTS  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS  # noqa: E402
from models.spatial_brownian_model import IsolationStrategy, SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from reporting import write_analysis_summary  # noqa: E402

logger = logging.getLogger("main")

FRAME_INTERVAL = 10
SPATIAL_SEED = 42
ISOLATION_STRATEGIES = {
    "no_isolation": (0.0, 0.0, 14),
    "exposed_only": (1 / 5, 0.0, 14),
    "default": (1 / 5, 1 / 3, 14),
    "strong": (0.5, 1.0, 14),
}


def run_step(label: str, func: Callable[[], Optional[dict]]) -> Optional[dict]:
    """Run one pipeline step; log failures so the remaining steps still run."""
    start = time.perf_counter()
    try:
        result = func()
    except Exception:
        logger.exception("step '%s' failed", label)
        return None
    logger.info("step '%s' finished in %.2f s", label, time.perf_counter() - start)
    return result


def _peak(values: np.ndarray, time_axis: np.ndarray) -> Tuple[float, float]:
    idx = int(np.argmax(values))
    return float(values[idx]), float(time_axis[idx])


def run_si() -> dict:
    """SI model simulation and plot."""
    result = SIModel().run_simulation()
    viz.plot_si_result(result, cfgm.IMAGES_DIR / "SI_model_result.png")
    return {"final_S": float(result["S"][-1]), "final_I": float(result["I"][-1])}


def run_sir() -> dict:
    """SIR model simulation, edge-case demonstration and plots."""
    model = SIRModel()
    result = model.run_simulation()
    viz.plot_sir_result(result, cfgm.IMAGES_DIR / "SIR_model_result.png", model.basic_reproduction_number)
    # Edge cases: gamma = 0 and negative beta are rejected with clear ValueError messages.
    try:
        SIRModel({"gamma": 0.0})
        logger.error("gamma=0 was not rejected")
    except ValueError as exc:
        logger.info("gamma=0 rejected as expected: %s", exc)
    try:
        SIRModel({"beta": -0.05})
        logger.error("negative beta was not rejected")
    except ValueError as exc:
        logger.info("negative beta rejected as expected: %s", exc)
    peak_i, peak_day = _peak(result["I"], result["time"])
    return {
        "R0": model.basic_reproduction_number,
        "peak_I": peak_i,
        "peak_day": peak_day,
        "final_R": float(result["R"][-1]),
    }


def run_seir() -> dict:
    """SEIR model simulation, plot and summary file."""
    model = SEIRModel()
    result = model.run_simulation()
    viz.plot_seir_result(result, cfgm.IMAGES_DIR / "SEIR_model_result.png")
    peak_i, peak_day = _peak(result["I"], result["time"])
    summary = {
        "R0_basic": float(result["R0_basic"]),
        "peak_I": peak_i,
        "peak_day": peak_day,
        "final_S": float(result["S"][-1]),
        "final_E": float(result["E"][-1]),
        "final_I": float(result["I"][-1]),
        "final_R": float(result["R"][-1]),
    }
    path = cfgm.PROCESSED_DATA_DIR / "seir_summary.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("SEIR model summary (N=10000, beta=0.03, sigma=0.1, gamma=0.1, r=20, 160 days)\n")
        for key, value in summary.items():
            fh.write(f"{key}: {value:.6g}\n")
    return summary


def run_isolation() -> dict:
    """Isolation SEIR model with and without isolation measures."""
    with_iso = IsolationSEIRModel(dict(ISO_DEFAULTS))
    with_iso.solve_ode()
    without = IsolationSEIRModel(dict(ISO_DEFAULTS, q=0.0, alpha=0.0, deltaH=0.0))
    without.solve_ode()

    def arrays(m: IsolationSEIRModel) -> Dict[str, np.ndarray]:
        return {"I": m.I, "H": m.H, "Eq": m.Eq, "Sq": m.Sq, "E": m.E}

    viz.plot_isolation_comparison(with_iso.time, arrays(without), arrays(with_iso), cfgm.IMAGES_DIR / "isolation_comparison.png")
    peak_without, _ = _peak(without.I, without.time)
    peak_with, _ = _peak(with_iso.I, with_iso.time)
    return {
        "peak_I_without": peak_without,
        "peak_I_with": peak_with,
        "peak_reduction_pct": 100.0 * (peak_without - peak_with) / peak_without if peak_without > 0 else 0.0,
        "final_R_without": float(without.R[-1]),
        "final_R_with": float(with_iso.R[-1]),
    }


def run_real_data() -> Optional[dict]:
    """Real-data pipeline: load, match, preprocess, save, estimate, compare."""
    processor = DataProcessor()
    if not processor.load_raw_data(str(cfgm.RAW_DATA_FILE)):
        logger.error("real data could not be loaded from %s; skipping data analysis", cfgm.RAW_DATA_FILE)
        return None
    processor.write_matching_log(str(cfgm.PROCESSED_DATA_DIR / "column_matching_log.txt"))
    processor.save_raw_csv(str(cfgm.PROCESSED_DATA_DIR / "raw_epidemic_data.csv"))
    processed = processor.preprocess()
    processor.save_standardized_files(str(cfgm.PROCESSED_DATA_DIR))

    estimator = ParameterEstimator(algorithm="least_squares", max_iterations=500, tolerance=1e-8)
    fits = estimator.fit_all(processed)
    write_estimation_report(fits, str(cfgm.RESULTS_DIR / "parameter_estimation.txt"), estimator.algorithm)
    comparison = evaluation.compare_models(fits, str(cfgm.RESULTS_DIR / "model_comparison.txt"))

    observed = {"I": processed["I"].to_numpy(dtype=float), "R": processed["R"].to_numpy(dtype=float)}
    time_axis = np.arange(len(processed), dtype=float)
    viz.plot_fit_comparison(time_axis, observed, fits, cfgm.IMAGES_DIR / "data_model_fit.png")
    return {
        "rows": int(len(processed)),
        "mapping_accuracy": processor.mapping_accuracy,
        "integrity_issues": processor.integrity_issues,
        "fits": fits,
        "comparison": comparison,
        "matching_log": processor.matching_log,
    }


def run_spatial() -> dict:
    """Spatial Brownian model: animation frames, time series and isolation strategies."""
    base = dict(SPATIAL_DEFAULTS, seed=SPATIAL_SEED)
    model = SpatialBrownianModel(base)

    def frame_callback(day: int, individuals) -> None:
        if day % FRAME_INTERVAL == 0:
            viz.plot_spatial_frame(
                individuals,
                day,
                model.grid_size,
                cfgm.SPATIAL_FRAMES_DIR / f"frame_{day}.png",
            )

    history = model.run_simulation(frame_callback=frame_callback)
    viz.plot_spatial_timeseries(history, cfgm.IMAGES_DIR / "spatial_brownian_timeseries.png")

    comparison: Dict[str, dict] = {}
    population = model.num_individuals
    for name, (v1, v2, duration) in ISOLATION_STRATEGIES.items():
        runner = SpatialBrownianModel(base)
        runner.apply_strategy(IsolationStrategy(v1, v2, duration))
        hist = runner.run_simulation()
        peak_i, peak_day = _peak(hist["I"], hist["time"])
        comparison[name] = {
            "peak_I": peak_i,
            "peak_day": peak_day,
            "final_size_fraction": float((population - hist["S"][-1]) / population),
        }
    return {
        "history_final_R": float(history["R"][-1]),
        "history_final_S": float(history["S"][-1]),
        "strategies": comparison,
    }


def build_summary_sections(results: Dict[str, Optional[dict]]) -> List[Tuple[str, List[str]]]:
    """Assemble the analysis report sections from the step results."""
    sections: List[Tuple[str, List[str]]] = []

    real = results.get("real_data")
    if real:
        fit_lines = []
        for name, fit in real["fits"].items():
            if not fit.get("success"):
                fit_lines.append(f"{name}: fit failed ({fit.get('message')})")
                continue
            params = ", ".join(f"{k}={v:.4g}" for k, v in fit["parameters"].items())
            fit_lines.append(
                f"{name}: {params}; RMSE(I)={fit['rmse'].get('I', float('nan')):.2f}, "
                f"RMSE(R)={fit['rmse'].get('R', float('nan')):.2f}"
            )
        sections.append(("Model fit assessment", fit_lines))
        sections.append(
            (
                "Parameter estimation results",
                [
                    "See output/results/parameter_estimation.txt for standard errors and relative errors.",
                ]
                + [f"{n}: R0 = {f.get('basic_reproduction_number')}" for n, f in real["fits"].items() if f.get("success")],
            )
        )
        metrics = real["comparison"]["metrics"]
        acc_lines = [
            f"{n}: MSE(I)={m['mse_I']:.4f}, MAE(I)={m['mae_I']:.4f}, MSE(R)={m['mse_R']:.4f}, MAE(R)={m['mae_R']:.4f}"
            for n, m in metrics.items()
        ]
        sections.append(("Prediction accuracy analysis", acc_lines))
        best = real["comparison"]["best_model"]
        sections.append(("Model comparison conclusions", [f"Best model by MSE(I): {best}"]))
        sections.append(
            (
                "Data validation",
                [f"Column mapping accuracy: {real['mapping_accuracy']:.0%}", f"Rows loaded: {real['rows']}"]
                + (real["integrity_issues"] or ["No integrity issues detected."]),
            )
        )
    else:
        sections.append(("Real data analysis", ["Real data unavailable; parameter estimation skipped."]))

    sens = results.get("sensitivity")
    if sens:
        sections.append(
            (
                "Sensitivity analysis results",
                [
                    f"Most influential parameter on peak infections: {sens['ranking'][0]}",
                    "Full results: output/results/sensitivity_analysis.csv",
                ],
            )
        )
    latent = results.get("latent")
    if latent:
        sections.append(
            (
                "Latent-period infectiousness",
                [
                    f"Peak infectious without latent infectiousness: {latent['without']['peak_infectious']:.1f}",
                    f"Peak infectious with latent infectiousness: {latent['with']['peak_infectious']:.1f}",
                ],
            )
        )
    iso = results.get("isolation")
    if iso:
        sections.append(
            (
                "Isolation measure effectiveness",
                [
                    f"Peak infectious without isolation: {iso['peak_I_without']:.1f}",
                    f"Peak infectious with isolation: {iso['peak_I_with']:.1f}",
                    f"Peak reduction: {iso['peak_reduction_pct']:.1f}%",
                ],
            )
        )
    spatial = results.get("spatial")
    if spatial:
        lines = [
            f"{name}: peak infectious={v['peak_I']:.1f} (day {v['peak_day']:.0f}), "
            f"final size={v['final_size_fraction']:.2%}"
            for name, v in spatial["strategies"].items()
        ]
        sections.append(("Spatial isolation strategy comparison", lines))
    return sections


def main() -> int:
    """Run the complete program and return a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfgm.ensure_directories()
    cfgm.save_configuration(
        {
            "SI": SI_DEFAULTS,
            "SIR": SIR_DEFAULTS,
            "SEIR": SEIR_DEFAULTS,
            "isolation_SEIR": ISO_DEFAULTS,
            "spatial_brownian": SPATIAL_DEFAULTS,
            "estimation": {"algorithm": "least_squares", "max_iterations": 500, "tolerance": 1e-8},
        },
        cfgm.MODEL_CONFIG_FILE,
    )

    results: Dict[str, Optional[dict]] = {}
    results["si"] = run_step("SI model", run_si)
    results["sir"] = run_step("SIR model", run_sir)
    results["seir"] = run_step("SEIR model", run_seir)
    results["real_data"] = run_step("real data pipeline", run_real_data)
    results["isolation"] = run_step("isolation SEIR", run_isolation)
    results["spatial"] = run_step("spatial Brownian model", run_spatial)
    results["sensitivity"] = run_step(
        "sensitivity analysis",
        lambda: evaluation.run_sensitivity_analysis(
            str(cfgm.RESULTS_DIR / "sensitivity_analysis.csv"),
            str(cfgm.RESULTS_DIR / "sensitivity_analysis_summary.txt"),
        ),
    )
    results["latent"] = run_step(
        "latent period comparison",
        lambda: evaluation.run_latent_period_comparison(str(cfgm.RESULTS_DIR / "latent_period_comparison.txt")),
    )

    sections = build_summary_sections(results)
    write_analysis_summary(cfgm.REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("analysis summary written to %s", cfgm.REPORTS_DIR / "analysis_summary.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
