"""Main entry point of the infectious disease modelling project.

Run from the project root with:

    python src/main.py [--config path/to/model_parameters.json]

The program runs the SI, SIR and SEIR models, processes the Hubei COVID-19
data, estimates parameters, compares models, runs the isolation and spatial
Brownian motion studies, performs sensitivity and latent period analyses and
writes every output file under output/.
"""

import argparse
import logging
import sys

from config import (CONFIG_FILE, DEFAULT_CONFIG, FRAMES_DIR, IMAGES_DIR, PROCESSED_DIR,
                    RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR, ensure_output_dirs,
                    load_config, save_default_config)
from data_processing import DataProcessor
from model_evaluation import (compare_isolation_strategies, compare_models,
                              latent_period_comparison, sensitivity_analysis,
                              write_latent_comparison, write_model_comparison,
                              write_sensitivity_outputs)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import MODEL_SPECS, ParameterEstimator, write_estimation_report
from report import write_analysis_summary, write_text_lines
from visualization import (plot_isolation_comparison, plot_seir, plot_si, plot_sir,
                           plot_spatial_timeseries, save_spatial_frame)

logger = logging.getLogger("main")


def run_step(name, func, *args, **kwargs):
    """Run one pipeline step; log failures and continue with the next step."""
    try:
        result = func(*args, **kwargs)
        logger.info("[done] %s", name)
        return result
    except Exception as exc:  # keep the pipeline going on recoverable errors
        logger.error("[failed] %s: %s", name, exc)
        return None


def demonstrate_sir_edge_cases(base_config):
    """Show that invalid SIR configurations are rejected with clear messages."""
    cases = {
        "gamma = 0 (division by zero)": {"gamma": 0.0},
        "negative transmission rate": {"beta": -0.05},
        "abnormal initial conditions": {"S0": 9000},
        "incorrect time parameter": {"days": -5},
        "abnormal population": {"N": 0},
    }
    for label, override in cases.items():
        try:
            SIRModel({**base_config, **override})
            logger.warning("edge case '%s' was not rejected", label)
        except ValueError as exc:
            logger.info("edge case '%s' rejected: %s", label, exc)


