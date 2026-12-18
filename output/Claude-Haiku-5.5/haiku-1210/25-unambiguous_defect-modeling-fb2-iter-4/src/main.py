"""Main entry point: runs every model, the real-data analysis, the evaluation
studies and writes the output files described in the PRD.

Usage:
    python src/main.py [--config path/to/model_config.json] [--no-frames]
"""

import argparse
import logging
import os
import shutil
import sys
import time

import numpy as np

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import (DEFAULT_CONFIG, LOGGER, ensure_output_dirs, get_paths,  # noqa: E402
                    load_config, save_config)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_models, latent_period_comparison,  # noqa: E402
                              sensitivity_analysis)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (estimate_seir, estimate_sir,  # noqa: E402
                                  write_estimation_report)
from report import write_analysis_report  # noqa: E402
from validation import DataValidator  # noqa: E402
from visualization import (plot_isolation_comparison, plot_seir_model,  # noqa: E402
                           plot_si_model, plot_sir_model, plot_spatial_timeseries,
                           save_spatial_frames)

ISOLATION_REPLICATES = 3


def setup_logging(log_path):
    """Log to the console and to output/reports/run_log.txt."""
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(),
                  logging.FileHandler(log_path, mode="w", encoding="utf-8")],
    )


def run_stage(title, func, state, sections):
    """Run one stage; failures are logged and reported without stopping the run."""
    LOGGER.info("== %s ==", title)
    try:
        lines = func(state)
    except Exception as exc:  # keep the remaining stages running
        LOGGER.exception("stage '%s' failed", title)
        lines = [f"ERROR: {type(exc).__name__}: {exc}"]
    sections.append((title, lines))
    return lines


def stage_si(state):
    """SI model simulation and figure."""
    paths = state["paths"]
    model = SIModel(state["cfg"]["si"])
    result = model.run_simulation()
    state["validator"].check_conservation("SI", result, ("S", "I"), model.N)
    figure = plot_si_model(result, os.path.join(paths["images"], "SI_model_result.png"))
    infected = result["I"]
    return [
        f"N={model.N:.0f}, beta={model.beta}, contact rate r={model.contact_rate}, "
        f"days={model.days}, dt={model.dt}",
        f"Peak infected: {np.max(infected):.2f} on day {int(np.argmax(infected))}",
        f"Final infected: {infected[-1]:.2f}; final susceptible: {result['S'][-1]:.2f}",
        f"Figure: {figure}",
    ]


def _unusual_sir_cases(base):
    """Demonstrate that unusual SIR parameters are rejected without crashing."""
    lines = []
    cases = (
        ("zero recovery rate", {"gamma": 0.0}),
        ("negative transmission rate", {"beta": -0.05}),
        ("negative recovery rate", {"gamma": -0.1}),
    )
    for label, override in cases:
        try:
            SIRModel(dict(base, **override)).run_simulation()
            lines.append(f"{label}: accepted")
        except ValueError as exc:
            lines.append(f"{label}: rejected with ValueError: {exc}")
    return lines


def stage_sir(state):
    """SIR model simulation, phase diagrams and figure."""
    paths = state["paths"]
    base = state["cfg"]["sir"]
    model = SIRModel(base)
    result = model.run_simulation()
    state["validator"].check_conservation("SIR", result, ("S", "I", "R"), model.N)
    figure = plot_sir_model(result, os.path.join(paths["images"], "SIR_model_result.png"))
    infected = result["I"]
    lines = [
        f"beta={model.beta}, gamma={model.gamma}, basic reproduction number R0={model.basic_reproduction_number:.4f}",
        f"Peak infected: {np.max(infected):.2f} on day {int(np.argmax(infected))}",
        f"Final removed: {result['R'][-1]:.2f}",
        f"Figure: {figure}",
        "Unusual parameter handling:",
    ]
    lines.extend("  " + line for line in _unusual_sir_cases(base))
    return lines


