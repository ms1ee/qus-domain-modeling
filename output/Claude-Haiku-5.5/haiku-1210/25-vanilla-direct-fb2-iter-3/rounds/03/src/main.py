"""Main entry point: runs all models, the data pipeline, evaluation and reporting.

Usage (from the project root):  python src/main.py
"""
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

import visualization as viz  # noqa: E402
from config import (CONFIG_FILE, DATA_OUT_DIR, FRAMES_DIR, IMAGES_DIR,  # noqa: E402
                    RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR, ensure_output_dirs,
                    load_config, save_config)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (build_analysis_summary, compare_models,  # noqa: E402
                              latent_period_comparison, run_sensitivity,
                              write_seir_summary)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import estimate_all, write_estimation_report  # noqa: E402

logger = logging.getLogger("epidemic")

# Invalid configurations used to demonstrate the SIR parameter validation.
INVALID_SIR_CASES = {
    "negative beta": {"beta": -0.05},
    "gamma = 0": {"gamma": 0.0},
    "negative gamma": {"gamma": -0.1},
    "abnormal initial conditions": {"S0": 5000},
    "incorrect time parameter (days=0)": {"days": 0},
    "incorrect time parameter (dt=2)": {"dt": 2.0},
    "negative population": {"N": -10},
}


def step_si(cfg, ctx):
    model = SIModel(cfg["si"])
    res = model.run_simulation()
    viz.plot_si(res, IMAGES_DIR / "SI_model_result.png")
    ctx["summary"]["model_runs"]["SI"] = (
        f"final S={res['S'][-1]:.1f}, final I={res['I'][-1]:.1f}")


def step_sir(cfg, ctx):
    model = SIRModel(cfg["sir"])
    res = model.run_simulation()
    viz.plot_sir(res, IMAGES_DIR / "SIR_model_result.png")
    peak = float(np.max(res["I"]))
    ctx["summary"]["model_runs"]["SIR"] = (
        f"R0={model.basic_reproduction_number:.3f}, peak I={peak:.1f}")
    checks = []
    for label, change in INVALID_SIR_CASES.items():
        bad = dict(cfg["sir"])
        bad.update(change)
        try:
            SIRModel(bad)
            checks.append(f"{label}: NOT detected")
        except ValueError as exc:
            checks.append(f"{label}: detected -> {exc}")
            logger.info("Validation message (%s): %s", label, exc)
    ctx["summary"]["sir_validation"] = checks


