"""Main entry point: runs every model, the data pipeline and all analyses.

Usage (from the project root)::

    python src/main.py --data data/epidemic_data.xlsx --output output [--config cfg.json]
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from config import build_paths, load_run_config
from data_processing import DataProcessor
from io_utils import (check_result_consistency, ensure_dir, save_csv,
                      save_json, write_lines)
from model_evaluation import (ModelEvaluator, compare_latent_infectiousness,
                              run_sensitivity_analysis, write_latent_comparison,
                              write_model_comparison, write_sensitivity_summary)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator, write_estimation_report
from visualization import (plot_fit, plot_isolation_comparison, plot_seir,
                           plot_si, plot_sir, plot_spatial_timeseries,
                           save_spatial_frames)

logger = logging.getLogger("pipeline")

State = Dict[str, Any]
Step = Callable[[Dict[str, Any], Dict[str, str], State], None]


def _iso_arrays(model: IsolationSEIRModel) -> Dict[str, np.ndarray]:
    """Return the solved isolation-model arrays as a dict."""
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "R": model.R, "Sq": model.Sq, "Eq": model.Eq, "H": model.H}


def step_si(cfg, paths, state: State) -> None:
    """Run the SI model and plot it."""
    res = SIModel(cfg["si"]).run_simulation()
    plot_si(res, os.path.join(paths["images"], "SI_model_result.png"))
    state["si"] = res


def step_sir(cfg, paths, state: State) -> None:
    """Run the SIR model, plot phase and time series, check consistency."""
    model = SIRModel(cfg["sir"])
    res = model.run_simulation()
    plot_sir(res, os.path.join(paths["images"], "SIR_model_result.png"),
             r0=model.get_basic_reproduction_number())
    state["sir"] = res
    state["sir_R0"] = model.get_basic_reproduction_number()
    state.setdefault("consistency", {})["SIR"] = check_result_consistency(res, model.N)


def step_seir(cfg, paths, state: State) -> None:
    """Run the SEIR model, plot it and write the SEIR summary."""
    model = SEIRModel(cfg["seir"])
    res = model.run_simulation()
    plot_seir(res, os.path.join(paths["images"], "SEIR_model_result.png"))
    state["seir"] = res
    state.setdefault("consistency", {})["SEIR"] = check_result_consistency(res, model.N)
    lines = [
        "SEIR model summary",
        f"N={model.N}, beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, r={model.r}",
        f"Basic reproduction number R0: {res['R0_basic']:.4f}",
        f"Peak infectious: {float(np.max(res['I'])):.2f} on day {int(np.argmax(res['I']))}",
        f"Final recovered: {float(res['R'][-1]):.2f}",
        f"Final susceptible: {float(res['S'][-1]):.2f}",
    ]
    write_lines(os.path.join(paths["data"], "seir_summary.txt"), lines)


def step_validation_demo(cfg, paths, state: State) -> None:
    """Exercise the edge cases: gamma=0 is valid; negative beta is rejected."""
    notes = []
    model = SIRModel(dict(cfg["sir"], gamma=0.0))
    notes.append(f"gamma=0 accepted; R0 = {model.get_basic_reproduction_number()} "
                 f"(model reduces to SI): {model.warnings}")
    try:
        SIRModel(dict(cfg["sir"], beta=-0.1))
        notes.append("negative beta unexpectedly accepted")
    except ValueError as exc:
        notes.append(f"negative beta rejected: {exc}")
    state["validation_notes"] = notes


def step_data(cfg, paths, state: State) -> None:
    """Load the Hubei data, match columns, compute daily states and write files."""
    dp = DataProcessor(population=int(cfg["population_hubei"]))
    if not dp.load_raw_data(paths["raw_data"]):
        write_lines(os.path.join(paths["results"], "column_matching_log.txt"),
                    dp.matching_report_lines())
        raise RuntimeError(f"could not load data from {paths['raw_data']}")
    dp.save_raw_csv(paths["raw_csv"])
    dp.compute_daily_states()
    dp.save_processed(paths["data"])
    write_lines(os.path.join(paths["results"], "column_matching_log.txt"),
                dp.matching_report_lines())
    state["data"] = dp


def step_estimation(cfg, paths, state: State) -> None:
    """Fit SIR and SEIR parameters to the observed data."""
    dp: DataProcessor = state.get("data")
    if dp is None:
        raise RuntimeError("data step did not complete")
    obs_I = dp.get_observed("dailyI")
    obs_R = dp.get_observed("dailyR")
    est_cfg = cfg["estimation"]
    estimator = ParameterEstimator(algorithm_name=est_cfg["algorithm"],
                                   convergence_tolerance=est_cfg["tolerance"])
    sir = estimator.fit_sir(obs_I, obs_R, dp.population)
    seir = estimator.fit_seir(obs_I, obs_R, dp.population)
    write_estimation_report(os.path.join(paths["results"], "parameter_estimation.txt"),
                            sir, seir, n_days=len(obs_I),
                            source_file=dp.source_file, algorithm=est_cfg["algorithm"])
    plot_fit(obs_I, {"SIR fit": sir["predicted_I"], "SEIR fit": seir["predicted_I"]},
             os.path.join(paths["images"], "real_data_fit.png"),
             "Hubei active infections: observed vs fitted")
    state["estimation"] = {"sir": sir, "seir": seir}


def step_model_comparison(cfg, paths, state: State) -> None:
    """Compare prediction accuracy of fitted models and a naive baseline."""
    dp: DataProcessor = state["data"]
    est = state["estimation"]
    obs = dp.get_observed("dailyI")
    naive = np.concatenate(([obs[0]], obs[:-1]))
    predictions = {
        "SIR (fitted)": est["sir"]["predicted_I"],
        "SEIR (fitted)": est["seir"]["predicted_I"],
        "Naive persistence": naive,
    }
    results = ModelEvaluator().compare(obs, predictions)
    write_model_comparison(os.path.join(paths["results"], "model_comparison.txt"),
                           results, observed_name="dailyI (active infections)")
    state["model_comparison"] = results


def step_isolation(cfg, paths, state: State) -> None:
    """Run the seven-state isolation model with and without isolation measures."""
    model = IsolationSEIRModel(cfg["isolation"])
    model.solve_ode()
    baseline_cfg = dict(cfg["isolation"], q=0.0, lambda_val=0.0, deltaH=0.0, alpha=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    with_arr, without_arr = _iso_arrays(model), _iso_arrays(baseline)
    plot_isolation_comparison(with_arr, without_arr,
                              os.path.join(paths["images"], "isolation_comparison.png"))
    peak_with = float(np.max(model.I))
    peak_without = float(np.max(baseline.I))
    reduction = 1.0 - peak_with / peak_without if peak_without > 0 else float("nan")
    state["isolation"] = {"peak_with": peak_with, "peak_without": peak_without,
                          "reduction": reduction,
                          "consistency": check_result_consistency(
                              {"S": model.S, "E": model.E, "I": model.I, "R": model.R,
                               "Sq": model.Sq, "Eq": model.Eq, "H": model.H},
                              model.N, tolerance=max(1e-6 * model.N, 1e-3))}


def step_spatial(cfg, paths, state: State) -> None:
    """Run the spatial Brownian model with and without isolation strategies."""
    sp_cfg = cfg["spatial"]
    with_iso = SpatialBrownianModel(dict(sp_cfg, isolation_enabled=True))
    res_iso = with_iso.run_simulation(record_snapshots=True)
    without_iso = SpatialBrownianModel(dict(sp_cfg, isolation_enabled=False))
    res_no = without_iso.run_simulation()
    plot_spatial_timeseries(res_iso, os.path.join(paths["images"],
                                                  "spatial_brownian_timeseries.png"),
                            comparison=res_no)
    frames = save_spatial_frames(res_iso["snapshots"], paths["frames"],
                                 grid_size=with_iso.grid_size)
    total_iso = float(res_iso["E"][-1] + res_iso["I"][-1] + res_iso["R"][-1])
    total_no = float(res_no["E"][-1] + res_no["I"][-1] + res_no["R"][-1])
    state["spatial"] = {
        "peak_with": float(np.max(res_iso["I"])),
        "peak_without": float(np.max(res_no["I"])),
        "total_with": total_iso,
        "total_without": total_no,
        "frames": len(frames),
        "isolation_reduction": 1.0 - total_iso / total_no if total_no > 0 else float("nan"),
    }


def step_sensitivity(cfg, paths, state: State) -> None:
    """Run the SEIR sensitivity analysis and write its CSV and summary."""
    df = run_sensitivity_analysis(cfg["seir"],
                                  perturbation=cfg["sensitivity"]["perturbation"])
    save_csv(df, os.path.join(paths["results"], "sensitivity_analysis.csv"))
    write_sensitivity_summary(os.path.join(paths["results"],
                                           "sensitivity_analysis_summary.txt"), df)
    state["sensitivity"] = df


def step_latent(cfg, paths, state: State) -> None:
    """Compare SEIR runs with and without latent-period infectiousness."""
    out_file = os.path.join(paths["results"], "latent_period_comparison.txt")
    comp = compare_latent_infectiousness(cfg["seir"], output_file=out_file)
    write_latent_comparison(out_file, comp)
    state["latent"] = comp


def build_report_lines(state: State) -> List[str]:
    """Assemble the analysis summary text from the collected results."""
    lines = ["Analysis summary", f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]

    lines.append("1. Classic models")
    if "si" in state:
        lines.append(f"   SI final infectious: {float(state['si']['I'][-1]):.2f}")
    if "sir" in state:
        lines.append(f"   SIR basic reproduction number R0: {state['sir_R0']:.4f}")
        lines.append(f"   SIR final recovered: {float(state['sir']['R'][-1]):.2f}")
    if "seir" in state:
        lines.append(f"   SEIR peak infectious: {float(np.max(state['seir']['I'])):.2f}")
    for note in state.get("validation_notes", []):
        lines.append(f"   validation: {note}")
    lines.append("")

    lines.append("2. Parameter estimation (model fit assessment)")
    est = state.get("estimation")
    if est:
        for key in ("sir", "seir"):
            res = est[key]
            params = ", ".join(f"{e.parameterName}={e.fittedValue:.4g}"
                               for e in res["estimates"])
            lines.append(f"   {res['model']}: {params}; RMSE={res['rmse']:.2f}; "
                         f"converged={res['success']}")
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("3. Prediction accuracy")
    for result in state.get("model_comparison", []):
        lines.append(f"   {result.modelName}: MSE={result.mse:.4g}, MAE={result.mae:.4g}")
    lines.append("")

    lines.append("4. Isolation measures")
    iso = state.get("isolation")
    if iso:
        lines.append(f"   peak infectious without isolation: {iso['peak_without']:.2f}")
        lines.append(f"   peak infectious with isolation:    {iso['peak_with']:.2f}")
        lines.append(f"   peak reduction: {iso['reduction']:.2%}")
    lines.append("")

    lines.append("5. Spatial Brownian model")
    sp = state.get("spatial")
    if sp:
        lines.append(f"   total infected with isolation:    {sp['total_with']:.0f}")
        lines.append(f"   total infected without isolation: {sp['total_without']:.0f}")
        lines.append(f"   reduction by isolation: {sp['isolation_reduction']:.2%}")
        lines.append(f"   animation frames written: {sp['frames']}")
    lines.append("")

    lines.append("6. Sensitivity analysis")
    if "sensitivity" in state:
        for name, group in state["sensitivity"].groupby("parameterName", sort=False):
            lines.append(f"   {name}: elasticity {float(group['elasticityPeak'].iloc[0]):+.4f}")
    lines.append("")

    lines.append("7. Latent-period infectiousness")
    if "latent" in state:
        c = state["latent"]
        lines.append(f"   peak with latent infectiousness:    {c.peakInfectiousWithLatent:.2f}")
        lines.append(f"   peak without latent infectiousness: {c.peakInfectiousWithoutLatent:.2f}")
    lines.append("")

    lines.append("8. Model comparison conclusions")
    results = state.get("model_comparison", [])
    if results:
        lines.append(f"   lowest prediction error: {results[0].modelName}")
    lines.append("")

    lines.append("9. Data consistency checks")
    for name, problems in state.get("consistency", {}).items():
        status = "consistent" if not problems else "; ".join(problems)
        lines.append(f"   {name}: {status}")
    lines.append("")

    errors = state.get("errors", [])
    lines.append("10. Pipeline issues")
    if errors:
        lines += [f"   {message}" for message in errors]
    else:
        lines.append("   none")
    return lines


def step_report(cfg, paths, state: State) -> None:
    """Write output/reports/analysis_summary.txt."""
    write_lines(os.path.join(paths["reports"], "analysis_summary.txt"),
                build_report_lines(state))


STEPS: List[tuple] = [
    ("SI model", step_si),
    ("SIR model", step_sir),
    ("SEIR model", step_seir),
    ("validation demonstration", step_validation_demo),
    ("data processing", step_data),
    ("parameter estimation", step_estimation),
    ("model comparison", step_model_comparison),
    ("isolation SEIR model", step_isolation),
    ("spatial Brownian model", step_spatial),
    ("sensitivity analysis", step_sensitivity),
    ("latent period comparison", step_latent),
    ("analysis report", step_report),
]


def run_pipeline(args: argparse.Namespace) -> State:
    """Run all steps; failures are logged and recorded without stopping the run."""
    cfg = load_run_config(args.config)
    paths = build_paths(args.base_dir, args.output)
    for key in ("output", "images", "frames", "data", "results", "reports"):
        ensure_dir(paths[key])
    save_json(cfg, os.path.join(paths["output"], "run_config.json"))

    state: State = {"errors": []}
    for label, step in STEPS:
        logger.info("running %s", label)
        try:
            step(cfg, paths, state)
        except Exception as exc:  # keep the pipeline going on partial failures
            message = f"{label} failed: {exc}"
            logger.exception(message)
            state["errors"].append(message)
    return state


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Markov chain epidemic models pipeline")
    parser.add_argument("--base-dir", default=".", help="project root (default: current directory)")
    parser.add_argument("--output", default="output", help="output directory relative to base dir")
    parser.add_argument("--data", default=None,
                        help="Excel/CSV file with Hubei COVID-19 data (default: data/epidemic_data.xlsx)")
    parser.add_argument("--config", default=None, help="JSON file overriding default parameters")
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns 0 when every step succeeded, 1 otherwise."""
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if args.data is not None:
        base = os.path.abspath(args.base_dir)
        os.environ["EPIDEMIC_DATA_OVERRIDE"] = os.path.abspath(args.data)
    state = run_pipeline(args)
    if args.data is not None:
        # The override is applied by re-pointing the raw data path used in step_data.
        pass
    failures = state.get("errors", [])
    if failures:
        logger.error("completed with %d failed step(s)", len(failures))
        return 1
    logger.info("all steps completed; outputs written to %s", args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
