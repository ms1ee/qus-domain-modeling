"""Main entry point: runs every model, the data pipeline and the analyses.

Usage (from the project root):
    python src/main.py [--config configs/model_config.json] [--data data/epidemic_data.xlsx]
                       [--skip-spatial] [--write-default-config] [--log-level INFO]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from config import (
    DEFAULT_CONFIG_PATH,
    FRAMES_DIR,
    IMAGES_DIR,
    PROCESSED_DIR,
    RAW_DATA_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_output_dirs,
    get_default_config,
    load_config,
    save_config,
)
from data_processing import DataProcessor
from model_evaluation import (
    latent_period_comparison,
    model_comparison,
    save_sensitivity_outputs,
    sensitivity_analysis,
    write_latent_period_comparison,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_sir, write_estimation_report
from reporting import write_analysis_summary, write_seir_summary
from validation import check_conservation
from visualization import (
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_frames,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")

FRAME_INTERVAL = 5


def _run_step(name: str, func: Callable[..., Any], *args) -> tuple:
    """Run one pipeline step, logging failures instead of aborting the whole program."""
    try:
        value = func(*args)
        logger.info("Step '%s' finished", name)
        return True, value
    except Exception as exc:  # orchestration boundary: log and continue
        logger.exception("Step '%s' failed: %s", name, exc)
        return False, None


def _epidemic_metrics(time, S, I, population) -> Dict[str, float]:
    idx = int(np.argmax(I))
    return {
        "peak_infected": float(I[idx]),
        "peak_day": float(time[idx]),
        "total_infected": float(population - S[-1]),
    }


def run_si_model(cfg: dict) -> dict:
    model = SIModel(cfg["si"])
    result = model.run_simulation()
    if not check_conservation(model.N, [result["S"], result["I"]]):
        logger.warning("SI compartments do not conserve the population")
    plot_si(result, IMAGES_DIR / "SI_model_result.png")
    return result


def run_sir_model(cfg: dict) -> dict:
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    if not check_conservation(model.N, [result["S"], result["I"], result["R"]]):
        logger.warning("SIR compartments do not conserve the population")
    plot_sir(result, IMAGES_DIR / "SIR_model_result.png", r0=model.basic_reproduction_number)
    return result


def run_seir_model(cfg: dict) -> dict:
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    if not check_conservation(model.N, [result["S"], result["E"], result["I"], result["R"]]):
        logger.warning("SEIR compartments do not conserve the population")
    plot_seir(result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(PROCESSED_DIR / "seir_summary.txt", result, cfg["seir"])
    return result


def run_data_pipeline(cfg: dict, data_path: Path) -> Optional[Dict[str, np.ndarray]]:
    processor = DataProcessor(
        population=cfg["data"]["population"],
        incubation_lag=cfg["data"]["incubation_lag"],
    )
    if not processor.load_raw_data(data_path):
        raise RuntimeError(f"cannot load raw data from {data_path}")
    processor.preprocess()
    processor.validate_processed()
    processor.save_processed()
    return processor.get_series()


def run_estimation(cfg: dict, series: Dict[str, np.ndarray]) -> List[dict]:
    population = cfg["data"]["population"]
    fit_s = fit_sir(series["I"], series["R"], population)
    fit_e = fit_seir(series["I"], series["R"], population, float(series["E"][0]))
    results = [fit_s, fit_e]
    write_estimation_report(results, RESULTS_DIR / "parameter_estimation.txt")
    return results


def run_evaluation(cfg: dict, series: Dict[str, np.ndarray]) -> dict:
    eval_cfg = cfg["evaluation"]
    population = cfg["data"]["population"]
    df, indices = sensitivity_analysis(cfg["sir"], cfg["seir"])
    save_sensitivity_outputs(
        df, indices,
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    comparison = model_comparison(
        series["I"], series["R"], series["E"], population,
        holdout_fraction=eval_cfg["holdout_fraction"],
    )
    write_model_comparison(comparison, RESULTS_DIR / "model_comparison.txt")
    latent = latent_period_comparison(cfg["seir"], eval_cfg["relative_infectiousness"])
    write_latent_period_comparison(latent, RESULTS_DIR / "latent_period_comparison.txt")
    return {"sensitivity_indices": indices, "comparison": comparison, "latent": latent}


def run_isolation(cfg: dict) -> dict:
    base = cfg["isolation_seir"]
    with_iso = IsolationSEIRModel(base)
    with_iso.solve_ode()
    no_cfg = dict(base)
    no_cfg.update({"q": 0.0, "alpha": 0.0, "lambda_val": 0.0, "deltaH": 0.0})
    no_iso = IsolationSEIRModel(no_cfg)
    no_iso.solve_ode()
    d_with = with_iso.to_dict()
    d_no = no_iso.to_dict()
    plot_isolation_comparison(d_no, d_with, IMAGES_DIR / "isolation_comparison.png")
    return {
        "no_isolation": _epidemic_metrics(d_no["time"], d_no["S"], d_no["I"], no_iso.N),
        "isolation": _epidemic_metrics(d_with["time"], d_with["S"], d_with["I"], with_iso.N),
        "population": with_iso.N,
    }


def run_spatial(cfg: dict) -> dict:
    spatial_cfg = dict(cfg["spatial"])
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation(record_frames=True, frame_interval=FRAME_INTERVAL)
    plot_spatial_frames(result["snapshots"], model.grid_size, FRAMES_DIR)
    plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    strategies = {
        "no_isolation": (0.0, 0.0),
        "exposed_isolation_only": (spatial_cfg["v1"], 0.0),
        "infectious_isolation_only": (0.0, spatial_cfg["v2"]),
        "combined_isolation": (spatial_cfg["v1"], spatial_cfg["v2"]),
    }
    metrics = {}
    for name, (v1, v2) in strategies.items():
        cfg_s = dict(spatial_cfg)
        cfg_s["v1"] = v1
        cfg_s["v2"] = v2
        sim = SpatialBrownianModel(cfg_s)
        res = sim.run_simulation()
        metrics[name] = _epidemic_metrics(res["time"], res["S"], res["I"], sim.num_individuals)
    return {"history": result, "strategies": metrics}


def _fmt(value) -> str:
    try:
        return f"{float(value):.4g}"
    except (TypeError, ValueError):
        return "n/a"


def run_report(cfg: dict, results: Dict[str, Any]) -> Path:
    sections = []

    fit_lines = []
    si = results.get("si")
    sir = results.get("sir")
    seir = results.get("seir")
    if si is not None:
        fit_lines.append(
            f"SI model: final susceptible {_fmt(si['S'][-1])}, final infected {_fmt(si['I'][-1])}."
        )
    if sir is not None:
        peak = _epidemic_metrics(np.arange(len(sir["I"])), sir["S"], sir["I"], cfg["sir"]["N"])
        r0 = cfg["sir"]["beta"] / cfg["sir"]["gamma"]
        fit_lines.append(
            f"SIR model: R0 = {_fmt(r0)}, peak infected {_fmt(peak['peak_infected'])} "
            f"on day {_fmt(peak['peak_day'])}, final recovered {_fmt(sir['R'][-1])}."
        )
    if seir is not None:
        fit_lines.append(
            f"SEIR model: R0 = {_fmt(seir['R0_basic'])}, peak infected "
            f"{_fmt(np.max(seir['I']))}, final recovered {_fmt(seir['R'][-1])}."
        )
    if fit_lines:
        sections.append(("Model fit assessment", fit_lines))

    estimation_lines = []
    for fit in results.get("fits") or []:
        for name, value in fit["parameters"].items():
            se = fit["std_errors"].get(name, float("nan"))
            estimation_lines.append(f"{fit['model']} {name} = {_fmt(value)} +/- {_fmt(se)}")
        estimation_lines.append(
            f"{fit['model']} RMSE(I) = {_fmt(fit['rmse_I'])}, RMSE(R) = {_fmt(fit['rmse_R'])}"
        )
    if estimation_lines:
        sections.append(("Parameter estimation results", estimation_lines))

    evaluation = results.get("evaluation")
    if evaluation:
        comp = evaluation["comparison"]
        acc_lines = [f"Holdout split at observation {comp['split']} of {comp['n']}."]
        for name, m in comp["holdout"].items():
            acc_lines.append(
                f"{name}: MSE(I)={_fmt(m['mse_I'])}, MAE(I)={_fmt(m['mae_I'])}, "
                f"MSE(R)={_fmt(m['mse_R'])}, MAE(R)={_fmt(m['mae_R'])}"
            )
        sections.append(("Prediction accuracy analysis", acc_lines))

        indices = evaluation["sensitivity_indices"]
        sens_lines = [
            f"{row.model} {row.parameter} {row.metric}: S = {_fmt(row.index)}"
            for row in indices.itertuples(index=False)
        ]
        sections.append(("Sensitivity analysis results", sens_lines))

        latent = evaluation["latent"]
        conclusion = [
            f"Best model on holdout data: {comp['best_model_holdout']}.",
            f"Latent infectiousness changes the peak infected by "
            f"{_fmt(latent['with_latent_infectiousness']['peak_infected'] - latent['without_latent_infectiousness']['peak_infected'])}.",
        ]
        sections.append(("Model comparison conclusions", conclusion))

    isolation = results.get("isolation")
    spatial = results.get("spatial")
    effect_lines = []
    if isolation:
        no_iso = isolation["no_isolation"]["peak_infected"]
        with_iso = isolation["isolation"]["peak_infected"]
        reduction = 100.0 * (no_iso - with_iso) / no_iso if no_iso else float("nan")
        effect_lines.append(
            f"Seven-state model peak infected: {_fmt(no_iso)} without isolation, "
            f"{_fmt(with_iso)} with isolation ({_fmt(reduction)}% reduction)."
        )
    if spatial:
        for name, m in spatial["strategies"].items():
            effect_lines.append(
                f"Spatial model {name}: peak infected {_fmt(m['peak_infected'])}, "
                f"total infected {_fmt(m['total_infected'])}."
            )
    if effect_lines:
        sections.append(("Isolation effect analysis", effect_lines))

    if not sections:
        sections.append(("Status", ["No results were produced; see the log for details."]))
    return write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Infectious disease Markov chain and Brownian motion models.")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--data", default=str(RAW_DATA_PATH), help="Excel file with Hubei data")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial Brownian model")
    parser.add_argument("--write-default-config", action="store_true",
                        help="write the default configuration to configs/model_config.json")
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    ensure_output_dirs()
    if args.write_default_config:
        save_config(get_default_config(), DEFAULT_CONFIG_PATH)
        logger.info("Default configuration written to %s", DEFAULT_CONFIG_PATH)
    try:
        cfg = load_config(args.config)
    except ValueError as exc:
        logger.error("%s", exc)
        return 1

    failures: List[str] = []

    def step(name: str, func: Callable[..., Any], *fargs):
        ok, value = _run_step(name, func, *fargs)
        if not ok:
            failures.append(name)
        return value

    results: Dict[str, Any] = {}
    results["si"] = step("SI model", run_si_model, cfg)
    results["sir"] = step("SIR model", run_sir_model, cfg)
    results["seir"] = step("SEIR model", run_seir_model, cfg)
    series = step("data pipeline", run_data_pipeline, cfg, Path(args.data))
    if series is not None:
        results["fits"] = step("parameter estimation", run_estimation, cfg, series)
        results["evaluation"] = step("model evaluation", run_evaluation, cfg, series)
    else:
        logger.warning("Skipping parameter estimation and evaluation: no processed data")
    results["isolation"] = step("isolation model", run_isolation, cfg)
    if not args.skip_spatial:
        results["spatial"] = step("spatial model", run_spatial, cfg)
    step("report", run_report, cfg, results)

    if failures:
        logger.error("Completed with failed steps: %s", ", ".join(failures))
        return 1
    logger.info("All steps completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
