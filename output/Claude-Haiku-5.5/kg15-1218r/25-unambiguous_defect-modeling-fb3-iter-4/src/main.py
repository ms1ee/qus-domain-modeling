"""Main entry point: runs every model, the data analysis and the report writers.

Run from the project root with:
    python src/main.py [--config config/model_parameters.json] [--data-file PATH]

Outputs are written below ``output/`` (images, data, results, reports).
Each stage is isolated so that a failure in one stage is logged and the
remaining stages still run.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import sys
from pathlib import Path
from typing import Optional

import numpy as np

from config import load_config, save_config
from data_processing import DataProcessor
from model_evaluation import (
    compare_latent_infectiousness,
    evaluate_models,
    run_sensitivity_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import DEFAULT_STRATEGIES, SpatialBrownianModel
from parameter_estimation import fit_seir, fit_si, fit_sir
from reporting import (
    write_analysis_summary,
    write_latent_comparison,
    write_model_comparison,
    write_parameter_estimation,
    write_seir_summary,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from visualization import (
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_frames,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def build_paths(root: Path, data_file: Optional[str] = None, output_dir: Optional[str] = None) -> dict:
    """Return every input and output location used by the program."""
    output = Path(output_dir) if output_dir else root / "output"
    return {
        "root": root,
        "input_excel": Path(data_file) if data_file else root / "data" / "epidemic_data.xlsx",
        "config": root / "config" / "model_parameters.json",
        "output": output,
        "images": output / "images",
        "frames": output / "images" / "spatial_spread_frames",
        "data": output / "data",
        "results": output / "results",
        "reports": output / "reports",
    }


def ensure_output_dirs(paths: dict) -> None:
    """Create the output folder structure."""
    for key in ("output", "images", "frames", "data", "results", "reports"):
        paths[key].mkdir(parents=True, exist_ok=True)


def run_stage(name: str, func, *args):
    """Run one pipeline stage; log and swallow exceptions so other stages continue."""
    logger.info("=== %s ===", name)
    try:
        return func(*args)
    except Exception:
        logger.exception("Stage '%s' failed", name)
        return None


# ----------------------------------------------------------------- classic models
def run_si_stage(config: dict, paths: dict) -> dict:
    result = SIModel(config["si"]).run_simulation()
    plot_si_result(result, paths["images"] / "SI_model_result.png")
    logger.info("SI: final infectious count %.2f", result["I"][-1])
    return result


def sir_edge_case_messages(base: dict) -> list:
    """Exercise unusual SIR parameters; each one must be rejected cleanly."""
    cases = {
        "zero recovery rate (gamma = 0)": {"gamma": 0.0},
        "negative transmission rate (beta = -0.05)": {"beta": -0.05},
    }
    messages = []
    for label, override in cases.items():
        try:
            SIRModel(dict(base, **override)).run_simulation()
            messages.append(f"{label}: accepted")
        except ValueError as exc:
            messages.append(f"{label}: rejected ({exc})")
            logger.warning("SIR edge case %s rejected: %s", label, exc)
    return messages


def run_sir_stage(config: dict, paths: dict) -> dict:
    model = SIRModel(config["sir"])
    result = model.run_simulation()
    plot_sir_result(result, paths["images"] / "SIR_model_result.png")
    logger.info("SIR: R0 = beta/gamma = %.3f", model.basic_reproduction_number)
    return {
        "result": result,
        "model": model,
        "edge_cases": sir_edge_case_messages(config["sir"]),
    }


def run_seir_stage(config: dict, paths: dict) -> dict:
    model = SEIRModel(config["seir"])
    result = model.run_simulation()
    plot_seir_result(result, paths["images"] / "SEIR_model_result.png")
    write_seir_summary(result, model, paths["data"] / "seir_summary.txt")
    logger.info("SEIR: R0_basic = %.3f", result["R0_basic"])
    return {"result": result, "model": model}


# --------------------------------------------------------------- isolation model
def run_isolation_stage(config: dict, paths: dict) -> dict:
    base = config["isolation_seir"]
    with_isolation = IsolationSEIRModel(base)
    isolation = with_isolation.solve_ode()
    without = IsolationSEIRModel(dict(base, q=0.0))
    baseline = without.solve_ode()
    plot_isolation_comparison(baseline, isolation, paths["images"] / "isolation_comparison.png")
    stats = {
        "peak_I_without": float(baseline["I"].max()),
        "peak_I_with": float(isolation["I"].max()),
        "final_R_without": float(baseline["R"][-1]),
        "final_R_with": float(isolation["R"][-1]),
    }
    logger.info("Isolation: peak I %.2f -> %.2f", stats["peak_I_without"], stats["peak_I_with"])
    return {"baseline": baseline, "isolation": isolation, "stats": stats}


# ---------------------------------------------------------------- real data
def run_data_stage(config: dict, paths: dict) -> Optional[dict]:
    source = paths["input_excel"]
    if source.is_file():
        paths["data"].mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, paths["data"] / "epidemic_data_backup.xlsx")
    processor = DataProcessor()
    if not processor.load_raw_data(source):
        logger.warning("Real data unavailable; data-driven stages are skipped")
        write_analysis_summary(paths["reports"] / "data_match_log.txt",
                               [("Data field matching log", processor.match_log or ["no log"])])
        return None
    write_analysis_summary(paths["reports"] / "data_match_log.txt",
                           [("Data field matching log", processor.match_log)])
    population = float(config["data"]["population"])
    compartments = processor.compute_compartments(
        population, int(config["data"]["exposed_window_days"]))
    processor.export_compartment_files(compartments, paths["data"])
    issues = processor.check_integrity()
    return {"processor": processor, "compartments": compartments,
            "population": population, "issues": issues}


def run_estimation_stage(bundle: dict, config: dict, paths: dict) -> dict:
    comp = bundle["compartments"]
    population = bundle["population"]
    observed_E = comp["E"].to_numpy(dtype=float)
    observed_I = comp["I"].to_numpy(dtype=float)
    observed_R = comp["R"].to_numpy(dtype=float)
    configured = config["data"]["estimation_method"]
    if configured not in ("least_squares", "nelder_mead"):
        logger.warning("Unknown estimation method %s; using least_squares", configured)
        configured = "least_squares"

    all_results = []
    for method in ("least_squares", "nelder_mead"):
        for fitter in (
            lambda m: fit_si(observed_I, population, m),
            lambda m: fit_sir(observed_I, observed_R, population, m),
            lambda m: fit_seir(observed_E, observed_I, observed_R, population, m),
        ):
            try:
                all_results.append(fitter(method))
            except Exception:
                logger.exception("Parameter fit failed for method %s", method)
    write_parameter_estimation(all_results, paths["results"] / "parameter_estimation.txt",
                               population, configured)
    chosen = {r.model: r for r in all_results if r.method == configured}

    predictions = {}
    if "SI" in chosen:
        predictions["SI"] = {"I": chosen["SI"].fitted["I"]}
    if "SIR" in chosen:
        predictions["SIR"] = {"I": chosen["SIR"].fitted["I"], "R": chosen["SIR"].fitted["R"]}
    if "SEIR" in chosen:
        predictions["SEIR"] = {"I": chosen["SEIR"].fitted["I"], "R": chosen["SEIR"].fitted["R"]}
    evaluation = None
    if predictions:
        evaluation = evaluate_models({"I": observed_I, "R": observed_R}, predictions)
        write_model_comparison(evaluation, paths["results"] / "model_comparison.txt")
    return {"results": all_results, "chosen": chosen, "evaluation": evaluation,
            "configured": configured}


# ------------------------------------------------------------ analysis stages
def run_sensitivity_stage(config: dict, paths: dict) -> list:
    ratio = float(config["sensitivity"]["perturbation_ratio"])
    rows = run_sensitivity_analysis(config["seir"], ratio)
    write_sensitivity_csv(rows, paths["results"] / "sensitivity_analysis.csv")
    write_sensitivity_summary(rows, ratio, paths["results"] / "sensitivity_analysis_summary.txt")
    return rows


def run_latent_stage(config: dict, paths: dict):
    comparison = compare_latent_infectiousness(config["seir"], latent_factor=1.0)
    write_latent_comparison(comparison, paths["results"] / "latent_period_comparison.txt")
    return comparison


def run_spatial_stage(config: dict, paths: dict) -> dict:
    base = config["spatial"]
    results = {}
    for strategy in DEFAULT_STRATEGIES:
        cfg = strategy.apply_to(base)
        logger.info("Spatial run with strategy %s", strategy.name)
        results[strategy.name] = SpatialBrownianModel(cfg).run_simulation()

    primary = "standard_isolation"
    primary_result = results[primary]
    grid_size = float(base["grid_size"])
    frame_paths = plot_spatial_frames(primary_result["frames"], grid_size, paths["frames"])
    plot_spatial_timeseries(results, primary, paths["images"] / "spatial_brownian_timeseries.png")
    logger.info("Saved %d spatial frames", len(frame_paths))
    return {"results": results, "primary": primary, "frames": frame_paths}


# ------------------------------------------------------------- report writing
def _fit_lines(stage: Optional[dict], data: Optional[dict]) -> list:
    lines = []
    if stage is None:
        lines.append("Classic model simulations were not completed.")
    else:
        si = stage["si"]
        lines.append(f"SI: final infectious count = {si['I'][-1]:.2f}")
        sir = stage["sir"]
        lines.append(f"SIR: R0 = beta/gamma = {sir['model'].basic_reproduction_number:.3f}, "
                     f"final removed = {sir['result']['R'][-1]:.2f}")
        seir = stage["seir"]
        lines.append(f"SEIR: R0_basic = {seir['result']['R0_basic']:.3f}, "
                     f"peak I = {seir['result']['I'].max():.2f}")
        for message in sir["edge_cases"]:
            lines.append(f"SIR edge case: {message}")
    if data is None:
        lines.append("Data-based fit assessment: real data unavailable.")
    else:
        for issue in data["issues"]:
            lines.append(f"Data check: {issue}")
    return lines


def _estimation_lines(estimation: Optional[dict]) -> list:
    if not estimation:
        return ["Parameter estimation not available."]
    lines = []
    for model in ("SI", "SIR", "SEIR"):
        result = estimation["chosen"].get(model)
        if result is None:
            lines.append(f"{model}: fit not available")
            continue
        params = ", ".join(f"{k} = {v:.5f}" for k, v in result.parameters.items())
        lines.append(f"{model} ({estimation['configured']}): {params}; RMSE = {result.rmse:.2f}")
    return lines


def _prediction_lines(estimation: Optional[dict]) -> list:
    if not estimation or not estimation.get("evaluation"):
        return ["Prediction accuracy not available."]
    evaluation = estimation["evaluation"]
    lines = [f"{row['model']} {row['channel']}: MSE = {row['mse']:.2f}, MAE = {row['mae']:.2f}"
             for row in evaluation.rows]
    lines.append(f"Best model by mean MSE: {evaluation.best_model_name}")
    return lines


def _sensitivity_lines(rows: Optional[list]) -> list:
    if not rows:
        return ["Sensitivity analysis not available."]
    ranking = {}
    for row in rows:
        if row["parameter"] != "baseline":
            ranking.setdefault(row["parameter"], []).append(abs(row["peak_sensitivity_index"]))
    ordered = sorted(ranking.items(), key=lambda kv: -float(np.mean(kv[1])))
    return [f"{name}: mean |peak sensitivity index| = {float(np.mean(vals)):.3f}"
            for name, vals in ordered]


def _comparison_lines(latent) -> list:
    if latent is None:
        return ["Latent period comparison not available."]
    return [f"Outcome difference from latent transmission (final size) = "
            f"{latent.outcome_difference:.2f}"]


def _spatial_lines(spatial: Optional[dict]) -> list:
    if not spatial:
        return ["Spatial simulation not available."]
    results = spatial["results"]
    base_total = results["no_isolation"]["S"][0] - results["no_isolation"]["S"][-1]
    lines = []
    for name, res in results.items():
        total = res["S"][0] - res["S"][-1]
        reduction = 0.0 if base_total == 0 else 100.0 * (1.0 - total / base_total)
        lines.append(f"{name}: peak I = {res['I'].max():.0f}, total infections = {total:.0f}, "
                     f"reduction vs no isolation = {reduction:.1f}%")
    return lines


def write_report_stage(paths: dict, classic, data, estimation, sensitivity,
                       latent, spatial) -> str:
    sections = [
        ("1. Model fit assessment", _fit_lines(classic, data)),
        ("2. Parameter estimation results", _estimation_lines(estimation)),
        ("3. Prediction accuracy analysis", _prediction_lines(estimation)),
        ("4. Sensitivity analysis results", _sensitivity_lines(sensitivity)),
        ("5. Latent period comparison", _comparison_lines(latent)),
        ("6. Spatial isolation inhibition", _spatial_lines(spatial)),
    ]
    if estimation and estimation.get("evaluation"):
        sections.append(("7. Model comparison conclusion",
                         [f"The best predictive model is {estimation['evaluation'].best_model_name}."]))
    return write_analysis_summary(paths["reports"] / "analysis_summary.txt", sections)


# ---------------------------------------------------------------- entry point
def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Infectious disease Markov chain models")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--data-file", default=None, help="Excel data file override")
    parser.add_argument("--output-dir", default=None, help="output directory override")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    paths = build_paths(PROJECT_ROOT, args.data_file, args.output_dir)
    ensure_output_dirs(paths)
    config_path = Path(args.config) if args.config else paths["config"]
    config = load_config(config_path)
    save_config(config, paths["reports"] / "run_config.json")

    classic_si = run_stage("SI model", run_si_stage, config, paths)
    classic_sir = run_stage("SIR model", run_sir_stage, config, paths)
    classic_seir = run_stage("SEIR model", run_seir_stage, config, paths)
    classic = None
    if classic_si is not None and classic_sir is not None and classic_seir is not None:
        classic = {"si": classic_si, "sir": classic_sir, "seir": classic_seir}

    run_stage("Isolation SEIR model", run_isolation_stage, config, paths)
    bundle = run_stage("Data processing", run_data_stage, config, paths)
    estimation = None
    if bundle is not None:
        estimation = run_stage("Parameter estimation", run_estimation_stage,
                               bundle, config, paths)
    sensitivity = run_stage("Sensitivity analysis", run_sensitivity_stage, config, paths)
    latent = run_stage("Latent period comparison", run_latent_stage, config, paths)
    spatial = run_stage("Spatial Brownian model", run_spatial_stage, config, paths)
    run_stage("Analysis report", write_report_stage, paths, classic,
              bundle, estimation, sensitivity, latent, spatial)
    logger.info("Pipeline finished; outputs in %s", paths["output"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
