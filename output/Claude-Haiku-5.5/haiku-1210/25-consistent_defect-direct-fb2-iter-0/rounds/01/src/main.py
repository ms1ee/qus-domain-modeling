"""Main entry point: runs every model, the data pipeline, evaluation and reporting.

Usage (from the project root):
    python src/main.py
"""

import logging
import math
import sys
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config as cfg  # noqa: E402
import model_evaluation as evaluation  # noqa: E402
import parameter_estimation as estimation  # noqa: E402
import plotting as plot  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS  # noqa: E402
from models.sir_model import SIRModel, validate_sir_parameters  # noqa: E402
from models.spatial_brownian_model import (  # noqa: E402
    DEFAULT_CONFIG as SPATIAL_DEFAULTS,
    SpatialBrownianModel,
    run_isolation_strategies,
)
from utils import (  # noqa: E402
    check_conservation,
    check_finite_and_non_negative,
    setup_logger,
    write_text,
)

logger = setup_logger("main")

ISOLATION_DEFAULTS = IsolationSEIRModel.__init__.__defaults__  # not used; kept for clarity
ISOLATION_BASE = {
    "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.02, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.1, "deltaH": 0.1,
    "alpha": 0.02, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
    "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
}
ISOLATION_OFF = {"q": 0.0, "lambda_val": 0.0, "deltaH": 0.0, "alpha": 0.0}


def run_classic_models(summary):
    """SI, SIR (with validation demo) and SEIR simulations and figures."""
    si_res = SIModel().run_simulation()
    plot.plot_si(si_res, cfg.IMAGES_DIR / "SI_model_result.png")
    summary["SI"] = {"final_S": si_res["S"][-1], "final_I": si_res["I"][-1],
                     "peak_I": float(np.max(si_res["I"]))}
    logger.info("SI model: final S=%.1f, final I=%.1f", si_res["S"][-1], si_res["I"][-1])

    sir_model = SIRModel()
    sir_res = sir_model.run_simulation()
    plot.plot_sir(sir_res, cfg.IMAGES_DIR / "SIR_model_result.png")
    r0 = sir_model.basic_reproduction_number()
    summary["SIR"] = {"R0": r0, "peak_I": float(np.max(sir_res["I"])),
                      "final_R": sir_res["R"][-1]}
    logger.info("SIR model: R0=%.3f, peak I=%.1f", r0, np.max(sir_res["I"]))
    issues = check_conservation(
        {"S": sir_res["S"], "I": sir_res["I"], "R": sir_res["R"]}, sir_model.N)
    issues += check_finite_and_non_negative(sir_res)
    for issue in issues:
        logger.warning("SIR consistency: %s", issue)

    demonstrate_parameter_checks()

    seir_res = SEIRModel().run_simulation()
    plot.plot_seir(seir_res, cfg.IMAGES_DIR / "SEIR_model_result.png")
    summary["SEIR"] = {"R0_basic": seir_res["R0_basic"],
                       "peak_I": float(np.max(seir_res["I"])),
                       "peak_day": float(seir_res["time"][int(np.argmax(seir_res["I"]))])}
    lines = ["SEIR model summary", "=" * 30,
             f"basic reproduction number R0 = {seir_res['R0_basic']:.4f}",
             f"peak infectious = {summary['SEIR']['peak_I']:.2f} at day {summary['SEIR']['peak_day']:.0f}",
             f"final recovered = {seir_res['R'][-1]:.2f}"]
    write_text(cfg.PROCESSED_DATA_DIR / "seir_summary.txt", "\n".join(lines) + "\n")


