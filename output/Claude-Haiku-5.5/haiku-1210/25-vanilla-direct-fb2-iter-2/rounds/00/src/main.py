"""Main entry point: runs all models, real-data processing, estimation, evaluation and reporting.

Usage (from the project root):  python src/main.py
"""
import json
import logging
import os
import sys
import time

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

import config as cfg  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_latent_infectiousness, evaluate_predictions,  # noqa: E402
                              persistence_forecast, run_sensitivity_analysis,
                              write_analysis_summary, write_latent_comparison,
                              write_lines, write_model_comparison,
                              write_sensitivity_summary, check_conservation)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import estimate_parameters, write_estimation_report  # noqa: E402
import visualization as viz  # noqa: E402

logger = logging.getLogger("main")


def ensure_directories():
    """Create all input/output directories used by the program."""
    for directory in (cfg.DATA_DIR, cfg.CONFIG_DIR, cfg.OUTPUT_DIR, cfg.IMAGE_DIR,
                      cfg.FRAME_DIR, cfg.PROCESSED_DIR, cfg.RESULT_DIR, cfg.REPORT_DIR):
        os.makedirs(directory, exist_ok=True)


def save_parameter_config():
    """Save the default model parameters as a JSON configuration file."""
    payload = {
        "SI": cfg.SI_DEFAULTS,
        "SIR": cfg.SIR_DEFAULTS,
        "SEIR": cfg.SEIR_DEFAULTS,
        "ISOLATION_SEIR": cfg.ISOLATION_DEFAULTS,
        "SPATIAL": cfg.SPATIAL_DEFAULTS,
        "HUBEI_POPULATION": cfg.HUBEI_POPULATION,
        "LATENT_DAYS": cfg.LATENT_DAYS,
    }
    os.makedirs(cfg.CONFIG_DIR, exist_ok=True)
    with open(cfg.PARAMETER_JSON_PATH, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    logger.info("Parameter configuration saved to %s", cfg.PARAMETER_JSON_PATH)


def demonstrate_sir_edge_cases():
    """Feed invalid SIR configurations to the validator and report the messages."""
    cases = {
        "gamma = 0": {"gamma": 0},
        "negative beta": {"beta": -0.1},
        "abnormal initial condition": {"S0": -5},
        "incorrect time parameter": {"days": -3},
        "abnormal population": {"N": 0},
    }
    messages = []
    for name, override in cases.items():
        try:
            SIRModel(override)
            messages.append(f"{name}: NOT rejected (unexpected)")
        except ValueError as exc:
            messages.append(f"{name}: rejected -> {exc}")
            logger.info("Edge case '%s' rejected: %s", name, exc)
    return messages


def write_seir_summary(path, model, result):
    """Write a short text summary of the SEIR simulation."""
    I = result["I"]
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Population N: {model.N:.0f}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious count: {I.max():.2f} on day {int(np.argmax(I))}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final exposed: {result['E'][-1]:.2f}",
        f"Final infectious: {result['I'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Final epidemic size fraction: {result['R'][-1] / model.N:.4f}",
    ]
    write_lines(path, lines)


# ---------------------------------------------------------------------------
# Pipeline stages. Each stage stores its results in the shared context `ctx`.
# ---------------------------------------------------------------------------
def stage_si(ctx):
    model = SIModel()
    res = model.run_simulation()
    ok, dev = check_conservation(res, model.N, ["S", "I"])
    logger.info("SI conservation check: ok=%s deviation=%.2e", ok, dev)
    viz.plot_si_model(res, cfg.SI_FIGURE)
    ctx["SI"] = {"final_S": float(res["S"][-1]), "final_I": float(res["I"][-1]),
                 "peak_I": float(res["I"].max())}


def stage_sir(ctx):
    for line in demonstrate_sir_edge_cases():
        logger.info("SIR validation: %s", line)
    ctx["sir_edge_cases"] = demonstrate_sir_edge_cases()
    model = SIRModel()
    res = model.run_simulation()
    viz.plot_sir_model(res, cfg.SIR_FIGURE)
    ctx["SIR"] = {"R0": model.basic_reproduction_number,
                  "peak_I": float(res["I"].max()),
                  "final_R": float(res["R"][-1])}


