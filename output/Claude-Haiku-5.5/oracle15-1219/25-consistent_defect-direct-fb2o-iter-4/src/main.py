"""Entry point: runs every model, the real-data analysis and the evaluation
steps, and writes all outputs under output/.

Usage (from the project root)::

    python src/main.py
"""

from __future__ import annotations

import sys

import numpy as np

from data_processing import DataProcessor
from model_evaluation import (ISOLATION_STRATEGIES, compare_models,
                              run_isolation_strategies, run_latent_period_comparison,
                              run_sensitivity_analysis, write_isolation_strategies,
                              write_sensitivity_outputs)
from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_model, write_estimation_report
from report_generator import summarize_epidemic, write_analysis_summary
from settings import (CONFIG_JSON_FILE, DATA_OUT_DIR, HUBEI_POPULATION, IMAGES_DIR,
                      RAW_CSV_FILE, RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR,
                      SPATIAL_FRAMES_DIR, ensure_output_dirs, get_logger, save_json,
                      setup_logging)
from visualization import (plot_isolation_comparison, plot_seir_result,
                           plot_si_result, plot_sir_result, plot_spatial_frames,
                           plot_spatial_timeseries)

logger = get_logger("main")


def run_classic_models(ctx: dict, sections: list) -> None:
    """SI, SIR (with validation demonstration) and SEIR simulations."""
    si = SIModel()
    si_res = si.run_simulation()
    plot_si_result(si_res, IMAGES_DIR / "SI_model_result.png")
    ctx["configs"]["SI"] = si.config
    sections.append(("SI model", summarize_epidemic("SI", si_res, si.N)))

    sir = SIRModel()
    sir_res = sir.run_simulation()
    plot_sir_result(sir_res, IMAGES_DIR / "SIR_model_result.png")
    ctx["configs"]["SIR"] = sir.config
    sir_lines = summarize_epidemic("SIR", sir_res, sir.N)
    sir_lines.append(f"SIR: basic reproduction number R0 = beta/gamma = "
                     f"{sir.basic_reproduction_number():.4f}")
    sections.append(("SIR model", sir_lines))

    edge_cases = [
        ("gamma = 0 (valid, SI limit)", {"gamma": 0.0}),
        ("negative beta", {"beta": -0.05}),
        ("population N = 0", {"N": 0}),
        ("initial conditions do not sum to N", {"S0": 5000}),
        ("negative simulation days", {"days": -5}),
        ("dt outside (0, 1]", {"dt": 2.0}),
        ("gamma out of allowed type", {"gamma": "fast"}),
    ]
    edge_lines = []
    for label, override in edge_cases:
        try:
            model = SIRModel(override)
            model.run_simulation()
            edge_lines.append(f"{label}: accepted, R0 = {model.basic_reproduction_number():g}")
        except ValueError as exc:
            edge_lines.append(f"{label}: rejected -> {exc}")
    sections.append(("SIR parameter validation and edge cases", edge_lines))

    seir = SEIRModel()
    seir_res = seir.run_simulation()
    plot_seir_result(seir_res, IMAGES_DIR / "SEIR_model_result.png")
    ctx["configs"]["SEIR"] = seir.config
    seir_lines = summarize_epidemic("SEIR", seir_res, seir.N)
    seir_lines.append(f"SEIR: basic reproduction number R0 = {seir_res['R0_basic']:.4f}")
    sections.append(("SEIR model", seir_lines))

    ctx["seir_result"] = seir_res


def run_isolation_model(ctx: dict, sections: list) -> None:
    """Seven-state isolation SEIR model with and without isolation measures."""
    isolated = IsolationSEIRModel(ISO_DEFAULTS)
    isolated.solve_ode()
    baseline_cfg = {**ISO_DEFAULTS, "q": 0.0, "alpha": 0.0,
                    "lambda_val": 0.0, "deltaH": 0.0}
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()

    def as_dict(model):
        return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
                "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}

    plot_isolation_comparison(as_dict(baseline), as_dict(isolated),
                              IMAGES_DIR / "isolation_comparison.png")
    ctx["configs"]["isolation_SEIR"] = isolated.config
    cum_base = baseline.N - baseline.S[-1] - baseline.Sq[-1]
    cum_iso = isolated.N - isolated.S[-1] - isolated.Sq[-1]
    reduction = 100.0 * (cum_base - cum_iso) / cum_base if cum_base > 0 else 0.0
    lines = [
        f"peak infectious without isolation = {baseline.I.max():.2f} "
        f"(day {int(np.argmax(baseline.I))})",
        f"peak infectious with isolation    = {isolated.I.max():.2f} "
        f"(day {int(np.argmax(isolated.I))})",
        f"cumulative infections without isolation = {cum_base:.2f}",
        f"cumulative infections with isolation    = {cum_iso:.2f}",
        f"reduction in cumulative infections = {reduction:.2f}%",
    ]
    sections.append(("Isolation SEIR model (7 states, 70 days)", lines))