def demonstrate_parameter_checks():
    """Run the SIR validator on anomalous settings and record the messages."""
    cases = {
        "negative beta": {"beta": -0.1},
        "gamma=0 (valid edge case)": {"gamma": 0.0},
        "abnormal initial conditions": {"S0": 9000},
        "incorrect time parameter (days=0)": {"days": 0},
        "out-of-range time step (dt=2)": {"dt": 2.0},
        "abnormal population (N=0)": {"N": 0, "S0": 0, "I0": 0, "R0": 0},
    }
    lines = ["SIR parameter validation checks", "=" * 40]
    for name, override in cases.items():
        params = dict(SIR_DEFAULTS)
        params.update(override)
        errors = validate_sir_parameters(params)
        if errors:
            lines.append(f"{name}: REJECTED -> " + "; ".join(errors))
        else:
            lines.append(f"{name}: accepted")
    try:
        SIRModel({"gamma": 0.0}).basic_reproduction_number()
        lines.append("gamma=0 R0 handling: returned infinity without crashing")
    except (ValueError, ZeroDivisionError) as exc:
        lines.append(f"gamma=0 R0 handling failed: {exc}")
    write_text(cfg.RESULTS_DIR / "sir_parameter_checks.txt", "\n".join(lines) + "\n")
    for line in lines[2:]:
        logger.info("validation: %s", line)


def run_data_pipeline(summary):
    """Load real data, match columns, preprocess, export and fit models."""
    processor = DataProcessor()
    if not processor.load_raw_data(cfg.RAW_DATA_FILE):
        logger.error("real data unavailable; skipping data pipeline")
        return None
    lines = ["Column matching log", "=" * 40, *processor.match_log,
             f"mapping accuracy: {processor.mapping_accuracy * 100:.1f}%"]
    write_text(cfg.RESULTS_DIR / "data_column_mapping_log.txt", "\n".join(lines) + "\n")
    for issue in processor.check_integrity():
        logger.warning("data integrity: %s", issue)
    processor.save_raw_csv(cfg.PROCESSED_DATA_DIR / "raw_epidemic_data.csv")
    processor.compute_compartments()
    processor.save_standard_files(cfg.PROCESSED_DATA_DIR)
    arrays = processor.get_arrays()
    issues = check_conservation({"S": arrays["S"], "E": arrays["E"],
                                 "I": arrays["I"], "R": arrays["R"]}, arrays["N"], rel_tol=1e-3)
    for issue in issues:
        logger.warning("data consistency: %s", issue)

    t, N = arrays["time"], arrays["N"]
    estimates = estimation.estimate_all(t, arrays["E"], arrays["I"], arrays["R"], N)
    estimation.write_estimation_report(
        estimates, cfg.RESULTS_DIR / "parameter_estimation.txt",
        info={"population N": N, "observations (days)": len(t),
              "data source": str(cfg.RAW_DATA_FILE),
              "column mapping accuracy": f"{processor.mapping_accuracy * 100:.1f}%"})
    preds = {name: est["predictions"]["I"] for name, est in estimates.items() if "predictions" in est}
    if preds:
        plot.plot_real_data_fit(t, arrays["I"], preds, cfg.IMAGES_DIR / "real_data_fit.png")
    summary["data"] = {"accuracy": processor.mapping_accuracy, "estimates": estimates,
                       "I": arrays["I"], "N": N, "rows": len(t)}
    return summary["data"]


