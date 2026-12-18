"""Main entry point: runs every model, the data pipeline and the evaluation.

Usage:
    python src/main.py [--frame-interval N] [--skip-spatial] [--seed S]
"""

import argparse
import logging
import math
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

import config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    best_model_conclusion,
    compare_models,
    latent_period_comparison,
    sensitivity_analysis,
    sensitivity_summary_lines,
    spatial_isolation_strategies,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import fit_all_models  # noqa: E402
from reports import (  # noqa: E402
    write_analysis_summary,
    write_latent_comparison,
    write_model_comparison,
    write_parameter_estimation,
    write_text,
    write_seir_summary,
    write_sensitivity_csv,
    write_sensitivity_summary,
    write_spatial_strategies,
)
from validation import check_result_consistency  # noqa: E402
from visualization import (  # noqa: E402
    plot_fit,
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--frame-interval", type=int, default=10,
                        help="days between spatial animation frames (default 10)")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian motion model")
    parser.add_argument("--seed", type=int, default=config.RANDOM_SEED,
                        help="random seed for the spatial model")
    return parser.parse_args(argv)


def ensure_directories():
    for folder in (config.DATA_OUT_DIR, config.IMAGES_DIR, config.SPATIAL_FRAMES_DIR,
                   config.RESULTS_DIR, config.REPORTS_DIR, config.CONFIG_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def run_stage(name, func, sections):
    """Run one stage; failures are logged and do not stop the other stages."""
    logger.info("=== %s ===", name)
    try:
        text = func()
    except Exception as exc:  # keep the remaining stages running
        logger.exception("stage '%s' failed: %s", name, exc)
        text = f"Stage failed: {exc}"
    sections.append((name, text or ""))


# ---------------------------------------------------------------------------
# Stage 1-3: classic models
# ---------------------------------------------------------------------------
def stage_si():
    result = SIModel(config.SI_CONFIG).run_simulation()
    plot_si(result, config.IMAGES_DIR / "SI_model_result.png")
    return (f"Simulated {len(result['time']) - 1} days. Final S = {result['S'][-1]:.2f}, "
            f"final I = {result['I'][-1]:.2f}. Figure: SI_model_result.png")


def validation_demo():
    """Exercise the SIR parameter validation with anomalous configurations."""
    cases = {
        "negative beta": {"beta": -0.05},
        "gamma = 0 (valid, reduces to SI)": {"gamma": 0},
        "negative gamma": {"gamma": -0.1},
        "negative population": {"N": -10},
        "negative initial infected": {"I0": -5},
        "inconsistent initial conditions": {"S0": 5000},
        "zero simulation length": {"days": 0},
        "time step larger than horizon": {"dt": 500},
    }
    lines = ["Parameter validation checks:"]
    for label, override in cases.items():
        cfg = dict(config.SIR_CONFIG)
        cfg.update(override)
        try:
            SIRModel(cfg)
            lines.append(f"  [{label}] accepted")
        except ValueError as exc:
            lines.append(f"  [{label}] rejected: {exc}")
    return lines


def stage_sir():
    model = SIRModel(config.SIR_CONFIG)
    result = model.run_simulation()
    plot_sir(result, config.IMAGES_DIR / "SIR_model_result.png")
    lines = [f"Basic reproduction number R0 = beta/gamma = {model.basic_reproduction_number:.4f}",
             f"Final S = {result['S'][-1]:.2f}, I = {result['I'][-1]:.2f}, R = {result['R'][-1]:.2f}"]
    lines.extend(validation_demo())
    return "\n".join(lines)


def stage_seir():
    model = SEIRModel()
    result = model.run_simulation()
    plot_seir(result, config.IMAGES_DIR / "SEIR_model_result.png")
    peak = int(np.argmax(result["I"]))
    lines = [
        f"R0 = beta*r/gamma = {result['R0_basic']:.4f}",
        f"Peak infectious = {result['I'][peak]:.2f} on day {int(result['time'][peak])}",
        f"Final susceptible = {result['S'][-1]:.2f}, recovered = {result['R'][-1]:.2f}",
    ]
    write_seir_summary(config.DATA_OUT_DIR / "seir_summary.txt", lines)
    issues = check_result_consistency(result, model.N)
    lines.append("Consistency checks: " + ("passed" if not issues else "; ".join(issues)))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Stage 4: isolation model
# ---------------------------------------------------------------------------
def no_isolation_config(config_dict):
    """Copy of a configuration with all isolation transitions switched off."""
    cfg = dict(config_dict)
    cfg.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0})
    return cfg


def stage_isolation():
    after = IsolationSEIRModel(config.ISOLATION_CONFIG)
    res_after = after.solve_ode()
    before = IsolationSEIRModel(no_isolation_config(config.ISOLATION_CONFIG))
    res_before = before.solve_ode()
    plot_isolation_comparison(res_before, res_after, config.IMAGES_DIR / "isolation_comparison.png")
    peak_before = float(np.max(res_before["I"]))
    peak_after = float(np.max(res_after["I"]))
    reduction = 100.0 * (1.0 - peak_after / peak_before) if peak_before > 0 else math.nan
    return (f"Peak infectious without isolation = {peak_before:.0f}, with isolation = {peak_after:.0f} "
            f"(reduction {reduction:.2f}%). Final recovered: without {res_before['R'][-1]:.0f}, "
            f"with {res_after['R'][-1]:.0f}. Figure: isolation_comparison.png")