def stage_seir(ctx):
    model = SEIRModel()
    res = model.run_simulation()
    viz.plot_seir_model(res, cfg.SEIR_FIGURE)
    write_seir_summary(cfg.SEIR_SUMMARY_PATH, model, res)
    ctx["SEIR"] = {"R0": res["R0_basic"], "peak_I": float(res["I"].max())}


def stage_real_data(ctx):
    dp = DataProcessor()
    if not dp.load_raw_data(cfg.RAW_DATA_PATH):
        raise RuntimeError(f"could not load real data from {cfg.RAW_DATA_PATH}")
    dp.preprocess()
    daily = dp.compute_daily_seir(cfg.HUBEI_POPULATION, cfg.LATENT_DAYS)
    dp.save_daily_files(daily, cfg.PROCESSED_DIR)
    ctx["daily"] = daily
    ctx["data_info"] = {
        "days": len(daily["I"]),
        "population": cfg.HUBEI_POPULATION,
        "mapping_accuracy": dp.mapping_accuracy,
        "integrity_issues": dp.integrity_issues,
    }


def stage_estimation(ctx):
    if "daily" not in ctx:
        raise RuntimeError("real data unavailable; parameter estimation skipped")
    estimation = estimate_parameters(ctx["daily"], cfg.HUBEI_POPULATION)
    write_estimation_report(cfg.PARAMETER_ESTIMATION_PATH, estimation, ctx["data_info"])
    ctx["estimation"] = estimation