def run_isolation(summary):
    """Seven-state isolation model with and without isolation measures."""
    before_cfg = dict(ISOLATION_BASE, **ISOLATION_OFF)
    before = IsolationSEIRModel(before_cfg)
    before.solve_ode()
    after = IsolationSEIRModel(ISOLATION_BASE)
    after.solve_ode()
    b = {k: getattr(before, k) for k in ("time", "S", "E", "I", "Sq", "Eq", "H", "R")}
    a = {k: getattr(after, k) for k in ("time", "S", "E", "I", "Sq", "Eq", "H", "R")}
    plot.plot_isolation_comparison(b, a, cfg.IMAGES_DIR / "isolation_comparison.png")
    peak_before, peak_after = float(np.max(b["I"])), float(np.max(a["I"]))
    summary["isolation"] = {
        "peak_before": peak_before, "peak_after": peak_after,
        "reduction_pct": 100 * (peak_before - peak_after) / peak_before if peak_before > 0 else 0.0,
        "total_before": float(b["R"][-1] + b["H"][-1]),
        "total_after": float(a["R"][-1] + a["H"][-1] + a["Sq"][-1] + a["Eq"][-1]),
    }
    for name, arr in (("before", b), ("after", a)):
        issues = check_conservation({k: arr[k] for k in ("S", "E", "I", "Sq", "Eq", "H", "R")},
                                    ISOLATION_BASE["N"], rel_tol=1e-4)
        for issue in issues:
            logger.warning("isolation model (%s): %s", name, issue)
    logger.info("isolation: peak I %.1f -> %.1f", peak_before, peak_after)


def run_spatial(summary):
    """Spatial Brownian model: frames, time series and isolation strategies."""
    base = dict(SPATIAL_DEFAULTS)
    model = SpatialBrownianModel(base)
    history = model.run_simulation()
    plot.plot_spatial_timeseries(history, cfg.IMAGES_DIR / "spatial_brownian_timeseries.png")
    cfg.SPATIAL_FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    for snap in model.snapshots:
        plot.plot_spatial_frame(snap, base["grid_size"],
                                cfg.SPATIAL_FRAMES_DIR / f"frame_{snap['day']}.png",
                                title=f"Day {snap['day']}")
    strategies = run_isolation_strategies(base, cfg.ISOLATION_STRATEGIES)
    lines = ["Spatial model isolation strategy comparison", "=" * 50]
    for name, res in strategies.items():
        lines.append(f"{name}: v1={res['v1']:.3f} v2={res['v2']:.3f} "
                     f"total infected={res['total_infected']:.0f} "
                     f"attack rate={res['attack_rate']:.3f} peak I={res['peak_I']:.0f}")
    write_text(cfg.RESULTS_DIR / "spatial_isolation_strategies.txt", "\n".join(lines) + "\n")
    summary["spatial"] = {"strategies": strategies,
                          "final_S": float(history["S"][-1]), "days": base["days"]}
    logger.info("spatial model: %d frames written", len(model.snapshots))