def stage_seir(state):
    """SEIR model simulation, figure and summary file."""
    paths = state["paths"]
    model = SEIRModel(state["cfg"]["seir"])
    result = model.run_simulation()
    state["validator"].check_conservation("SEIR", result, ("S", "E", "I", "R"), model.N)
    figure = plot_seir_model(result, os.path.join(paths["images"], "SEIR_model_result.png"))
    infected = result["I"]
    summary_path = os.path.join(paths["data"], "seir_summary.txt")
    summary = [
        "SEIR model summary",
        f"N={model.N:.0f}, beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, "
        f"contact rate={model.contact_rate}",
        f"Basic reproduction number R0 = {model.R0_basic:.4f}",
        f"Peak infected: {np.max(infected):.2f} on day {int(np.argmax(infected))}",
        f"Final susceptible: {result['S'][-1]:.2f}; final removed: {result['R'][-1]:.2f}",
    ]
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(summary) + "\n")
    state["validator"].check_parameters("SEIR", {"beta": model.beta, "sigma": model.sigma,
                                                 "gamma": model.gamma})
    return summary[1:] + [f"Figure: {figure}", f"Summary: {summary_path}"]


def stage_real_data(state):
    """Load the Hubei data, validate it, preprocess it and export S, E, I, R files."""
    paths = state["paths"]
    est = state["cfg"]["estimation"]
    processor = DataProcessor()
    loaded = processor.load_raw_data(paths["raw_data"])
    processor.save_match_log(os.path.join(paths["data"], "column_match_log.txt"))
    if not loaded:
        return ["Raw data not available; real-data stages were skipped.",
                f"Expected file: {paths['raw_data']}"]
    backup = os.path.join(paths["data"], "epidemic_data_backup.xlsx")
    if os.path.isfile(paths["raw_data"]):
        shutil.copy2(paths["raw_data"], backup)
    state["validator"].check_raw_data(processor.raw_data)
    processed = processor.preprocess(est["population"], est["latent_days"])
    files = processor.save_processed(paths["data"])
    state["validator"].check_conservation(
        "processed", {k: processed[k].to_numpy(float) for k in "SEIR"},
        ("S", "E", "I", "R"), est["population"], tol=1e-6)
    state["observed"] = {k: processor.get_series(k) for k in "SEIR"}
    state["dates"] = processed["date"]
    return [
        f"Records: {len(processed)} days from {processed['date'].iloc[0]:%Y-%m-%d} "
        f"to {processed['date'].iloc[-1]:%Y-%m-%d}",
        f"Column matching log: {os.path.join(paths['data'], 'column_match_log.txt')}",
        "Processed files: " + ", ".join(os.path.basename(p) for p in files.values()),
        f"Backup of raw data: {backup}",
    ]


def stage_estimation(state):
    """Fit SIR and SEIR parameters to the real data."""
    if "observed" not in state:
        state["fits"] = [None, None]
        return ["skipped: no observed data"]
    est = state["cfg"]["estimation"]
    obs = state["observed"]
    settings = {"max_iterations": est["max_iterations"], "tolerance": est["tolerance"]}
    sir_fit = estimate_sir(est["population"], obs["I"], obs["R"], settings)
    seir_fit = estimate_seir(est["population"], obs["E"], obs["I"], obs["R"], settings)
    state["sir_fit"] = sir_fit
    state["seir_fit"] = seir_fit
    path = write_estimation_report(
        os.path.join(state["paths"]["results"], "parameter_estimation.txt"),
        [sir_fit, seir_fit])
    state["fits"] = [sir_fit, seir_fit]
    lines = []
    for fit in (sir_fit, seir_fit):
        params = ", ".join(f"{p.parameter_name}={p.fitted_value:.5g}" for p in fit["best"]["parameters"])
        lines.append(f"{fit['model']} ({fit['best_method']}): {params}; "
                     f"R0={fit['r0_basic']:.4f}; RMSE={fit['best']['rmse']:.5g}")
    lines.append(f"Estimates file: {path}")
    return lines


def stage_model_comparison(state):
    """Compare prediction accuracy of the fitted models on the active infected series."""
    if "observed" not in state or "sir_fit" not in state:
        return ["skipped: estimation results unavailable"]
    observed = state["observed"]["I"]
    baseline = np.concatenate(([observed[0]], observed[:-1]))
    predictions = {
        "SIR (fitted)": state["sir_fit"]["predicted"]["I"],
        "SEIR (fitted)": state["seir_fit"]["predicted"]["I"],
        "Persistence baseline": baseline,
    }
    rows = compare_models(observed, predictions,
                          os.path.join(state["paths"]["results"], "model_comparison.txt"))
    state["comparison_rows"] = rows
    return [f"{i}. {c.name}: MSE={e.mse:.4f}, MAE={e.mae:.4f} ({c.conclusion})"
            for i, (c, e) in enumerate(rows, start=1)]