def step_basic_models(cfg, ctx):
    """SI, SIR and SEIR simulations with their figures."""
    si_model = SIModel(cfg["si"])
    ctx["si"] = si_model.run_simulation()
    plot_si(ctx["si"], IMAGES_DIR / "SI_model_result.png")

    demonstrate_sir_edge_cases(cfg["sir"])
    sir_model = SIRModel(cfg["sir"])
    ctx["sir"] = sir_model.run_simulation()
    ctx["sir_r0"] = sir_model.basic_reproduction_number
    plot_sir(ctx["sir"], IMAGES_DIR / "SIR_model_result.png")

    seir_model = SEIRModel(cfg["seir"])
    ctx["seir"] = seir_model.run_simulation()
    plot_seir(ctx["seir"], IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(PROCESSED_DIR / "seir_summary.txt", ctx["seir"])


def write_seir_summary(path, result):
    """Write the SEIR simulation summary to output/data/seir_summary.txt."""
    peak = int(result["I"].argmax())
    lines = [
        "SEIR MODEL SUMMARY",
        f"Simulation days: {len(result['time']) - 1}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious: {result['I'][peak]:.1f} at day {peak}",
        f"Final susceptible: {result['S'][-1]:.1f}",
        f"Final recovered: {result['R'][-1]:.1f}",
    ]
    return write_text_lines(path, lines)


def step_real_data(cfg, ctx):
    """Load the Hubei data, compute daily S/E/I/R and write standardized files."""
    data_cfg = cfg["data"]
    processor = DataProcessor(population=data_cfg["population"],
                              latent_window=data_cfg["latent_window"])
    if not processor.load_raw_data(RAW_DATA_FILE):
        raise RuntimeError(f"could not load real data from {RAW_DATA_FILE}")
    processor.compute_daily_values()
    processor.write_standardized_files(PROCESSED_DIR)
    ctx["data"] = processor.daily_arrays()
    ctx["population"] = data_cfg["population"]
    ctx["holdout"] = int(data_cfg["holdout_days"])


def step_estimation(cfg, ctx):
    """Fit SI, SIR and SEIR models on the training window of the real data."""
    data = ctx["data"]
    n = len(data["I"])
    holdout = ctx["holdout"]
    train_end = n - holdout if n - holdout >= 10 else n
    observed = {k: data[k][:train_end] for k in ("E", "I", "R")}
    est_cfg = cfg["estimation"]
    estimator = ParameterEstimator(algorithms=est_cfg["algorithms"],
                                   max_iterations=est_cfg["max_iterations"],
                                   tolerance=est_cfg["tolerance"])
    fixed = {"SI": {"r": cfg["si"]["r"]}, "SIR": {}, "SEIR": {"r": cfg["seir"]["r"]}}
    results = {}
    for name in MODEL_SPECS:
        result = run_step(f"estimation {name}", estimator.estimate, name, observed,
                          ctx["population"], fixed[name])
        if result is not None:
            results[name] = result
    if not results:
        raise RuntimeError("no model could be estimated")
    write_estimation_report(RESULTS_DIR / "parameter_estimation.txt", results,
                            ctx["population"], train_end - 1, est_cfg["algorithms"])
    ctx["estimates"] = results
    ctx["fixed"] = fixed
    ctx["train_end"] = train_end


def step_model_comparison(cfg, ctx):
    """Compare prediction accuracy of the fitted models."""
    observed = {k: ctx["data"][k] for k in ("E", "I", "R")}
    errors, conclusion = compare_models(ctx["estimates"], observed, ctx["population"],
                                        ctx["holdout"], ctx["fixed"])
    write_model_comparison(RESULTS_DIR / "model_comparison.txt", errors, conclusion)
    ctx["errors"] = errors
    ctx["conclusion"] = conclusion


def step_isolation(cfg, ctx):
    """Compare transmission with and without isolation measures."""
    base = dict(cfg["isolation_seir"])
    baseline_cfg = dict(base)
    baseline_cfg["q"] = 0.0
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(base)
    isolated.solve_ode()

    def pack(model):
        """Collect the arrays needed for the comparison figure."""
        return {"time": model.time, "I": model.I, "H": model.H,
                "isolated": model.Sq + model.Eq,
                "cumulative": base["N"] - model.S - model.Sq}

    plot_isolation_comparison(pack(baseline), pack(isolated),
                              IMAGES_DIR / "isolation_comparison.png")
    ctx["isolation"] = {
        "peak_I_no_isolation": float(baseline.I.max()),
        "peak_I_isolation": float(isolated.I.max()),
        "cumulative_no_isolation": float(pack(baseline)["cumulative"][-1]),
        "cumulative_isolation": float(pack(isolated)["cumulative"][-1]),
    }


def step_spatial(cfg, ctx):
    """Run the spatial Brownian model, saving animation frames and a time series."""
    model = SpatialBrownianModel(cfg["spatial"])
    interval = max(1, int(cfg["experiments"]["frame_interval"]))

    def save_frame(day, current):
        """Save a frame every `interval` days."""
        if day % interval == 0:
            save_spatial_frame(current, day, FRAMES_DIR / f"frame_{day}.png")

    result = model.run_simulation(frame_callback=save_frame)
    plot_spatial_timeseries(result, IMAGES_DIR / "spatial_brownian_timeseries.png")
    ctx["spatial"] = result


def step_spatial_inhibition(cfg, ctx):
    """Quantify the inhibition effect of isolation in the spatial model."""
    ctx["inhibition"] = compare_isolation_strategies(
        cfg["spatial"], runs=cfg["experiments"]["isolation_runs"])


def step_sensitivity(cfg, ctx):
    """Parameter sensitivity analysis of the SEIR model."""
    sens_cfg = cfg["sensitivity"]
    frame = sensitivity_analysis(cfg["seir"], sens_cfg["variations"], sens_cfg["parameters"])
    write_sensitivity_outputs(RESULTS_DIR / "sensitivity_analysis.csv",
                              RESULTS_DIR / "sensitivity_analysis_summary.txt", frame)
    ctx["sensitivity"] = frame


def step_latent_period(cfg, ctx):
    """Compare SEIR models with and without infectiousness during incubation."""
    rows = latent_period_comparison(cfg["seir"],
                                    cfg["latent_comparison"]["latent_infectiousness"])
    write_latent_comparison(RESULTS_DIR / "latent_period_comparison.txt", rows)
    ctx["latent"] = rows


def build_report_sections(ctx):
    """Assemble the sections of the analysis summary."""
    sections = []
    fit_lines = []
    if "si" in ctx:
        fit_lines.append(f"SI: final infectious = {ctx['si']['I'][-1]:.1f}")
    if "sir" in ctx:
        fit_lines.append(f"SIR: R0 = beta/gamma = {ctx.get('sir_r0', float('nan')):.4f}, "
                         f"peak infectious = {ctx['sir']['I'].max():.1f}")
    if "seir" in ctx:
        fit_lines.append(f"SEIR: R0 = {ctx['seir']['R0_basic']:.4f}, "
                         f"peak infectious = {ctx['seir']['I'].max():.1f}")
    sections.append(("Model fit assessment", fit_lines))

    estimate_lines = []
    for name, result in ctx.get("estimates", {}).items():
        params = ", ".join(f"{k}={v:.5g}" for k, v in result.fitted_parameters.items())
        estimate_lines.append(f"{name} ({result.algorithm}): {params}; "
                              f"RMSE = {result.estimation_error:.4g} persons")
    sections.append(("Parameter estimation results", estimate_lines))

    accuracy_lines = []
    for error in ctx.get("errors", []):
        accuracy_lines.append(f"{error.model_name}: MSE={error.mse:.4g}, MAE={error.mae:.4g}, "
                              f"holdout MSE={error.holdout_mse:.4g}, "
                              f"holdout MAE={error.holdout_mae:.4g}")
    sections.append(("Prediction accuracy analysis", accuracy_lines))

    sensitivity_lines = []
    frame = ctx.get("sensitivity")
    if frame is not None and not frame.empty:
        top = frame.loc[frame["peak_change_pct"].abs().idxmax()]
        sensitivity_lines.append(f"Largest peak change: {top['parameter']} at "
                                 f"{top['variation_pct']:+.0f}% "
                                 f"({top['peak_change_pct']:+.2f}% peak change)")
    sections.append(("Sensitivity analysis results", sensitivity_lines))

    comparison_lines = []
    if "conclusion" in ctx:
        comparison_lines.append(ctx["conclusion"])
    for row in ctx.get("latent", []):
        comparison_lines.append(f"Latent variant '{row['variant']}': "
                                f"R0={row['basic_reproduction_number']:.4f}, "
                                f"peak={row['peak_infected']:.1f}")
    if "isolation" in ctx:
        iso = ctx["isolation"]
        comparison_lines.append(f"Isolation (SEIR): peak I {iso['peak_I_no_isolation']:.1f} "
                                f"-> {iso['peak_I_isolation']:.1f}")
    if "inhibition" in ctx:
        inh = ctx["inhibition"]
        comparison_lines.append(
            f"Spatial model: total infections {inh['no_isolation']['total_infected_mean']:.1f} "
            f"-> {inh['isolation']['total_infected_mean']:.1f} "
            f"({inh['reduction_in_total_infections_pct']:.1f}% reduction)")
    sections.append(("Model comparison conclusions", comparison_lines))
    return sections


def step_report(ctx):
    """Write output/reports/analysis_summary.txt."""
    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", build_report_sections(ctx))


def ensure_default_config_file():
    """Write the default configuration file if none exists yet."""
    if not CONFIG_FILE.exists():
        save_default_config(CONFIG_FILE)


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Infectious disease modelling pipeline")
    parser.add_argument("--config", default=None,
                        help="path to a JSON configuration file overriding the defaults")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the complete pipeline and return a process exit code."""
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ensure_output_dirs()
    ensure_default_config_file()
    try:
        cfg = load_config(args.config)
    except (FileNotFoundError, ValueError) as exc:
        logger.error("configuration error: %s", exc)
        return 2
    ctx = {}
    run_step("basic models (SI, SIR, SEIR)", step_basic_models, cfg, ctx)
    if run_step("real data processing", step_real_data, cfg, ctx) is not None:
        run_step("parameter estimation", step_estimation, cfg, ctx)
        if "estimates" in ctx:
            run_step("model comparison", step_model_comparison, cfg, ctx)
    run_step("isolation SEIR model", step_isolation, cfg, ctx)
    run_step("spatial Brownian model", step_spatial, cfg, ctx)
    run_step("spatial isolation inhibition", step_spatial_inhibition, cfg, ctx)
    run_step("sensitivity analysis", step_sensitivity, cfg, ctx)
    run_step("latent period comparison", step_latent_period, cfg, ctx)
    run_step("analysis summary report", step_report, ctx)
    logger.info("outputs written to %s", RESULTS_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