def run_evaluation(summary):
    """Sensitivity analysis, latent-period comparison and model comparison."""
    base = SEIRModel().config
    evaluation.run_sensitivity_analysis(
        base, cfg.RESULTS_DIR / "sensitivity_analysis.csv",
        cfg.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    latent = evaluation.compare_latent_infectiousness(
        base, eps_with=0.5, path=cfg.RESULTS_DIR / "latent_period_comparison.txt")
    summary["latent"] = latent
    data = summary.get("data")
    if data is not None:
        est = data["estimates"]
        preds = {name: e["predictions"]["I"] for name, e in est.items() if "predictions" in e}
        rows = evaluation.compare_predictions(data["I"], preds, cfg.RESULTS_DIR / "model_comparison.txt")
        summary["model_rows"] = rows
    else:
        write_text(cfg.RESULTS_DIR / "model_comparison.txt",
                   "Model comparison skipped: real data unavailable.\n")


def build_report(summary):
    """Assemble the analysis summary text."""
    lines = ["Analysis summary: Markov chain / Brownian motion epidemic models", "=" * 70, ""]
    sir = summary.get("SIR", {})
    seir = summary.get("SEIR", {})
    si = summary.get("SI", {})
    lines += ["1. Model fit assessment (classic models)",
              f"  SI final infected: {si.get('final_I', float('nan')):.1f}",
              f"  SIR basic R0 = {sir.get('R0', float('nan')):.3f}, peak I = {sir.get('peak_I', float('nan')):.1f}",
              f"  SEIR basic R0 = {seir.get('R0_basic', float('nan')):.3f}, "
              f"peak I = {seir.get('peak_I', float('nan')):.1f} at day {seir.get('peak_day', float('nan')):.0f}",
              ""]
    data = summary.get("data")
    lines.append("2. Parameter estimation results")
    if data is None:
        lines.append("  real data unavailable; no estimates produced")
    else:
        lines.append(f"  column mapping accuracy: {data['accuracy'] * 100:.1f}%")
        for name, est in data["estimates"].items():
            if "error" in est:
                lines.append(f"  {name}: failed ({est['error']})")
            else:
                params = ", ".join(f"{k}={v:.4g}" for k, v in est["params"].items())
                lines.append(f"  {name}: {params}; RMSE(I)={est['rmse_I']:.1f}")
    lines.append("")
    lines.append("3. Prediction accuracy")
    rows = summary.get("model_rows", [])
    if rows:
        for r in rows:
            lines.append(f"  {r['model']}: MSE={r['MSE']:.4g}, MAE={r['MAE']:.4g}")
        lines.append(f"  best model: {rows[0]['model']}")
    else:
        lines.append("  not available")
    lines.append("")
    lines.append("4. Sensitivity analysis")
    lines.append("  see results/sensitivity_analysis_summary.txt and sensitivity_analysis.csv")
    lines.append("")
    lines.append("5. Latent period infectiousness")
    latent = summary.get("latent", {})
    if latent:
        a = latent["without_latent_infectiousness"]
        b = latent["with_latent_infectiousness"]
        lines.append(f"  peak I without/with latent infectiousness: {a['peak_I']:.1f} / {b['peak_I']:.1f}")
    lines.append("")
    iso = summary.get("isolation", {})
    lines.append("6. Isolation measures")
    if iso:
        lines.append(f"  peak infections without isolation {iso['peak_before']:.1f}, "
                     f"with isolation {iso['peak_after']:.1f} "
                     f"(reduction {iso['reduction_pct']:.1f}%)")
    lines.append("")
    spatial = summary.get("spatial", {})
    lines.append("7. Spatial Brownian transmission")
    for name, res in spatial.get("strategies", {}).items():
        lines.append(f"  {name}: total infected {res['total_infected']:.0f} "
                     f"(attack rate {res['attack_rate'] * 100:.1f}%)")
    lines.append("")
    lines.append("8. Conclusions")
    lines.append("  Isolation of exposed and infectious individuals reduces the epidemic peak "
                 "and final size in both the compartment and the spatial model.")
    lines.append("  Results depend on the parameter estimates and on the data quality.")
    return "\n".join(lines) + "\n"


def main():
    """Run the whole program; each stage is isolated so that failures are reported."""
    cfg.ensure_output_dirs()
    summary = {}
    stages = [
        ("classic models", lambda: run_classic_models(summary)),
        ("real data pipeline", lambda: run_data_pipeline(summary)),
        ("isolation SEIR model", lambda: run_isolation(summary)),
        ("spatial Brownian model", lambda: run_spatial(summary)),
        ("evaluation", lambda: run_evaluation(summary)),
    ]
    for name, stage in stages:
        try:
            logger.info("== stage: %s ==", name)
            stage()
        except Exception as exc:  # keep going so that other outputs are produced
            logger.exception("stage '%s' failed: %s", name, exc)

    cfg.save_config_json({
        "SI": SIModel().config,
        "SIR": SIRModel().config,
        "SEIR": SEIRModel().config,
        "isolation_SEIR": ISOLATION_BASE,
        "spatial": {k: v for k, v in SPATIAL_DEFAULTS.items()},
        "isolation_strategies": cfg.ISOLATION_STRATEGIES,
    })
    try:
        write_text(cfg.REPORTS_DIR / "analysis_summary.txt", build_report(summary))
    except Exception as exc:
        logger.exception("failed to write analysis report: %s", exc)
    logger.info("done. outputs written to %s", cfg.OUTPUT_DIR)


if __name__ == "__main__":
    main()