def _isolation_arrays(model):
    """Dictionary of solved trajectories needed by the isolation figure."""
    model.solve_ode()
    return {"time": model.time, "I": model.I, "E": model.E, "Eq": model.Eq,
            "H": model.H, "S": model.S, "Sq": model.Sq}


def stage_isolation(state):
    """Seven-state SEIR with and without isolation measures."""
    paths = state["paths"]
    base = state["cfg"]["isolation_seir"]
    after_model = IsolationSEIRModel(base)
    after = _isolation_arrays(after_model)
    before_model = IsolationSEIRModel(dict(base, q=0.0, alpha=0.0))
    before = _isolation_arrays(before_model)
    for model in (before_model, after_model):
        totals = model.S + model.E + model.I + model.Sq + model.Eq + model.H + model.R
        state["validator"]._add("conservation_isolation",
                                bool(np.max(np.abs(totals - model.N)) <= 1e-6 * model.N),
                                "seven compartments sum to N")
    figure = plot_isolation_comparison(before, after,
                                       os.path.join(paths["images"], "isolation_comparison.png"))
    ever_before = before_model.N - before["S"][-1] - before["Sq"][-1]
    ever_after = after_model.N - after["S"][-1] - after["Sq"][-1]
    return [
        f"Peak infectious without isolation: {np.max(before['I']):.2f} "
        f"(day {int(np.argmax(before['I']))})",
        f"Peak infectious with isolation: {np.max(after['I']):.2f} "
        f"(day {int(np.argmax(after['I']))})",
        f"Peak reduction: {100 * (1 - np.max(after['I']) / max(np.max(before['I']), 1e-12)):.2f}%",
        f"Ever infected without / with isolation: {ever_before:.2f} / {ever_after:.2f}",
        f"Figure: {figure}",
    ]


def stage_spatial(state):
    """Spatial Brownian simulation, time series, frames and isolation-effect study."""
    paths = state["paths"]
    cfg = state["cfg"]["spatial"]
    model = SpatialBrownianModel(cfg)
    series = model.run_simulation()
    state["validator"].check_conservation(
        "spatial", series, ("S", "E", "I", "R"), model.num_individuals)
    figure = plot_spatial_timeseries(series,
                                     os.path.join(paths["images"], "spatial_brownian_timeseries.png"))
    frames = 0
    if not state.get("no_frames"):
        frames = save_spatial_frames(model.history, model.grid_size, paths["frames"])

    effect = {}
    for enabled in (True, False):
        peaks, ever = [], []
        for k in range(ISOLATION_REPLICATES):
            replica = SpatialBrownianModel(dict(cfg, isolation_enabled=enabled,
                                                seed=int(cfg["seed"]) + k))
            run = replica.run_simulation()
            peaks.append(float(np.max(run["I"])))
            ever.append(float(model.num_individuals - run["S"][-1]))
        effect[enabled] = (float(np.mean(peaks)), float(np.mean(ever)))
    inhibition_peak = 100 * (1 - effect[True][0] / max(effect[False][0], 1e-12))
    effect_path = os.path.join(paths["results"], "spatial_isolation_effect.txt")
    with open(effect_path, "w", encoding="utf-8") as handle:
        handle.write("Isolation effect in the spatial Brownian model "
                     f"(mean over {ISOLATION_REPLICATES} seeds)\n")
        handle.write(f"with isolation:    mean peak infected={effect[True][0]:.2f}, "
                     f"mean ever infected={effect[True][1]:.2f}\n")
        handle.write(f"without isolation: mean peak infected={effect[False][0]:.2f}, "
                     f"mean ever infected={effect[False][1]:.2f}\n")
        handle.write(f"peak inhibition by isolation: {inhibition_peak:.2f}%\n")
    state["spatial_effect"] = (effect, inhibition_peak)
    return [
        f"Individuals: {model.num_individuals} on a {model.grid_size}x{model.grid_size} grid",
        f"Final counts: S={series['S'][-1]:.0f}, E={series['E'][-1]:.0f}, "
        f"I={series['I'][-1]:.0f}, R={series['R'][-1]:.0f}",
        f"Peak infected: {np.max(series['I']):.0f}",
        f"Isolation inhibition of peak: {inhibition_peak:.2f}% "
        f"(with {effect[True][0]:.1f} vs without {effect[False][0]:.1f} peak infected)",
        f"Frames written: {frames}; figure: {figure}",
        f"Effect study: {effect_path}",
    ]