def stage_isolation(ctx):
    baseline_cfg = dict(cfg.ISOLATION_DEFAULTS, q=0.0, lambda_val=0.0, alpha=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(cfg.ISOLATION_DEFAULTS)
    isolated.solve_ode()
    base_arrays = {k: getattr(baseline, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    iso_arrays = {k: getattr(isolated, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    viz.plot_isolation_comparison(base_arrays, iso_arrays, cfg.ISOLATION_FIGURE)
    ctx["isolation"] = {
        "peak_I_baseline": float(baseline.I.max()),
        "peak_I_isolated": float(isolated.I.max()),
        "total_infected_baseline": float(baseline.N - baseline.S[-1]),
        "total_infected_isolated": float(isolated.N - isolated.S[-1]),
    }


def stage_spatial(ctx):
    model = SpatialBrownianModel(cfg.SPATIAL_DEFAULTS)
    history = model.run_simulation()
    no_iso_cfg = dict(cfg.SPATIAL_DEFAULTS, isolation_enabled=False)
    baseline_model = SpatialBrownianModel(no_iso_cfg)
    baseline = baseline_model.run_simulation()
    viz.plot_spatial_timeseries(history, cfg.SPATIAL_TIMESERIES_FIGURE, baseline=baseline)
    frames = viz.save_spatial_frames(model.snapshots, model.grid_size, cfg.FRAME_DIR,
                                     cfg.FRAME_INTERVAL)
    n = model.num_individuals
    ctx["spatial"] = {
        "frames_saved": len(frames),
        "peak_I_isolation": int(history["I"].max()),
        "peak_I_no_isolation": int(baseline["I"].max()),
        "total_infected_isolation": int(n - history["S"][-1]),
        "total_infected_no_isolation": int(n - baseline["S"][-1]),
    }


def stage_evaluation(ctx):
    df = run_sensitivity_analysis()
    df.to_csv(cfg.SENSITIVITY_CSV_PATH, index=False)
    write_sensitivity_summary(df, cfg.SENSITIVITY_SUMMARY_PATH)
    ctx["sensitivity_rows"] = len(df)

    comparison = compare_latent_infectiousness(None, latent_infectivity=0.5)
    write_latent_comparison(cfg.LATENT_COMPARISON_PATH, comparison)
    ctx["latent"] = comparison

    if "estimation" in ctx and "daily" in ctx:
        observed = ctx["daily"]["I"]
        predictions = {
            "SIR (fitted)": ctx["estimation"]["sir"]["pred_I"],
            "SEIR (fitted)": ctx["estimation"]["seir"]["pred_I"],
            "Persistence (naive)": persistence_forecast(observed),
        }
        scores = evaluate_predictions(observed, predictions)
        ctx["scores"] = scores
        ctx["best_model"] = write_model_comparison(cfg.MODEL_COMPARISON_PATH, scores)


def build_analysis_sections(ctx):
    """Assemble the sections of the analysis summary from the context."""
    sections = []
    fit_lines = []
    if "daily" in ctx:
        info = ctx["data_info"]
        fit_lines.append(f"Real data days: {info['days']}, column mapping accuracy: "
                         f"{info['mapping_accuracy'] * 100:.1f}%")
        fit_lines.append(f"Data integrity issues: {len(info['integrity_issues'])}")
    if "SIR" in ctx:
        fit_lines.append(f"SIR (simulation): R0 = {ctx['SIR']['R0']:.3f}, "
                         f"peak infectious = {ctx['SIR']['peak_I']:.1f}")
    if "SEIR" in ctx:
        fit_lines.append(f"SEIR (simulation): R0 = {ctx['SEIR']['R0']:.3f}, "
                         f"peak infectious = {ctx['SEIR']['peak_I']:.1f}")
    sections.append(("Model fit assessment", fit_lines))

    est_lines = []
    if "estimation" in ctx:
        sir = ctx["estimation"]["sir"]
        seir = ctx["estimation"]["seir"]
        est_lines += [
            f"SIR: beta={sir['beta']:.5f} (SE {sir['beta_se']:.5f}), "
            f"gamma={sir['gamma']:.5f} (SE {sir['gamma_se']:.5f}), R0={sir['R0']:.3f}",
            f"SEIR: beta={seir['beta']:.5f}, sigma={seir['sigma']:.5f}, "
            f"gamma={seir['gamma']:.5f}, R0={seir['R0']:.3f}",
        ]
    sections.append(("Parameter estimation results", est_lines))

    acc_lines = []
    if "scores" in ctx:
        for name, sc in ctx["scores"].items():
            acc_lines.append(f"{name}: MSE={sc['MSE']:.2f}, MAE={sc['MAE']:.2f}")
    sections.append(("Prediction accuracy analysis", acc_lines))

    sens_lines = []
    if "sensitivity_rows" in ctx:
        sens_lines.append(f"Sensitivity cases computed: {ctx['sensitivity_rows']} "
                          f"(see {os.path.basename(cfg.SENSITIVITY_SUMMARY_PATH)})")
    sections.append(("Sensitivity analysis results", sens_lines))

    cmp_lines = []
    if "best_model" in ctx:
        cmp_lines.append(f"Most accurate model by MSE: {ctx['best_model']}")
    if "latent" in ctx:
        w = ctx["latent"]["with_latent_infectivity"]
        wo = ctx["latent"]["without_latent_infectivity"]
        cmp_lines.append(f"Incubation-period infectiousness raises peak infections from "
                         f"{wo['peak_infected']:.1f} to {w['peak_infected']:.1f}")
    if "isolation" in ctx:
        iso = ctx["isolation"]
        cmp_lines.append(f"Isolation lowers the seven-state peak infectious count from "
                         f"{iso['peak_I_baseline']:.1f} to {iso['peak_I_isolated']:.1f}")
    if "spatial" in ctx:
        sp = ctx["spatial"]
        cmp_lines.append(f"Spatial model total infected: {sp['total_infected_no_isolation']} "
                         f"without isolation vs {sp['total_infected_isolation']} with isolation")
    sections.append(("Model comparison conclusions", cmp_lines))

    errors = ctx.get("errors", [])
    sections.append(("Errors encountered", errors))
    return sections


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    start = time.time()
    ensure_directories()
    save_parameter_config()

    ctx = {"errors": []}
    stages = [
        ("SI model", stage_si),
        ("SIR model", stage_sir),
        ("SEIR model", stage_seir),
        ("Real data processing", stage_real_data),
        ("Parameter estimation", stage_estimation),
        ("Isolation SEIR model", stage_isolation),
        ("Spatial Brownian model", stage_spatial),
        ("Model evaluation", stage_evaluation),
    ]
    for name, func in stages:
        try:
            logger.info("Running stage: %s", name)
            func(ctx)
        except Exception as exc:  # keep going so that other outputs are still produced
            logger.exception("Stage '%s' failed: %s", name, exc)
            ctx["errors"].append(f"{name}: {exc}")

    write_analysis_summary(cfg.ANALYSIS_SUMMARY_PATH, build_analysis_sections(ctx))
    logger.info("Analysis summary written to %s", cfg.ANALYSIS_SUMMARY_PATH)
    logger.info("Completed in %.1f seconds with %d error(s)",
                time.time() - start, len(ctx["errors"]))
    return 0 if not ctx["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