# ---------------------------------------------------------------------------
# Stage 5: spatial model
# ---------------------------------------------------------------------------
def stage_spatial(frame_interval, seed):
    cfg = dict(config.SPATIAL_CONFIG)
    cfg["seed"] = seed
    model = SpatialBrownianModel(cfg)
    result = model.run_simulation(snapshot_interval=frame_interval)
    plot_spatial_timeseries(result, config.IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(result["snapshots"], config.SPATIAL_FRAMES_DIR,
                                 model.grid_size, model.transmission_threshold)
    rows = spatial_isolation_strategies(cfg)
    write_spatial_strategies(config.RESULTS_DIR / "spatial_isolation_strategies.txt", rows)
    lines = [f"Individuals: {model.num_individuals}, grid {model.grid_size}x{model.grid_size}",
             f"Final counts: S={result['S'][-1]:.0f} E={result['E'][-1]:.0f} "
             f"I={result['I'][-1]:.0f} R={result['R'][-1]:.0f}",
             f"Frames written: {len(frames)} to {config.SPATIAL_FRAMES_DIR.name}/",
             "Isolation strategies (ever infected / peak infectious):"]
    for row in rows:
        lines.append(f"  {row['strategy']}: {row['ever_infected']:.0f} / {row['peak_I']:.0f}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Stage 6: real data pipeline and parameter estimation
# ---------------------------------------------------------------------------
def stage_data():
    processor = DataProcessor()
    if not processor.load_raw_data(config.EPIDEMIC_DATA_FILE):
        logger.warning("real data not available; skipping data modelling stages")
        return None
    processor.save_raw_csv(config.DATA_OUT_DIR / "raw_data.csv")
    write_text(config.RESULTS_DIR / "column_matching_log.txt",
               "\n".join(processor.match_log))
    table = processor.preprocess(config.HUBEI_POPULATION, config.LATENT_DAYS)
    processor.save_state_files(config.DATA_OUT_DIR, table)

    N = float(config.HUBEI_POPULATION)
    t = np.arange(len(table), dtype=float)
    observed = {"E": table["E"].to_numpy(float),
                "I": table["I"].to_numpy(float),
                "R": table["R"].to_numpy(float)}
    issues = check_result_consistency({k: table[k].to_numpy(float) for k in ("S", "E", "I", "R")}, N)

    fits = fit_all_models(t, observed, N, contact_rate=config.SEIR_CONFIG["r"])
    info = (f"data file: {config.EPIDEMIC_DATA_FILE.name}, rows = {len(table)}, "
            f"matching accuracy = {processor.match_accuracy:.1f}%, population N = {N:.0f}")
    write_parameter_estimation(config.RESULTS_DIR / "parameter_estimation.txt", fits, info)

    n_fit = max(3, int(0.8 * len(t)))
    out_fits = fit_all_models(t, observed, N, contact_rate=config.SEIR_CONFIG["r"], n_fit=n_fit)
    rows = compare_models(observed["I"], fits, out_fits, n_fit)
    conclusion = best_model_conclusion(rows)
    write_model_comparison(config.RESULTS_DIR / "model_comparison.txt", rows, conclusion)

    predictions = {name: fit["prediction"]["I"] for name, fit in fits.items() if fit["prediction"]}
    plot_fit(t, observed["I"], predictions, config.IMAGES_DIR / "model_fit_hubei.png")

    lines = [info, f"Data integrity issues: {processor.integrity_issues or 'none'}",
             f"Consistency issues: {issues or 'none'}"]
    for name, fit in fits.items():
        lines.append(f"{name}: " + ", ".join(f"{k}={v:.4g}" for k, v in fit["params"].items())
                     + f", RMSE={fit['rmse']:.2f}")
    lines.append("Model comparison: " + conclusion)
    return {"text": "\n".join(lines), "fits": fits}


# ---------------------------------------------------------------------------
# Stage 7: evaluation
# ---------------------------------------------------------------------------
def stage_evaluation():
    base = dict(config.SEIR_CONFIG)
    rows = sensitivity_analysis(base)
    write_sensitivity_csv(config.RESULTS_DIR / "sensitivity_analysis.csv", rows)
    summary = sensitivity_summary_lines(base, rows)
    write_sensitivity_summary(config.RESULTS_DIR / "sensitivity_analysis_summary.txt", summary)

    comparison = latent_period_comparison(base, epsilon=0.5)
    write_latent_comparison(config.RESULTS_DIR / "latent_period_comparison.txt", comparison)
    lines = summary + [
        f"Latent-period infectiousness: peak change = {comparison['delta_peak']:.2f}, "
        f"attack-rate change = {comparison['delta_attack_rate']:.4f}",
    ]
    return "\n".join(lines)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_directories()
    config.export_default_configs(config.CONFIG_DIR / "model_parameters.json")

    sections = []
    run_stage("SI model", stage_si, sections)
    run_stage("SIR model", stage_sir, sections)
    run_stage("SEIR model", stage_seir, sections)
    run_stage("Isolation SEIR model", stage_isolation, sections)
    if not args.skip_spatial:
        run_stage("Spatial Brownian model",
                  lambda: stage_spatial(args.frame_interval, args.seed), sections)
    else:
        sections.append(("Spatial Brownian model", "Skipped by command-line option."))

    data_result = {}

    def _data_stage():
        result = stage_data()
        if result is None:
            return "Data file not found or unreadable; real-data modelling was skipped."
        data_result.update(result)
        return result["text"]

    run_stage("Real data modelling and estimation", _data_stage, sections)
    run_stage("Model evaluation", stage_evaluation, sections)

    write_analysis_summary(config.REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("analysis summary written to %s", config.REPORTS_DIR / "analysis_summary.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
