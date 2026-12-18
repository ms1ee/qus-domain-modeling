"""Main entry point: runs all models, the data pipeline, estimation, evaluation and reporting."""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from data_processing import DataProcessor
from model_evaluation import (
    compare_models,
    latent_period_comparison,
    sensitivity_analysis,
    summarize_epidemic,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from project_config import (
    DEFAULT_DATA_CONFIG,
    DEFAULT_ESTIMATION_CONFIG,
    DEFAULT_ISOLATION_CONFIG,
    DEFAULT_SENSITIVITY_CONFIG,
    DEFAULT_SPATIAL_CONFIG,
    HUBEI_POPULATION,
    build_default_configuration,
    save_json_config,
)
from visualization import (
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("epidemic_models")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
CONFIG_DIR = PROJECT_ROOT / "config"


def prepare_directories(output_dir) -> Dict[str, Path]:
    """Create the output directory structure described in the PRD."""
    base = Path(output_dir)
    dirs = {
        "images": base / "images",
        "frames": base / "images" / "spatial_spread_frames",
        "data": base / "data",
        "results": base / "results",
        "reports": base / "reports",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def _guard(name: str, summary: Dict[str, Any], func, *args) -> Any:
    """Run a pipeline step; record failures without stopping the other steps."""
    try:
        return func(*args)
    except Exception as exc:  # noqa: BLE001 - report and continue with other steps
        logger.exception("%s failed", name)
        summary["errors"].append(f"{name}: {exc}")
        return None


def run_classic_models(dirs: Dict[str, Path], summary: Dict[str, Any]) -> None:
    """SI, SIR and SEIR simulations with their figures."""
    si = SIModel()
    si_result = si.run_simulation()
    plot_si(si_result, dirs["images"] / "SI_model_result.png")
    summary["si"] = summarize_epidemic(np.arange(len(si_result["S"])),
                                       si_result["I"], si_result["S"], si.N)

    sir = SIRModel()
    sir_result = sir.run_simulation()
    plot_sir(sir_result, dirs["images"] / "SIR_model_result.png")
    sir_metrics = summarize_epidemic(np.arange(len(sir_result["S"])),
                                     sir_result["I"], sir_result["S"], sir.N)
    sir_metrics["R0"] = sir.basic_reproduction_number
    summary["sir"] = sir_metrics

    seir = SEIRModel()
    seir_result = seir.run_simulation()
    plot_seir(seir_result, dirs["images"] / "SEIR_model_result.png")
    seir_metrics = summarize_epidemic(seir_result["time"], seir_result["I"],
                                      seir_result["S"], seir.N)
    seir_metrics["R0_basic"] = seir_result["R0_basic"]
    summary["seir"] = seir_metrics

    lines = [
        "SEIR MODEL SUMMARY",
        "=" * 50,
        f"N = {seir.N}, beta = {seir.beta}, sigma = {seir.sigma}, "
        f"gamma = {seir.gamma}, r = {seir.r}",
        f"Days simulated: {seir.simulation_days}",
        f"Basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"Peak infectious: {seir_metrics['peak_infectious']:.2f} "
        f"on day {seir_metrics['peak_day']:.0f}",
        f"Final epidemic size: {seir_metrics['final_size']:.2f}",
        f"Final recovered: {seir_result['R'][-1]:.2f}",
    ]
    (dirs["data"] / "seir_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_isolation_models(dirs: Dict[str, Path], summary: Dict[str, Any]) -> None:
    """Seven-state isolation SEIR with and without isolation."""
    baseline = IsolationSEIRModel({**DEFAULT_ISOLATION_CONFIG, "q": 0.0})
    baseline_result = baseline.solve_ode()
    isolated = IsolationSEIRModel()
    isolated_result = isolated.solve_ode()
    plot_isolation_comparison(baseline_result, isolated_result,
                              dirs["images"] / "isolation_comparison.png")
    n = isolated.N
    summary["isolation"] = {
        "baseline_peak": float(np.max(baseline_result["I"])),
        "isolated_peak": float(np.max(isolated_result["I"])),
        "baseline_final_size": float(n - baseline_result["S"][-1] - baseline_result["Sq"][-1]),
        "isolated_final_size": float(n - isolated_result["S"][-1] - isolated_result["Sq"][-1]),
    }


def run_data_pipeline(dirs: Dict[str, Path], summary: Dict[str, Any], data_file) -> Any:
    """Load Hubei data, match columns, compute daily S/E/I/R and write data files."""
    processor = DataProcessor()
    if not processor.load_raw_data(data_file):
        raise RuntimeError(f"could not load raw data from {data_file}")
    daily = processor.compute_daily_values(population=HUBEI_POPULATION,
                                           latent_days=DEFAULT_DATA_CONFIG["latent_days"])
    processor.write_standardized_files(daily, dirs["data"])
    summary["data"] = {
        "rows": int(len(daily)),
        "match_rate": processor.match_rate,
        "issues": list(processor.issues),
        "mappings": [(m.sourceColumnName, m.standardFieldName, m.matchAccuracy)
                     for m in processor.column_mappings],
    }
    return daily


def run_parameter_estimation(daily, dirs: Dict[str, Path], summary: Dict[str, Any]):
    """Fit SIR and SEIR parameters to the real data."""
    observed_i = daily["I"].to_numpy(dtype=float)
    observed_r = daily["R"].to_numpy(dtype=float)
    initial_e = float(daily["E"].iloc[0])
    estimator = ParameterEstimator(method=DEFAULT_ESTIMATION_CONFIG["method"],
                                   tolerance=DEFAULT_ESTIMATION_CONFIG["tolerance"])
    sir_fit = estimator.fit_sir(observed_i, observed_r, HUBEI_POPULATION)
    seir_fit = estimator.fit_seir(observed_i, observed_r, initial_e, HUBEI_POPULATION)
    write_estimation_report(dirs["results"] / "parameter_estimation.txt",
                            HUBEI_POPULATION, [sir_fit, seir_fit])
    summary["estimation"] = {"sir": sir_fit, "seir": seir_fit}
    return sir_fit, seir_fit


def run_model_analysis(daily, sir_fit, seir_fit, dirs: Dict[str, Path],
                       summary: Dict[str, Any]) -> None:
    """Prediction comparison, sensitivity analysis and latent-period comparison."""
    observed = daily["I"].to_numpy(dtype=float)
    days = observed.size - 1
    i0 = float(observed[0])
    n = HUBEI_POPULATION

    si_prediction = SIModel({
        "N": n,
        "beta": sir_fit.fitted_parameters["beta"],
        "r": 1.0,
        "S0": n - i0,
        "I0": i0,
        "days": days,
        "dt": 0.1,
    }).run_simulation()["I"]

    predictions = {
        "SI": si_prediction,
        "SIR": sir_fit.predicted["I"],
        "SEIR": seir_fit.predicted["I"],
    }
    metrics = compare_models(observed, predictions)
    write_model_comparison(dirs["results"] / "model_comparison.txt", metrics,
                           observed_name="active infectious cases I(t)")
    summary["comparison"] = metrics

    sensitivity = sensitivity_analysis(
        output_csv=dirs["results"] / "sensitivity_analysis.csv",
        summary_path=dirs["results"] / "sensitivity_analysis_summary.txt",
        perturbation_percent=DEFAULT_SENSITIVITY_CONFIG["perturbation_percent"],
    )
    summary["sensitivity"] = sensitivity["indices"]

    summary["latent"] = latent_period_comparison(
        dirs["results"] / "latent_period_comparison.txt")


def run_spatial_models(dirs: Dict[str, Path], summary: Dict[str, Any]) -> None:
    """Brownian-motion spatial model with and without isolation strategies."""
    config = dict(DEFAULT_SPATIAL_CONFIG)
    with_isolation = SpatialBrownianModel(config)
    with_result = with_isolation.run_simulation()
    no_isolation = SpatialBrownianModel({**config, "v1": 0.0, "v2": 0.0})
    no_result = no_isolation.run_simulation()

    plot_spatial_timeseries(with_result, dirs["images"] / "spatial_brownian_timeseries.png")
    save_spatial_frames(with_isolation.frames, with_isolation.grid_size, dirs["frames"])

    population = with_isolation.num_individuals
    summary["spatial"] = {
        "with_isolation": summarize_epidemic(with_result["time"], with_result["I"],
                                             with_result["S"], population),
        "without_isolation": summarize_epidemic(no_result["time"], no_result["I"],
                                                no_result["S"], population),
        "frames": len(with_isolation.frames),
    }


def write_analysis_summary(path, summary: Dict[str, Any]) -> Path:
    """Write the brief analysis report covering all modules."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "EPIDEMIC MODEL ANALYSIS SUMMARY",
        "=" * 60,
        f"Generated: {summary['generated']:%Y-%m-%d %H:%M:%S}",
        "",
        "1. Classic model fit and outputs",
    ]
    if "sir" in summary:
        lines.append(f"  SIR: R0 = {summary['sir']['R0']:.3f}, peak I = "
                     f"{summary['sir']['peak_infectious']:.1f}, final size = "
                     f"{summary['sir']['final_size']:.1f}")
    if "seir" in summary:
        lines.append(f"  SEIR: R0 = {summary['seir']['R0_basic']:.3f}, peak I = "
                     f"{summary['seir']['peak_infectious']:.1f}, final size = "
                     f"{summary['seir']['final_size']:.1f}")
    if "si" in summary:
        lines.append(f"  SI: final infected = {summary['si']['final_size']:.1f}")

    lines += ["", "2. Isolation SEIR model"]
    if "isolation" in summary:
        iso = summary["isolation"]
        lines.append(f"  Peak infectious without isolation: {iso['baseline_peak']:.1f}")
        lines.append(f"  Peak infectious with isolation: {iso['isolated_peak']:.1f}")
        reduction = 1.0 - iso["isolated_peak"] / iso["baseline_peak"] if iso["baseline_peak"] > 0 else 0.0
        lines.append(f"  Relative reduction of peak: {reduction:.2%}")

    lines += ["", "3. Data preprocessing"]
    if "data" in summary:
        data = summary["data"]
        lines.append(f"  Rows processed: {data['rows']}")
        lines.append(f"  Field matching accuracy: {data['match_rate']:.0%}")
        for source, standard, accuracy in data["mappings"]:
            lines.append(f"    '{source}' -> {standard} (accuracy {accuracy:.2f})")
        for issue in data["issues"]:
            lines.append(f"  Issue: {issue}")

    lines += ["", "4. Parameter estimation results"]
    if "estimation" in summary:
        for key in ("sir", "seir"):
            fit = summary["estimation"][key]
            params = ", ".join(f"{k}={v:.4f}" for k, v in fit.fitted_parameters.items())
            lines.append(f"  {fit.model_name}: {params}; RMSE={fit.estimation_error:.2f}; "
                         f"relative error={fit.relative_error:.2%}")

    lines += ["", "5. Prediction accuracy and model comparison"]
    if "comparison" in summary:
        for metric in summary["comparison"]:
            lines.append(f"  {metric.modelName}: MSE={metric.mse:.2f}, MAE={metric.mae:.2f}")
        if summary["comparison"]:
            best = min(summary["comparison"], key=lambda m: m.mse)
            lines.append(f"  Best model by MSE: {best.modelName}")

    lines += ["", "6. Sensitivity analysis"]
    if "sensitivity" in summary:
        for name, value in sorted(summary["sensitivity"].items(),
                                  key=lambda kv: -abs(kv[1]) if np.isfinite(kv[1]) else 0.0):
            lines.append(f"  {name}: sensitivity index {value:+.4f}")

    lines += ["", "7. Latent period infectiousness"]
    if "latent" in summary:
        lines.append(f"  I(t) curve MSE between variants: {summary['latent']['I_curve_mse']:.4f}")

    lines += ["", "8. Spatial Brownian motion model"]
    if "spatial" in summary:
        spatial = summary["spatial"]
        lines.append(f"  With isolation: peak I = "
                     f"{spatial['with_isolation']['peak_infectious']:.0f}, final size = "
                     f"{spatial['with_isolation']['final_size']:.0f}")
        lines.append(f"  Without isolation: peak I = "
                     f"{spatial['without_isolation']['peak_infectious']:.0f}, final size = "
                     f"{spatial['without_isolation']['final_size']:.0f}")
        lines.append(f"  Animation frames written: {spatial['frames']}")

    lines += ["", "9. Errors encountered"]
    if summary["errors"]:
        lines += [f"  - {message}" for message in summary["errors"]]
    else:
        lines.append("  None")

    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file_path


def run_pipeline(output_dir=OUTPUT_DIR, data_file=DATA_FILE) -> Dict[str, Any]:
    """Execute every module and return the collected summary dictionary."""
    dirs = prepare_directories(output_dir)
    summary: Dict[str, Any] = {"errors": [], "generated": datetime.now()}

    _guard("configuration export", summary, save_json_config,
           build_default_configuration(), CONFIG_DIR / "default_config.json")
    _guard("classic models", summary, run_classic_models, dirs, summary)
    _guard("isolation model", summary, run_isolation_models, dirs, summary)

    daily = _guard("data pipeline", summary, run_data_pipeline, dirs, summary, data_file)
    if daily is not None:
        fits: Optional[tuple] = _guard("parameter estimation", summary,
                                       run_parameter_estimation, daily, dirs, summary)
        if fits is not None:
            _guard("model analysis", summary, run_model_analysis,
                   daily, fits[0], fits[1], dirs, summary)

    _guard("spatial model", summary, run_spatial_models, dirs, summary)
    _guard("analysis report", summary, write_analysis_summary,
           dirs["reports"] / "analysis_summary.txt", summary)
    return summary


def main(argv=None) -> int:
    """Command-line entry point."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    summary = run_pipeline()
    if summary["errors"]:
        logger.warning("Completed with %d error(s):", len(summary["errors"]))
        for message in summary["errors"]:
            logger.warning("  %s", message)
        return 1
    logger.info("All outputs written under %s", OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