def run_spatial_model(ctx: dict, sections: list) -> None:
    """Spatial Brownian model: time series and animation frames."""
    model = SpatialBrownianModel(SPATIAL_DEFAULTS)
    hist = model.run_simulation()
    plot_spatial_timeseries(hist, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = plot_spatial_frames(model.snapshots, SPATIAL_FRAMES_DIR, interval=10,
                                 grid_size=model.grid_size)
    ctx["configs"]["spatial_brownian"] = model.config
    peak = float(np.max(hist["I"]))
    lines = [
        f"individuals = {model.num_individuals}, grid = {model.grid_size}x{model.grid_size}",
        f"peak infected = {peak:.0f} on day {int(np.argmax(hist['I']))}",
        f"final recovered = {hist['R'][-1]:.0f}, final susceptible = {hist['S'][-1]:.0f}",
        f"animation frames written: {len(frames)}",
    ]
    sections.append(("Spatial Brownian SEIR model", lines))


def run_real_data_analysis(ctx: dict, sections: list) -> None:
    """Load Hubei data, produce standard files, fit SI/SIR/SEIR models."""
    proc = DataProcessor()
    if not proc.load_raw_data(RAW_DATA_FILE):
        sections.append(("Real data analysis", [
            f"could not load {RAW_DATA_FILE}; real-data analysis skipped"]))
        return
    lines = [f"source: {proc.source_path}",
             f"column mapping accuracy: {proc.mapping_accuracy:.1f}%"]
    lines += [f"match: {entry}" for entry in proc.match_log]
    lines += [f"integrity: {issue}" for issue in proc.integrity_issues] or [
        "integrity: no issues found"]
    proc.save_raw_csv(RAW_CSV_FILE)
    comp = proc.compute_compartments(population=HUBEI_POPULATION)
    proc.write_standard_files(DATA_OUT_DIR)
    lines.append(f"days of data: {len(comp)}")
    sections.append(("Real data preprocessing", lines))

    fits = {kind: fit_model(kind, comp, HUBEI_POPULATION) for kind in ("SI", "SIR", "SEIR")}
    write_estimation_report(fits, RESULTS_DIR / "parameter_estimation.txt")
    ctx["fits"] = fits
    est_lines = []
    for kind, fit in fits.items():
        params = ", ".join(f"{k}={v:.5f}" for k, v in fit["params"].items())
        est_lines.append(f"{kind}: {params} (training days = {fit['n_train']})")
    sections.append(("Parameter estimation", est_lines))


def run_model_evaluation(ctx: dict, sections: list) -> None:
    """Sensitivity, prediction accuracy, latent period and isolation strategies."""
    sens = run_sensitivity_analysis()
    write_sensitivity_outputs(sens, RESULTS_DIR / "sensitivity_analysis.csv",
                              RESULTS_DIR / "sensitivity_analysis_summary.txt")
    ranking = sens[sens["parameter"] != "baseline"].groupby("parameter")[
        "elasticity_peak"].apply(lambda s: float(s.abs().mean()))
    sections.append(("Sensitivity analysis", [
        f"mean |elasticity| of peak infected: {name} = {value:.4f}"
        for name, value in ranking.sort_values(ascending=False).items()]))

    if "fits" in ctx:
        rows = compare_models(ctx["fits"], RESULTS_DIR / "model_comparison.txt")
        sections.append(("Model comparison (held-out accuracy)", [
            f"{r['model']} {r['variable']}: MSE = {r['MSE']:.6g}, MAE = {r['MAE']:.6g}"
            for r in rows]))
    else:
        sections.append(("Model comparison (held-out accuracy)", [
            "skipped: no real data available"]))

    latent = run_latent_period_comparison(
        path=RESULTS_DIR / "latent_period_comparison.txt")
    sections.append(("Latent-period infectiousness", [
        f"epsilon={r['epsilon']:.2f}: R0_eff={r['R0_effective']:.3f}, "
        f"peak={r['peak_infected']:.1f}, final size={r['final_size']:.1f}"
        for r in latent]))

    strategies = run_isolation_strategies()
    strat_lines = write_isolation_strategies(
        strategies, RESULTS_DIR / "spatial_isolation_strategies.txt")
    sections.append(("Spatial isolation strategies", strat_lines[2:]))


def run_config_export(ctx: dict) -> None:
    """Save the parameter configurations used in this run as JSON."""
    payload = {name: cfg for name, cfg in ctx["configs"].items()}
    payload["isolation_strategies"] = ISOLATION_STRATEGIES
    save_json(payload, CONFIG_JSON_FILE)


def main() -> int:
    """Run the complete program.  Individual step failures are logged and skipped."""
    setup_logging()
    ensure_output_dirs()
    ctx: dict = {"configs": {}}
    sections: list = []
    steps = [
        ("classic models", run_classic_models),
        ("isolation SEIR", run_isolation_model),
        ("spatial Brownian model", run_spatial_model),
        ("real data analysis", run_real_data_analysis),
        ("model evaluation", run_model_evaluation),
    ]
    for name, step in steps:
        try:
            step(ctx, sections)
            logger.info("step completed: %s", name)
        except Exception as exc:  # keep going so the other outputs are produced
            logger.exception("step failed: %s (%s)", name, exc)
            sections.append((f"Step failed: {name}", [str(exc)]))
    try:
        run_config_export(ctx)
    except Exception as exc:
        logger.exception("configuration export failed: %s", exc)
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("all outputs written under %s", REPORTS_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
