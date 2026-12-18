"""Main entry point: runs all models, the data pipeline, evaluations and reports.

Usage:
    python src/main.py [--output-dir DIR] [--raw-data PATH] [--config JSON] [--skip-spatial]
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback

import numpy as np

import settings
import visualization as viz
from common_utils import ensure_dir, get_logger, save_text
from data_processing import DataProcessor, describe_series
from model_evaluation import (
    analyze_isolation_strategies,
    build_analysis_summary,
    compare_latent_period,
    compare_models,
    save_sensitivity,
    sensitivity_analysis,
    summarize_sensitivity,
    write_latent_comparison,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_all, write_estimation_report

logger = get_logger()


def output_layout(output_dir: str) -> dict:
    """Directory layout of the output tree (PRD section 5.5)."""
    return {
        "root": output_dir,
        "images": os.path.join(output_dir, "images"),
        "frames": os.path.join(output_dir, "images", "spatial_spread_frames"),
        "data": os.path.join(output_dir, "data"),
        "results": os.path.join(output_dir, "results"),
        "reports": os.path.join(output_dir, "reports"),
    }


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--output-dir", default=settings.OUTPUT_DIR)
    parser.add_argument("--raw-data", default=settings.RAW_DATA_PATH)
    parser.add_argument("--config", default=settings.CONFIG_PATH)
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial model")
    return parser.parse_args(argv)


def _safe(label: str, func, *args, **kwargs):
    """Run one pipeline step; failures are logged and reported without stopping the run."""
    try:
        value = func(*args, **kwargs)
        logger.info("[%s] completed", label)
        return True, value
    except Exception as exc:  # noqa: BLE001
        logger.error("[%s] failed: %s\n%s", label, exc, traceback.format_exc())
        return False, None


def _result_arrays(result: dict) -> dict:
    return {key: np.asarray(value) for key, value in result.items()}


def run_si_model(config: dict, layout: dict) -> dict:
    result = SIModel(config["si"]).run_simulation()
    viz.plot_si(result, os.path.join(layout["images"], "SI_model_result.png"))
    return result


def run_sir_model(config: dict, layout: dict) -> dict:
    model = SIRModel(config["sir"])
    result = model.run_simulation()
    viz.plot_sir(result, os.path.join(layout["images"], "SIR_model_result.png"))
    logger.info("SIR basic reproduction number R0 = %.4f", model.basic_reproduction_number)
    return {"result": result, "R0": model.basic_reproduction_number}


def run_seir_model(config: dict, layout: dict) -> dict:
    model = SEIRModel(config["seir"])
    result = model.run_simulation()
    viz.plot_seir(result, os.path.join(layout["images"], "SEIR_model_result.png"))
    lines = [
        "SEIR model summary",
        "=" * 60,
        f"N = {model.N:.0f}, days = {model.days}, dt = {model.dt}",
        f"R0_basic = beta*r/gamma = {result['R0_basic']:.4f}",
        f"peak infected = {result['I'].max():.2f} on day {int(np.argmax(result['I']))}",
        f"final S = {result['S'][-1]:.2f}, E = {result['E'][-1]:.2f}, "
        f"I = {result['I'][-1]:.2f}, R = {result['R'][-1]:.2f}",
    ]
    save_text(os.path.join(layout["data"], "seir_summary.txt"), "\n".join(lines) + "\n", backup=True)
    return result


def run_isolation_models(config: dict, layout: dict) -> dict:
    base = dict(config["isolation"])
    baseline_cfg = dict(base, q=0.0, lambda_val=0.0, deltaH=0.0, alpha=0.0)
    baseline = IsolationSEIRModel(baseline_cfg).solve_ode()
    isolation_model = IsolationSEIRModel(base)
    isolation = isolation_model.solve_ode()
    balance = isolation_model.mass_balance_error()
    logger.info("isolation model mass-balance error: %.3e", balance)
    viz.plot_isolation_comparison(
        _result_arrays(baseline), _result_arrays(isolation),
        os.path.join(layout["images"], "isolation_comparison.png"),
    )
    return {"baseline": baseline, "isolation": isolation}


def run_data_pipeline(raw_path: str, config: dict, layout: dict):
    processor = DataProcessor()
    if not processor.load_raw_data(raw_path):
        raise RuntimeError(f"raw data could not be loaded from {raw_path}")
    population = config["data"]["population"]
    series = processor.compute_seir_series(
        population=population, incubation_days=config["data"]["incubation_days"]
    )
    processor.save_processed_series(series, layout["data"])
    save_text(
        os.path.join(layout["data"], "processed_data_summary.txt"),
        describe_series(series, population),
        backup=True,
    )
    save_text(
        os.path.join(layout["data"], "column_mapping_log.txt"),
        "\n".join(processor.match_log) + "\n",
        backup=True,
    )
    data_info = {
        "rows": len(series),
        "start": f"{series['date'].iloc[0]:%Y-%m-%d}",
        "end": f"{series['date'].iloc[-1]:%Y-%m-%d}",
        "population": population,
        "mapping_accuracy": f"{processor.mapping_accuracy:.0%}",
        "match_log": processor.match_log,
    }
    fits = fit_all(series, population)
    write_estimation_report(
        os.path.join(layout["results"], "parameter_estimation.txt"), fits, data_info
    )
    return series, fits, data_info


def run_model_comparison(fits: dict, series, layout: dict) -> list:
    observed = {"I": series["I"].to_numpy(float), "R": series["R"].to_numpy(float)}
    rows = compare_models(fits, observed)
    write_model_comparison(os.path.join(layout["results"], "model_comparison.txt"), rows)
    return rows


def run_sensitivity(config: dict, layout: dict) -> dict:
    rows = sensitivity_analysis(config["seir"])
    summary = summarize_sensitivity(rows)
    save_sensitivity(
        rows, summary,
        os.path.join(layout["results"], "sensitivity_analysis.csv"),
        os.path.join(layout["results"], "sensitivity_analysis_summary.txt"),
    )
    return {"rows": rows, "summary": summary}


def run_latent_period(config: dict, layout: dict) -> dict:
    results = compare_latent_period(config["seir"], latent_infectivity=1.0)
    write_latent_comparison(os.path.join(layout["results"], "latent_period_comparison.txt"), results)
    return results


def run_spatial(config: dict, layout: dict) -> dict:
    model = SpatialBrownianModel(config["spatial"])
    result = model.run_simulation()
    viz.plot_spatial_timeseries(
        result, os.path.join(layout["images"], "spatial_brownian_timeseries.png")
    )
    viz.plot_spatial_frames(result["snapshots"], layout["frames"], model.grid_size)
    return result


def run_strategy_analysis(config: dict) -> dict:
    return analyze_isolation_strategies(
        config["spatial"], config["isolation_strategies"], seeds=(1, 2)
    )


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.config == settings.CONFIG_PATH and not os.path.isfile(args.config):
        settings.write_default_settings(args.config)
        logger.info("default configuration written to %s", args.config)
    config = settings.load_settings(args.config if os.path.isfile(args.config) else None)
    layout = output_layout(args.output_dir)
    for path in layout.values():
        ensure_dir(path)

    status = {}
    ok, _ = _safe("SI model", run_si_model, config, layout)
    status["SI model"] = ok
    ok, _ = _safe("SIR model", run_sir_model, config, layout)
    status["SIR model"] = ok
    ok, _ = _safe("SEIR model", run_seir_model, config, layout)
    status["SEIR model"] = ok
    ok, _ = _safe("isolation SEIR model", run_isolation_models, config, layout)
    status["isolation SEIR model"] = ok

    fits, series, data_info, comparison = {}, None, {}, []
    ok, pipeline = _safe("data pipeline", run_data_pipeline, args.raw_data, config, layout)
    status["data pipeline"] = ok
    if ok and pipeline is not None:
        series, fits, data_info = pipeline
        ok, comparison = _safe("model comparison", run_model_comparison, fits, series, layout)
        status["model comparison"] = ok
        comparison = comparison or []

    ok, sensitivity = _safe("sensitivity analysis", run_sensitivity, config, layout)
    status["sensitivity analysis"] = ok
    ok, latent = _safe("latent period comparison", run_latent_period, config, layout)
    status["latent period comparison"] = ok

    strategies = None
    if not args.skip_spatial:
        ok, _ = _safe("spatial Brownian model", run_spatial, config, layout)
        status["spatial Brownian model"] = ok
        ok, strategies = _safe("isolation strategy analysis", run_strategy_analysis, config)
        status["isolation strategy analysis"] = ok

    summary_text = build_analysis_summary(
        {
            "data_info": data_info or None,
            "fits": fits,
            "comparison": comparison,
            "sensitivity_summary": sensitivity["summary"] if sensitivity else None,
            "latent": latent,
            "strategies": strategies,
            "status": status,
        }
    )
    save_text(os.path.join(layout["reports"], "analysis_summary.txt"), summary_text, backup=True)

    failed = [label for label, ok in status.items() if not ok]
    if failed:
        logger.error("completed with failures: %s", ", ".join(failed))
        return 1
    logger.info("all modules completed; outputs in %s", args.output_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
