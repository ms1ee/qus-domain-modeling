"""Main entry point: runs the classic models, the data pipeline, the isolation and
spatial models, the evaluation module, and writes the analysis report.

Usage:
    python src/main.py [--seed 42] [--frame-interval 5] [--skip-spatial]
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import (  # noqa: E402
    DATA_FILE, DEFAULT_PARAMETERS, HUBEI_POPULATION, ensure_output_dirs, save_json,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_predictions, run_latent_period_comparison, run_sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    ParameterEstimator, results_to_dict, write_estimation_report,
)
from reporting import write_analysis_summary, write_seir_summary  # noqa: E402
import visualization as viz  # noqa: E402

LOGGER = logging.getLogger("epidemic")


def _guarded(name: str, summary: List[str], func, *args, **kwargs) -> Any:
    """Run a pipeline step; log and record failures so later steps still run."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # keep the pipeline running and report the failure
        LOGGER.exception("step '%s' failed", name)
        summary.append(f"{name} failed: {exc}")
        return None


def run_classic_models(paths: Dict[str, Path], summary: List[str]) -> None:
    """Run the SI, SIR and SEIR models and produce their figures."""
    si_cfg = DEFAULT_PARAMETERS["si"]
    si_result = SIModel(si_cfg).run_simulation()
    viz.plot_si_result(si_result, paths["images"] / "SI_model_result.png")
    summary.append(f"SI model: final infectious count {si_result['I'][-1]:.2f}")

    sir_model = SIRModel(DEFAULT_PARAMETERS["sir"])
    sir_result = sir_model.run_simulation()
    viz.plot_sir_result(sir_result, paths["images"] / "SIR_model_result.png")
    summary.append(f"SIR model: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}; "
                   f"peak infectious {np.max(sir_result['I']):.2f}")

    seir_cfg = DEFAULT_PARAMETERS["seir"]
    seir_model = SEIRModel(seir_cfg)
    seir_result = seir_model.run_simulation()
    viz.plot_seir_result(seir_result, paths["images"] / "SEIR_model_result.png")
    write_seir_summary(paths["data"] / "seir_summary.txt", seir_model.config, seir_result)
    summary.append(f"SEIR model: R0 = {seir_result['R0_basic']:.3f}; "
                   f"peak infectious {np.max(seir_result['I']):.2f}")


def run_data_pipeline(paths: Dict[str, Path], summary: List[str]):
    """Load the Hubei data, write standardized files and return the compartment table."""
    processor = DataProcessor(population=HUBEI_POPULATION)
    if not processor.load_raw_data(DATA_FILE):
        summary.append(f"Data loading failed for {DATA_FILE}; data-driven steps skipped.")
        return None
    processor.save_raw_csv(paths["data"] / "raw_epidemic_data.csv")
    processor.write_mapping_log(paths["results"] / "column_mapping_log.txt")
    issues = processor.check_integrity()
    processor.clean_data()
    comp = processor.compute_compartments(latent_days=5)
    processor.export_standardized(paths["data"])
    summary.append(f"Source table: {processor.source_row_count} rows x "
                   f"{processor.source_column_count} columns")
    summary.append(f"Column mapping accuracy: {processor.mapping_accuracy:.0%}")
    summary.append(f"Data integrity issues found: {len(issues)}")
    return comp


def run_estimation_and_validation(comp, paths: Dict[str, Path], summary: List[str]) -> None:
    """Fit SIR and SEIR to the data, compare predictions and write result files."""
    population = HUBEI_POPULATION
    I = comp["I"].to_numpy(dtype=float)
    R = comp["R"].to_numpy(dtype=float)
    E = comp["E"].to_numpy(dtype=float)
    estimator = ParameterEstimator(method="least_squares", tolerance=1e-8, max_iterations=200)
    sir_results = estimator.fit_sir(I, R, population)
    seir_results = estimator.fit_seir(E, I, R, population)
    write_estimation_report(
        paths["results"] / "parameter_estimation.txt", sir_results, seir_results,
        {"population": population, "days": len(I), "observed_source": "data/epidemic_data.xlsx"},
    )
    sir_p = results_to_dict(sir_results)
    seir_p = results_to_dict(seir_results)
    summary.append(f"SIR fit: beta={sir_p['beta']:.4g}, gamma={sir_p['gamma']:.4g}, "
                   f"R0={sir_p['R0_basic']:.4g}, RMSE(I)={sir_p['RMSE_I']:.4g}")
    summary.append(f"SEIR fit: beta_eff={seir_p['beta_eff']:.4g}, sigma={seir_p['sigma']:.4g}, "
                   f"gamma={seir_p['gamma']:.4g}, RMSE(I)={seir_p['RMSE_I']:.4g}")

    days = len(I) - 1
    I0 = max(float(I[0]), 1.0)
    R0 = max(float(R[0]), 0.0)
    E0 = max(float(E[0]), 0.0)
    predictions: Dict[str, np.ndarray] = {}
    try:
        sir_pred = SIRModel({
            "N": population, "beta": sir_p["beta"], "gamma": sir_p["gamma"],
            "S0": population - I0 - R0, "I0": I0, "R0": R0, "days": days, "dt": 0.1,
        }).run_simulation()
        predictions["SIR"] = sir_pred["I"]
    except ValueError as exc:
        summary.append(f"SIR prediction skipped: {exc}")
    try:
        seir_pred = SEIRModel({
            "N": population, "beta": seir_p["beta_eff"], "r": 1.0,
            "sigma": seir_p["sigma"], "gamma": seir_p["gamma"],
            "S0": population - E0 - I0 - R0, "E0": E0, "I0": I0, "R0": R0,
            "days": days, "dt": 0.1,
        }).run_simulation()
        predictions["SEIR"] = seir_pred["I"]
    except ValueError as exc:
        summary.append(f"SEIR prediction skipped: {exc}")
    predictions["Previous-day baseline"] = np.concatenate([[I[0]], I[:-1]])

    metrics = compare_predictions(I, predictions, paths["results"] / "model_comparison.txt")
    viz.plot_prediction_fit(np.arange(len(I)), I, {k: v for k, v in predictions.items()
                                                   if k != "Previous-day baseline"},
                            paths["images"] / "model_fit.png")
    for name, vals in metrics.items():
        summary.append(f"Prediction accuracy {name}: MSE={vals['MSE']:.4g}, MAE={vals['MAE']:.4g}")