def step_seir(cfg, ctx):
    model = SEIRModel(cfg["seir"])
    res = model.run_simulation()
    viz.plot_seir(res, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(DATA_OUT_DIR / "seir_summary.txt", res, cfg["seir"])
    ctx["summary"]["model_runs"]["SEIR"] = (
        f"R0={res['R0_basic']:.3f}, peak I={float(np.max(res['I'])):.1f}")


def step_data(cfg, ctx):
    summary = ctx["summary"]
    data_cfg = cfg["data"]
    proc = DataProcessor()
    if not proc.load_raw_data(str(RAW_DATA_FILE)):
        logger.warning("Real data not loaded from %s; data pipeline skipped", RAW_DATA_FILE)
        summary["data"] = {"loaded": False}
        return
    proc.save_matching_log(DATA_OUT_DIR / "column_matching_log.txt")
    issues = proc.validate_data(expected_rows=data_cfg.get("expected_rows"))
    comp = proc.compute_compartments(data_cfg["population"], data_cfg["sigma"])
    proc.save_compartments(DATA_OUT_DIR)
    I_obs = comp["I"].to_numpy(dtype=float)
    R_obs = comp["R"].to_numpy(dtype=float)
    fits = estimate_all(comp, data_cfg["population"])
    write_estimation_report(RESULTS_DIR / "parameter_estimation.txt", fits, I_obs, R_obs)
    ctx.update(fits=fits, I_obs=I_obs, R_obs=R_obs)
    summary["data"] = {"loaded": True, "accuracy": proc.match_accuracy,
                       "issues": issues, "rows": len(comp)}
    summary["estimates"] = {name: fit for name, fit in fits.items()}
    for name, fit in fits.items():
        if "error" not in fit:
            summary.setdefault("conclusions", [])


def step_isolation(cfg, ctx):
    iso_cfg = dict(cfg["isolation"])
    without_cfg = dict(iso_cfg, q=0.0, lambda_val=0.0)
    without = IsolationSEIRModel(without_cfg)
    without_res = without.solve_ode()
    with_model = IsolationSEIRModel(iso_cfg)
    with_res = with_model.solve_ode()
    viz.plot_isolation_comparison(without_res, with_res, IMAGES_DIR / "isolation_comparison.png")
    peak_wo = float(np.max(without_res["I"]))
    peak_w = float(np.max(with_res["I"]))
    reduction = 100.0 * (peak_wo - peak_w) / peak_wo if peak_wo > 0 else 0.0
    ctx["summary"]["isolation"] = [
        f"peak infectious without isolation = {peak_wo:.1f}",
        f"peak infectious with isolation = {peak_w:.1f}",
        f"peak reduction due to isolation = {reduction:.2f}%",
    ]


def step_spatial(cfg, ctx):
    sp_cfg = cfg["spatial"]
    with_model = SpatialBrownianModel(sp_cfg)
    with_res = with_model.run_simulation()
    without_model = SpatialBrownianModel(dict(sp_cfg, v1=0.0, v2=0.0))
    without_res = without_model.run_simulation()
    viz.plot_spatial_timeseries(
        {"with isolation": with_res, "without isolation": without_res},
        IMAGES_DIR / "spatial_brownian_timeseries.png")
    viz.save_spatial_frames(with_res["snapshots"], FRAMES_DIR,
                            sp_cfg["grid_size"], sp_cfg.get("frame_interval", 1))
    peak_wo = float(np.max(without_res["I"]))
    peak_w = float(np.max(with_res["I"]))
    total_wo = sp_cfg["num_individuals"] - without_res["S"][-1]
    total_w = sp_cfg["num_individuals"] - with_res["S"][-1]
    ctx["summary"]["spatial"] = [
        f"peak infectious with isolation = {peak_w:.1f}, without = {peak_wo:.1f}",
        f"total infected with isolation = {total_w:.1f}, without = {total_wo:.1f}",
    ]


def step_evaluation(cfg, ctx):
    summary = ctx["summary"]
    sens_cfg = cfg["sensitivity"]
    sens = run_sensitivity(cfg["seir"], sens_cfg["factors"],
                           RESULTS_DIR / "sensitivity_analysis.csv",
                           RESULTS_DIR / "sensitivity_analysis_summary.txt")
    summary["sensitivity"] = sens
    latent = latent_period_comparison(cfg["seir"], RESULTS_DIR / "latent_period_comparison.txt")
    base = latent["no infectiousness in incubation (eps=0.0)"]
    full = latent["full infectiousness in incubation (eps=1.0)"]
    summary["latent"] = [
        f"peak infected without incubation infectiousness = {base['peak_infected']:.1f}",
        f"peak infected with full incubation infectiousness = {full['peak_infected']:.1f}",
    ]
    if "fits" in ctx:
        comp = compare_models(ctx["I_obs"], ctx["R_obs"], ctx["fits"],
                              RESULTS_DIR / "model_comparison.txt")
        summary["model_comparison"] = comp
        summary["conclusions"] = [
            f"best model by infectious-series MSE: {comp['best_model']}",
            "isolation reduces peak infections in the improved SEIR model",
        ]


def step_report(cfg, ctx):
    text = build_analysis_summary(ctx["summary"])
    path = REPORTS_DIR / "analysis_summary.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    logger.info("Analysis summary written to %s", path)


STEPS = [
    ("SI", step_si),
    ("SIR", step_sir),
    ("SEIR", step_seir),
    ("data", step_data),
    ("isolation", step_isolation),
    ("spatial", step_spatial),
    ("evaluation", step_evaluation),
    ("report", step_report),
]


def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    ensure_output_dirs()
    if not CONFIG_FILE.is_file():
        save_config(load_config(CONFIG_FILE), CONFIG_FILE)
    cfg = load_config(CONFIG_FILE)
    np.random.seed(int(cfg["random_seed"]))

    ctx = {"summary": {"model_runs": {}, "failures": []}}
    for name, func in STEPS:
        logger.info("Running step: %s", name)
        try:
            func(cfg, ctx)
        except Exception:  # keep running the remaining steps
            logger.exception("Step '%s' failed", name)
            ctx["summary"]["failures"].append(name)
    if ctx["summary"]["failures"]:
        logger.error("Completed with failures: %s", ", ".join(ctx["summary"]["failures"]))
        return 1
    logger.info("All steps completed. Outputs are in %s", RESULTS_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