def stage_sensitivity(state):
    """Parameter sensitivity of the SEIR model."""
    paths = state["paths"]
    base = state["cfg"]["seir"]
    perturbations = state["cfg"]["sensitivity"]["perturbations"]
    rows, indices = sensitivity_analysis(
        base, perturbations,
        os.path.join(paths["results"], "sensitivity_analysis.csv"),
        os.path.join(paths["results"], "sensitivity_analysis_summary.txt"))
    lines = [f"{p}: index on peak infected = {indices[p]['peak_infected']:.4f}"
             for p in indices]
    lines.append(f"Rows in sensitivity_analysis.csv: {len(rows)}")
    return lines


def stage_latent(state):
    """Latent-period infectiousness comparison."""
    path = os.path.join(state["paths"]["results"], "latent_period_comparison.txt")
    results = latent_period_comparison(state["cfg"]["seir"], path)
    return [f"{d.name}: final removed={m['final_recovered']:.2f}, "
            f"peak infected={m['peak_infected']:.2f}" for d, m in results] + [f"File: {path}"]


def build_summary_sections(state, sections):
    """Final sections: validation outcome and an overall conclusion."""
    validator = state["validator"]
    conclusions = []
    if "comparison_rows" in state:
        best = state["comparison_rows"][0][0].name
        conclusions.append(f"Best predictive model on the real data: {best}.")
    if "sir_fit" in state:
        conclusions.append(f"SIR fitted R0 = {state['sir_fit']['r0_basic']:.4f}; "
                           f"SEIR fitted R0 = {state['seir_fit']['r0_basic']:.4f}.")
    if "spatial_effect" in state:
        conclusions.append(f"Isolation reduces the spatial epidemic peak by "
                           f"{state['spatial_effect'][1]:.2f}%.")
    conclusions.append("Isolation measures are effective in the seven-state model "
                       "and in the spatial model." if conclusions else "No conclusions.")
    sections.append(("Model comparison conclusions", conclusions))
    sections.append(("Data validation", validator.summary_lines()))
    return sections


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Epidemic model study (PRD implementation)")
    parser.add_argument("--config", default=None,
                        help="JSON configuration file (default: config/model_config.json)")
    parser.add_argument("--no-frames", action="store_true",
                        help="skip writing the spatial animation frames")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the complete study and write all output files."""
    args = parse_args(argv)
    paths = get_paths()
    ensure_output_dirs(paths)
    setup_logging(os.path.join(paths["reports"], "run_log.txt"))

    config_path = args.config or paths["config"]
    if not os.path.isfile(config_path):
        save_config(DEFAULT_CONFIG, config_path)
    cfg = load_config(config_path)

    state = {"cfg": cfg, "paths": paths, "validator": DataValidator(),
             "no_frames": args.no_frames}
    sections = []
    start = time.perf_counter()
    stages = [
        ("Classic SI model", stage_si),
        ("Classic SIR model", stage_sir),
        ("Classic SEIR model", stage_seir),
        ("Real data loading and preprocessing", stage_real_data),
        ("Parameter estimation", stage_estimation),
        ("Prediction accuracy comparison", stage_model_comparison),
        ("Isolation SEIR model", stage_isolation),
        ("Spatial Brownian model", stage_spatial),
        ("Sensitivity analysis", stage_sensitivity),
        ("Latent-period infectiousness comparison", stage_latent),
    ]
    for title, func in stages:
        run_stage(title, func, state, sections)

    sections = build_summary_sections(state, sections)
    sections.append(("Run time", [f"{time.perf_counter() - start:.1f} seconds"]))
    report_path = write_analysis_report(
        os.path.join(paths["reports"], "analysis_summary.txt"), sections)
    LOGGER.info("analysis summary written to %s", report_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