def run_isolation_model(paths: Dict[str, Path], summary: List[str]) -> None:
    """Run the isolation SEIR model with and without isolation and compare."""
    cfg = dict(DEFAULT_PARAMETERS["isolation_seir"])
    isolated = IsolationSEIRModel(cfg)
    isolated.solve_ode()
    baseline = IsolationSEIRModel({**cfg, "q": 0.0})
    baseline.solve_ode()

    def as_dict(model: IsolationSEIRModel) -> Dict[str, np.ndarray]:
        return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
                "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}

    viz.plot_isolation_comparison(as_dict(baseline), as_dict(isolated),
                                  paths["images"] / "isolation_comparison.png")
    summary.append(f"Isolation model peak infectious: with isolation {isolated.peak_infected():.2f}, "
                   f"without {baseline.peak_infected():.2f}")
    summary.append(f"Isolation model final recovered: with isolation {isolated.R[-1]:.2f}, "
                   f"without {baseline.R[-1]:.2f}")


def run_spatial_model(paths: Dict[str, Path], summary: List[str], frame_interval: int) -> None:
    """Run the spatial Brownian model with and without isolation strategies."""
    cfg = dict(DEFAULT_PARAMETERS["spatial"])
    grid = float(cfg["grid_size"])
    frame_interval = max(1, int(frame_interval))

    def snapshot(day: int, individuals: List[Any]) -> None:
        if day % frame_interval == 0:
            viz.save_spatial_frame(individuals, day, grid,
                                   paths["spatial_frames"] / f"frame_{day}.png")

    with_iso = SpatialBrownianModel(cfg).run_simulation(snapshot_callback=snapshot)
    without_iso = SpatialBrownianModel({**cfg, "v1": 0.0, "v2": 0.0}).run_simulation()
    viz.plot_spatial_timeseries({"with isolation": with_iso, "without isolation": without_iso},
                                paths["images"] / "spatial_brownian_timeseries.png")
    summary.append(f"Spatial model peak infectious: with isolation {with_iso['I'].max()}, "
                   f"without isolation {without_iso['I'].max()}")
    summary.append(f"Spatial model total infections: with isolation "
                   f"{int(with_iso['new_infections'].sum())}, without isolation "
                   f"{int(without_iso['new_infections'].sum())}")


def run_evaluation(paths: Dict[str, Path], summary: List[str]) -> None:
    """Sensitivity analysis and latent-period comparison on the SEIR model."""
    base = DEFAULT_PARAMETERS["seir"]
    run_sensitivity_analysis(base, paths["results"] / "sensitivity_analysis.csv",
                             paths["results"] / "sensitivity_analysis_summary.txt")
    summary.append("Sensitivity analysis written to results/sensitivity_analysis.csv")
    latent = run_latent_period_comparison(base, paths["results"] / "latent_period_comparison.txt")
    summary.append(f"Latent-period comparison: peak infected with infectious E "
                   f"{latent[0]['peakInfected']:.2f}, without {latent[1]['peakInfected']:.2f}")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Epidemic Markov chain and Brownian motion models")
    parser.add_argument("--seed", type=int, default=42, help="random seed for the spatial model")
    parser.add_argument("--frame-interval", type=int, default=5,
                        help="days between saved spatial animation frames")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial model")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the full project pipeline and return a process exit code."""
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    paths = ensure_output_dirs()
    np.random.seed(args.seed)
    save_json(DEFAULT_PARAMETERS, paths["config"] / "model_parameters.json")

    summary: List[str] = []
    _guarded("classic models", summary, run_classic_models, paths, summary)
    comp = _guarded("data pipeline", summary, run_data_pipeline, paths, summary)
    if comp is not None:
        _guarded("parameter estimation", summary, run_estimation_and_validation,
                 comp, paths, summary)
    _guarded("isolation model", summary, run_isolation_model, paths, summary)
    if not args.skip_spatial:
        _guarded("spatial model", summary, run_spatial_model, paths, summary,
                 args.frame_interval)
    _guarded("evaluation", summary, run_evaluation, paths, summary)

    sections = [
        ("Model fit assessment", [line for line in summary if "fit" in line.lower()
                                  or "R0" in line]),
        ("Parameter estimation results", [line for line in summary if "fit:" in line]),
        ("Prediction accuracy analysis", [line for line in summary if "accuracy" in line.lower()
                                          or "skipped" in line.lower()]),
        ("Sensitivity analysis results", [line for line in summary if "sensitivity" in line.lower()
                                          or "latent" in line.lower()]),
        ("Model comparison conclusions", [line for line in summary if "isolation" in line.lower()
                                          or "spatial" in line.lower()]),
        ("All step messages", summary),
    ]
    write_analysis_summary(paths["reports"] / "analysis_summary.txt", sections)
    LOGGER.info("pipeline finished; outputs written to %s", paths["output"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
