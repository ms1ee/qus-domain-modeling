"""Main entry point: runs every module of the project and writes all outputs.

Usage (from the project root):
    python src/main.py [--config config/model_parameters.json] [--skip-spatial]
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

import numpy as np

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config import backup_file, load_configuration, save_configuration  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_latent_infectiousness, compare_models,  # noqa: E402
                              run_sensitivity_analysis)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import (SpatialBrownianModel,  # noqa: E402
                                           compare_isolation_strategies)
from parameter_estimation import (best_result, fit_seir, fit_sir,  # noqa: E402
                                  simulate_seir, simulate_sir,
                                  write_estimation_report)
from plotting import (plot_isolation_comparison, plot_seir, plot_si,  # noqa: E402
                      plot_sir, plot_spatial_timeseries, save_spatial_frame)
from reporting import write_analysis_summary, write_lines  # noqa: E402

logger = logging.getLogger("main")

ROOT_DIR = os.path.dirname(_SRC_DIR)
DATA_DIR = os.path.join(ROOT_DIR, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(ROOT_DIR, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
DATA_OUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_PATH = os.path.join(ROOT_DIR, "config", "model_parameters.json")
BACKUP_DIR = os.path.join(ROOT_DIR, "data", "backup")


def run_classic_models(cfg: dict, sections: list) -> None:
    """SI, SIR and SEIR simulations with their figures."""
    si_res = SIModel(cfg["SI"]).run_simulation()
    plot_si(si_res, os.path.join(IMAGE_DIR, "SI_model_result.png"))
    sections.append(("SI model", [
        f"Final susceptible: {si_res['S'][-1]:.2f}",
        f"Final infectious: {si_res['I'][-1]:.2f}",
    ]))

    sir = SIRModel(cfg["SIR"])
    sir_res = sir.run_simulation()
    plot_sir(sir_res, os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    sections.append(("SIR model", [
        f"Basic reproduction number R0 = beta/gamma = {sir.R0_basic:.4f}",
        f"Peak infectious: {sir_res['I'].max():.2f} at day {int(np.argmax(sir_res['I']))}",
        f"Final recovered: {sir_res['R'][-1]:.2f}",
    ] + sir.warnings))

    seir = SEIRModel(cfg["SEIR"])
    seir_res = seir.run_simulation()
    plot_seir(seir_res, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    peak = int(np.argmax(seir_res["I"]))
    write_lines(os.path.join(DATA_OUT_DIR, "seir_summary.txt"), [
        "SEIR model summary",
        f"N = {seir.N}",
        f"R0 = beta*r/gamma = {seir_res['R0_basic']:.4f}",
        f"Peak infectious: {seir_res['I'][peak]:.2f} at day {peak}",
        f"Final susceptible: {seir_res['S'][-1]:.2f}",
        f"Final recovered: {seir_res['R'][-1]:.2f}",
    ])


def run_isolation(cfg: dict, sections: list) -> None:
    """Seven-compartment isolation model: comparison with and without isolation."""
    after_cfg = dict(cfg["ISOLATION"])
    before_cfg = dict(after_cfg, q=0.0)
    after = IsolationSEIRModel(after_cfg)
    before = IsolationSEIRModel(before_cfg)
    res_after = after.get_results()
    res_before = before.get_results()
    plot_isolation_comparison(res_before, res_after,
                              os.path.join(IMAGE_DIR, "isolation_comparison.png"))
    peak_b = int(np.argmax(res_before["I"]))
    peak_a = int(np.argmax(res_after["I"]))
    sections.append(("Isolation mechanism SEIR model", [
        f"Peak infectious without isolation: {res_before['I'][peak_b]:.3f} at day {peak_b}",
        f"Peak infectious with isolation: {res_after['I'][peak_a]:.3f} at day {peak_a}",
        f"Final hospitalised without isolation: {res_before['H'][-1]:.3f}",
        f"Final hospitalised with isolation: {res_after['H'][-1]:.3f}",
        f"Final isolated (Sq+Eq) with isolation: {res_after['Sq'][-1] + res_after['Eq'][-1]:.3f}",
    ]))


def run_spatial(cfg: dict, sections: list) -> None:
    """Spatial Brownian model, animation frames, time series and strategy comparison."""
    spatial_cfg = cfg["SPATIAL"]
    model = SpatialBrownianModel(spatial_cfg)
    grid = float(model.grid_size)
    os.makedirs(FRAME_DIR, exist_ok=True)

    def frame_callback(day, individuals):
        save_spatial_frame(individuals, day, grid, os.path.join(FRAME_DIR, f"frame_{day}.png"))

    history = model.run_simulation(frame_callback=frame_callback, frame_interval=5)
    plot_spatial_timeseries(history, os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"))

    strategies = compare_isolation_strategies(spatial_cfg)
    lines = ["Isolation strategy comparison (spatial model)", ""]
    baseline_peak = None
    for name, res in strategies.items():
        peak = float(res["I"].max())
        final_total = float(res["R"][-1] + res["I"][-1] + res["E"][-1])
        if baseline_peak is None:
            baseline_peak = peak
        inhibition = 0.0 if baseline_peak == 0 else 1.0 - peak / baseline_peak
        lines.append(f"{name}: peak infectious={peak:.1f}, final ever-infected={final_total:.1f}, "
                     f"peak inhibition vs no isolation={inhibition:.2%}")
    write_lines(os.path.join(RESULT_DIR, "spatial_isolation_strategies.txt"), lines)
    sections.append(("Spatial Brownian model", [
        f"Individuals: {model.num_individuals}, grid: {model.grid_size}x{model.grid_size}",
        f"Final counts: S={history['S'][-1]:.0f}, E={history['E'][-1]:.0f}, "
        f"I={history['I'][-1]:.0f}, R={history['R'][-1]:.0f}",
        f"Peak infectious: {history['I'].max():.0f}",
    ] + lines[2:]))


def run_real_data(cfg: dict, sections: list) -> None:
    """Load COVID-19 data, derive states, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        sections.append(("Real data modelling", ["Raw data could not be loaded; step skipped.",
                                                 *processor.matching_log]))
        return
    backup = backup_file(RAW_DATA_PATH, BACKUP_DIR)
    population = float(cfg["DATA"]["population"])
    processor.compute_daily_states(population, int(cfg["DATA"]["latent_days"]))
    processor.export_state_files(DATA_DIR)
    states = {k: processor.daily_states[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")}
    n_days = len(states["I"]) - 1

    sir_results = fit_sir(states, population)
    seir_results = fit_seir(states, population)
    write_estimation_report(os.path.join(RESULT_DIR, "parameter_estimation.txt"),
                            sir_results, seir_results, population, n_days)

    predictions = {}
    best_sir = best_result(sir_results)
    if best_sir is not None:
        predictions["SIR"] = simulate_sir(best_sir.fitted_beta, best_sir.fitted_gamma,
                                          population, states)["I"]
    best_seir = best_result(seir_results)
    if best_seir is not None:
        predictions["SEIR"] = simulate_seir(best_seir.fitted_beta, best_seir.fitted_sigma,
                                            best_seir.fitted_gamma, population, states)["I"]
    lines = [f"Columns matched: {len(processor.column_mappings)} "
             f"(mapping accuracy {processor.mapping_accuracy:.2%})",
             f"Observation days: {n_days}"]
    if backup:
        lines.append(f"Raw data backed up to {backup}")
    if predictions:
        comparison = compare_models(states["I"], predictions,
                                    os.path.join(RESULT_DIR, "model_comparison.txt"))
        lines.append(f"Best model by MSE on infectious cases: {comparison.best_model_name}")
        for name, err in comparison.errors.items():
            lines.append(f"{name}: MSE={err.mse:.6e}, MAE={err.mae:.6e}")
        lines.append(comparison.conclusion)
    else:
        lines.append("No successful parameter fits; model comparison skipped.")
    for res in sir_results + seir_results:
        lines.append(f"{res.model} ({res.algorithm}): beta={res.fitted_beta:.5f}, "
                     f"gamma={res.fitted_gamma:.5f}, error={res.fitting_error:.4e}")
    sections.append(("Real data modelling and parameter estimation", lines))


def run_evaluation(cfg: dict, sections: list) -> None:
    """Sensitivity analysis and latent-period infectiousness comparison."""
    run_sensitivity_analysis(
        cfg["SEIR"], 0.1,
        csv_path=os.path.join(RESULT_DIR, "sensitivity_analysis.csv"),
        summary_path=os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"))
    latent = compare_latent_infectiousness(
        cfg["SEIR"], path=os.path.join(RESULT_DIR, "latent_period_comparison.txt"))
    sections.append(("Evaluation", [
        "Sensitivity analysis written to output/results/sensitivity_analysis.csv",
        f"Latent-period infectiousness changes peak infectious by {latent.difference:.2f}",
    ]))


def main(argv=None) -> int:
    """Run the full pipeline; returns 0 when every step succeeded."""
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion epidemic models")
    parser.add_argument("--config", default=CONFIG_PATH, help="JSON parameter file")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial model")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_configuration(args.config)
    if not os.path.isfile(args.config):
        save_configuration(args.config, cfg)
    for directory in (IMAGE_DIR, DATA_OUT_DIR, RESULT_DIR, REPORT_DIR, DATA_DIR):
        os.makedirs(directory, exist_ok=True)

    sections: list = []
    failures: list = []
    steps = [
        ("classic models", run_classic_models),
        ("isolation model", run_isolation),
    ]
    if not args.skip_spatial:
        steps.append(("spatial model", run_spatial))
    steps += [("real data", run_real_data), ("evaluation", run_evaluation)]

    for name, func in steps:
        try:
            func(cfg, sections)
            logger.info("Step finished: %s", name)
        except Exception as exc:  # keep going so the other outputs are still produced
            logger.exception("Step failed: %s", name)
            failures.append(f"{name}: {exc}")
            sections.append((f"{name} (FAILED)", [str(exc)]))

    if failures:
        sections.append(("Failures", failures))
    write_analysis_summary(os.path.join(REPORT_DIR, "analysis_summary.txt"), sections)
    logger.info("Analysis summary written; failures: %d", len(failures))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
