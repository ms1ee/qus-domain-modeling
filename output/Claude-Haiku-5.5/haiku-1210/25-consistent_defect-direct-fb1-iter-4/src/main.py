"""Main entry point for the Markov-chain and Brownian-motion epidemic study.

Usage (from the project root)::

    python src/main.py [--config params.json] [--skip-spatial] [--skip-real-data]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import config as pcfg  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from evaluation import (  # noqa: E402
    build_predictions,
    check_conservation,
    format_error_table,
    holdout_evaluation,
    latent_period_comparison,
    prediction_error_table,
    seir_metrics,
    sensitivity_analysis,
    write_analysis_summary,
    write_lines,
)
from models.isolation_seir_model import COMPARTMENTS, IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import fit_seir, fit_sir, write_estimation_report  # noqa: E402
from visualization import (  # noqa: E402
    plot_fit_comparison,
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def _record_check(lines, label, arrays, total):
    issues = check_conservation(arrays, total, label)
    if issues:
        lines.extend(f"WARNING: {message}" for message in issues)
    else:
        lines.append(f"{label}: consistency check passed (compartments sum to {total}, non-negative).")


def stage_classic_models(cfg, ctx, lines):
    """SI, SIR and SEIR simulations with figures."""
    si_model = SIModel(cfg["si"])
    si = si_model.run_simulation()
    plot_si_result(si, os.path.join(pcfg.IMAGES_DIR, "SI_model_result.png"))
    _record_check(lines, "SI", si, si_model.N)
    lines.append(f"SI: final S = {si['S'][-1]:.1f}, final I = {si['I'][-1]:.1f} after {si_model.days} days.")

    sir_model = SIRModel(cfg["sir"])
    sir = sir_model.run_simulation()
    plot_sir_result(sir, os.path.join(pcfg.IMAGES_DIR, "SIR_model_result.png"))
    _record_check(lines, "SIR", sir, sir_model.N)
    lines.append(f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number():.4f}.")
    lines.append(f"SIR: peak infectious = {sir['I'].max():.1f} on day {int(np.argmax(sir['I']))}.")

    seir_model = SEIRModel(cfg["seir"])
    seir = seir_model.run_simulation()
    plot_seir_result(seir, os.path.join(pcfg.IMAGES_DIR, "SEIR_model_result.png"))
    _record_check(lines, "SEIR", {k: seir[k] for k in ("S", "E", "I", "R")}, seir_model.N)
    lines.append(f"SEIR: R0_basic = {seir['R0_basic']:.4f}.")
    summary = [
        "SEIR model summary",
        "==================",
        f"N = {seir_model.N}",
        f"R0_basic = {seir['R0_basic']:.6f}",
        f"peak infectious = {seir['I'].max():.3f} on day {int(np.argmax(seir['I']))}",
        f"final susceptible = {seir['S'][-1]:.3f}",
        f"final recovered = {seir['R'][-1]:.3f}",
    ]
    write_lines(os.path.join(pcfg.DATA_OUTPUT_DIR, "seir_summary.txt"), summary)


def stage_real_data(cfg, ctx, lines):
    """Load Hubei COVID-19 data, match columns and produce S/E/I/R series."""
    processor = DataProcessor()
    if not processor.load_raw_data(pcfg.EXCEL_DATA_PATH):
        lines.append(f"Could not load {pcfg.EXCEL_DATA_PATH}; real-data stages skipped.")
        return
    processor.save_raw_csv(pcfg.RAW_CSV_PATH)
    lines.append(f"Raw data saved to {pcfg.RAW_CSV_PATH} ({len(processor.raw_data)} rows).")
    lines.append(f"Column mapping accuracy: {processor.mapping_accuracy:.0%}")
    lines.append("Column matching log:")
    lines.extend("  " + entry for entry in processor.match_log)
    lines.append("Integrity checks:")
    lines.extend("  " + issue for issue in processor.integrity_issues())
    series = processor.compute_series(pcfg.HUBEI_POPULATION, pcfg.LATENT_DAYS_PROXY)
    processor.save_series_txt(series, pcfg.DATA_DIR)
    processor.save_series_txt(series, pcfg.DATA_OUTPUT_DIR)
    lines.append(
        "Processed series written to data/ and output/data/: s.txt, e.txt, i.txt, r.txt "
        "(E is a proxy: daily new cases x latent days)."
    )
    ctx["series"] = series


def stage_parameter_estimation(cfg, ctx, lines):
    """Fit SIR and SEIR parameters to the processed data."""
    series = ctx.get("series")
    if series is None:
        lines.append("Skipped: no real data available.")
        return
    N = pcfg.HUBEI_POPULATION
    I_obs = series["I"].to_numpy(dtype=float)
    R_obs = series["R"].to_numpy(dtype=float)
    E_obs = series["E"].to_numpy(dtype=float)
    sir_fit = fit_sir(I_obs, R_obs, N)
    seir_fit = fit_seir(E_obs, I_obs, R_obs, N)
    write_estimation_report(
        os.path.join(pcfg.RESULTS_DIR, "parameter_estimation.txt"),
        sir_fit, seir_fit, N, len(I_obs), pcfg.EXCEL_DATA_PATH,
    )
    plot_fit_comparison(
        sir_fit["t"], I_obs, R_obs, sir_fit["I_pred"], sir_fit["R_pred"],
        os.path.join(pcfg.IMAGES_DIR, "real_data_fit.png"),
    )
    lines.append(
        f"SIR fit: beta = {sir_fit['beta']:.5f} (SE {sir_fit['beta_se']:.3g}), "
        f"gamma = {sir_fit['gamma']:.5f} (SE {sir_fit['gamma_se']:.3g}), "
        f"R0 = {sir_fit['basic_reproduction_number']:.4f}, RMSE = {sir_fit['rmse']:.4g}."
    )
    lines.append(
        f"SEIR fit: beta = {seir_fit['beta']:.5f}, sigma = {seir_fit['sigma']:.5f}, "
        f"gamma = {seir_fit['gamma']:.5f}, R0 = {seir_fit['basic_reproduction_number']:.4f}, "
        f"RMSE = {seir_fit['rmse']:.4g}."
    )
    lines.append("Results written to output/results/parameter_estimation.txt.")
    ctx["sir_fit"] = sir_fit
    ctx["seir_fit"] = seir_fit


def stage_model_comparison(cfg, ctx, lines):
    """Compare prediction errors (in-sample and hold-out) across models."""
    series = ctx.get("series")
    if series is None or "sir_fit" not in ctx:
        lines.append("Skipped: real-data fits are not available.")
        return
    N = pcfg.HUBEI_POPULATION
    I_obs = series["I"].to_numpy(dtype=float)
    R_obs = series["R"].to_numpy(dtype=float)
    E_obs = series["E"].to_numpy(dtype=float)
    preds = build_predictions(I_obs, R_obs, ctx["sir_fit"], ctx["seir_fit"])
    in_rows = prediction_error_table(I_obs, R_obs, preds)
    horizon = int(cfg["estimation"]["holdout_days"])
    hold_preds, truth = holdout_evaluation(I_obs, R_obs, E_obs, N, horizon)
    hold_rows = prediction_error_table(truth[0], truth[1], hold_preds)
    out = [
        "Model prediction error comparison",
        "=================================",
        "",
    ]
    out += format_error_table("In-sample prediction errors (all days)", in_rows)
    out.append("")
    out += format_error_table(f"Out-of-sample prediction errors (last {horizon} days)", hold_rows)
    write_lines(os.path.join(pcfg.RESULTS_DIR, "model_comparison.txt"), out)
    lines.extend(format_error_table("In-sample prediction errors (all days)", in_rows))
    lines.extend(format_error_table(f"Out-of-sample prediction errors (last {horizon} days)", hold_rows))


def stage_isolation(cfg, ctx, lines):
    """Seven-compartment isolation SEIR model with and without isolation."""
    iso_cfg = cfg["isolation_seir"]
    model = IsolationSEIRModel(iso_cfg)
    model.solve_ode()
    baseline_cfg = {**iso_cfg, **pcfg.ISOLATION_BASELINE_OVERRIDES}
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()

    plot_isolation_comparison(
        model.time, baseline, model, os.path.join(pcfg.IMAGES_DIR, "isolation_comparison.png")
    )
    _record_check(lines, "Isolation SEIR",
                  {name: getattr(model, name) for name in COMPARTMENTS}, model.N)
    base_peak = float(baseline.I.max())
    iso_peak = float(model.I.max())
    reduction = (1.0 - iso_peak / base_peak) * 100.0 if base_peak > 0 else 0.0
    lines.append(f"Peak infectious without isolation: {base_peak:.1f} (day {int(np.argmax(baseline.I))}).")
    lines.append(f"Peak infectious with isolation:    {iso_peak:.1f} (day {int(np.argmax(model.I))}).")
    lines.append(f"Peak reduction due to isolation: {reduction:.2f}%.")
    lines.append(
        f"Final removed without/with isolation: {baseline.R[-1]:.1f} / {model.R[-1]:.1f}."
    )
    lines.append(f"Peak isolated population (Sq+Eq): {float((model.Sq + model.Eq).max()):.1f}.")


def stage_spatial(cfg, ctx, lines):
    """Spatial Brownian model: main run, animation frames and isolation strategies."""
    spatial_cfg = cfg["spatial"]
    model = SpatialBrownianModel(spatial_cfg)
    history = model.run_simulation()
    plot_spatial_timeseries(history, os.path.join(pcfg.IMAGES_DIR, "spatial_brownian_timeseries.png"))
    frame_paths = save_spatial_frames(model.frames, pcfg.SPATIAL_FRAMES_DIR, model.grid_size)
    _record_check(lines, "Spatial", {k: history[k] for k in ("S", "E", "I", "R")},
                  model.num_individuals)
    lines.append(f"Spatial model: {len(frame_paths)} animation frames saved to {pcfg.SPATIAL_FRAMES_DIR}.")
    lines.append(f"Spatial model: peak infectious = {history['I'].max():.0f} at day "
                 f"{history['time'][int(np.argmax(history['I']))]:.0f}.")

    rows = []
    for name, rates in cfg["isolation_strategies"].items():
        run_cfg = {**spatial_cfg, "v1": rates["v1"], "v2": rates["v2"]}
        run_model = SpatialBrownianModel(run_cfg)
        h = run_model.run_simulation()
        rows.append({
            "strategy": name,
            "v1_exposed_isolation_rate": rates["v1"],
            "v2_infectious_isolation_rate": rates["v2"],
            "peak_infected": float(h["I"].max()),
            "peak_day": float(h["time"][int(np.argmax(h["I"]))]),
            "attack_rate": float((run_model.num_individuals - h["S"][-1]) / run_model.num_individuals),
            "max_isolated": float(h["isolated"].max()),
        })
    df = pd.DataFrame(rows)
    csv_path = os.path.join(pcfg.RESULTS_DIR, "spatial_isolation_strategies.csv")
    os.makedirs(pcfg.RESULTS_DIR, exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")
    base_row = df[df["strategy"] == "no_isolation"]
    for _, row in df.iterrows():
        message = (f"Strategy {row['strategy']}: peak infected {row['peak_infected']:.0f}, "
                   f"attack rate {row['attack_rate']:.4f}, max isolated {row['max_isolated']:.0f}")
        if not base_row.empty and base_row.iloc[0]["peak_infected"] > 0:
            inhibition = 1.0 - row["peak_infected"] / base_row.iloc[0]["peak_infected"]
            message += f", peak inhibition vs no isolation {inhibition * 100:.1f}%"
        lines.append(message)
    lines.append(f"Strategy comparison saved to {csv_path}.")


def stage_sensitivity(cfg, ctx, lines):
    """Parameter sensitivity analysis and latent-period infectiousness comparison."""
    df = sensitivity_analysis(
        cfg["seir"],
        ["beta", "sigma", "gamma", "r"],
        cfg["estimation"]["sensitivity_factors"],
        os.path.join(pcfg.RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(pcfg.RESULTS_DIR, "sensitivity_analysis_summary.txt"),
    )
    lines.append(f"Sensitivity analysis: {len(df)} runs written to results/sensitivity_analysis.csv.")
    results = latent_period_comparison(
        cfg["seir"], os.path.join(pcfg.RESULTS_DIR, "latent_period_comparison.txt")
    )
    for label, value, metrics in results:
        lines.append(
            f"Latent infectiousness {value}: peak {metrics['peak_infected']:.1f}, "
            f"attack rate {metrics['attack_rate']:.4f} ({label})."
        )


STAGES = [
    ("Classic models (SI, SIR, SEIR)", stage_classic_models),
    ("Real-data processing", stage_real_data),
    ("Parameter estimation", stage_parameter_estimation),
    ("Model prediction comparison", stage_model_comparison),
    ("Improved isolation SEIR model", stage_isolation),
    ("Spatial Brownian transmission model", stage_spatial),
    ("Sensitivity and latent-period analysis", stage_sensitivity),
]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run the epidemic modelling study.")
    parser.add_argument("--config", help="JSON file with parameter overrides (merged into defaults).")
    parser.add_argument("--skip-spatial", action="store_true", help="Skip the spatial Brownian model.")
    parser.add_argument("--skip-real-data", action="store_true",
                        help="Skip real-data processing, estimation and comparison.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    cfg = pcfg.default_config()
    if args.config:
        try:
            cfg = pcfg.merge_config(cfg, pcfg.load_json(args.config))
        except (OSError, ValueError) as exc:
            logger.error("Could not read configuration '%s': %s; using defaults.", args.config, exc)

    pcfg.ensure_directories()
    pcfg.save_json(cfg, os.path.join(pcfg.DATA_OUTPUT_DIR, "model_config.json"))

    skip = set()
    if args.skip_spatial:
        skip.add("Spatial Brownian transmission model")
    if args.skip_real_data:
        skip.update({"Real-data processing", "Parameter estimation", "Model prediction comparison"})

    ctx = {}
    sections = []
    for title, func in STAGES:
        if title in skip:
            sections.append((title, ["Skipped by command-line option."]))
            continue
        lines = []
        try:
            func(cfg, ctx, lines)
        except Exception as exc:  # keep the other stages running
            logger.exception("Stage '%s' failed", title)
            lines.append(f"FAILED: {exc}")
        sections.append((title, lines))

    write_analysis_summary(os.path.join(pcfg.REPORTS_DIR, "analysis_summary.txt"), sections)
    logger.info("Analysis summary written to %s", os.path.join(pcfg.REPORTS_DIR, "analysis_summary.txt"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
