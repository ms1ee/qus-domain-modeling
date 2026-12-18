"""Main entry point: runs every model, the data analysis and writes all outputs.

Usage: python src/main.py
"""

import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import (DATA_OUT_DIR, HUBEI_POPULATION, IMAGE_DIR,  # noqa: E402
                    MODEL_PARAMETERS, RAW_DATA_PATH, REPORT_DIR, RESULT_DIR,
                    SPATIAL_FRAME_DIR, ensure_output_dirs, save_config_json)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_latent_infectiousness,  # noqa: E402
                              compute_prediction_metric,
                              sensitivity_analysis, sensitivity_indices,
                              write_latent_comparison, write_model_comparison,
                              write_sensitivity_csv, write_sensitivity_summary)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.spatial_brownian_model import (SpatialBrownianModel,  # noqa: E402
                                           default_isolation_strategies)
from parameter_estimation import (estimate_seir_parameters,  # noqa: E402
                                  estimate_sir_parameters,
                                  write_estimation_report)
from report import write_analysis_summary, write_lines  # noqa: E402
from validation import check_raw_table  # noqa: E402
from visualization import (plot_isolation_comparison, plot_seir,  # noqa: E402
                           plot_si, plot_sir, plot_spatial_timeseries,
                           save_spatial_frame)

logger = logging.getLogger("epidemic")


def _collect(name, func, *args):
    """Run a stage; return its lines or a failure message. Errors never stop the pipeline."""
    try:
        result = func(*args)
        return result if result is not None else []
    except Exception as exc:  # keep going so one failing stage does not hide the rest
        logger.exception("Stage '%s' failed", name)
        return [f"Stage '{name}' failed: {exc}"]


def run_classic_models(context):
    """SI, SIR and SEIR simulations with their figures."""
    lines = []
    si_result = SIModel(MODEL_PARAMETERS["SI"]).run_simulation()
    plot_si(si_result, IMAGE_DIR / "SI_model_result.png")
    lines.append(f"SI: final infected = {si_result['I'][-1]:.2f} "
                 f"of N = {MODEL_PARAMETERS['SI']['N']} after {MODEL_PARAMETERS['SI']['days']} days")

    sir_model = SIRModel(MODEL_PARAMETERS["SIR"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, IMAGE_DIR / "SIR_model_result.png")
    lines.append(f"SIR: basic reproduction number R0 = beta/gamma = "
                 f"{sir_model.basic_reproduction_number:.3f}")
    lines.append(f"SIR: peak infected = {sir_result['I'].max():.2f}, "
                 f"final recovered = {sir_result['R'][-1]:.2f}")

    seir_model = SEIRModel()
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, IMAGE_DIR / "SEIR_model_result.png")
    summary = [
        "SEIR model summary (PRD parameters)",
        f"N = {seir_model.N:.0f}, beta = {seir_model.beta}, sigma = {seir_model.sigma}, "
        f"gamma = {seir_model.gamma}",
        f"R0_basic = {seir_result['R0_basic']:.4f}",
        f"Peak infected = {seir_result['I'].max():.4f} on day {int(np.argmax(seir_result['I']))}",
        f"Final S = {seir_result['S'][-1]:.4f}, E = {seir_result['E'][-1]:.4f}, "
        f"I = {seir_result['I'][-1]:.4f}, R = {seir_result['R'][-1]:.4f}",
    ]
    write_lines(DATA_OUT_DIR / "seir_summary.txt", summary)
    lines.append(f"SEIR: R0_basic = {seir_result['R0_basic']:.3f}, "
                 f"peak infected = {seir_result['I'].max():.4f}")
    context["sir_result"] = sir_result
    context["seir_result"] = seir_result
    return lines


def run_data_pipeline(context):
    """Load the Hubei data, validate it, and write the S, E, I, R daily files."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_PATH):
        logger.warning("Real data unavailable; data-driven analyses are skipped")
        return [f"Raw data not available at {RAW_DATA_PATH}; data-driven analyses skipped."]
    issues = check_raw_table(processor.raw_data)
    states = processor.compute_daily_states(HUBEI_POPULATION, MODEL_PARAMETERS["DATA"]["incubation_days"])
    processor.save_state_series(states, DATA_OUT_DIR)
    context["states"] = states
    lines = [
        f"Records used: {len(states)} days "
        f"({states['date'].iloc[0]} to {states['date'].iloc[-1]})",
        "Integrity issues: " + ("none" if not issues else "; ".join(issues)),
        f"Peak active infected (data): {states['I'].max():.1f} on day {int(states['I'].idxmax())}",
        f"Final cumulative removed (data): {states['R'].iloc[-1]:.1f}",
        "Daily series written to output/data (s.txt, i.txt, r.txt, e.txt).",
    ]
    return lines


def run_parameter_estimation(context):
    """Fit SIR and SEIR to the Hubei data and write the estimation report."""
    states = context["states"]
    infected = states["I"].to_numpy(dtype=float)
    recovered = states["R"].to_numpy(dtype=float)
    exposed = states["E"].to_numpy(dtype=float)
    sir = estimate_sir_parameters(infected, recovered, HUBEI_POPULATION)
    seir = estimate_seir_parameters(exposed, infected, recovered, HUBEI_POPULATION)
    write_estimation_report(RESULT_DIR / "parameter_estimation.txt", [sir, seir])
    context["estimates"] = {"SIR": sir, "SEIR": seir}
    lines = []
    for outcome in (sir, seir):
        params = ", ".join(f"{r.parameter_name}={r.estimated_value:.5g}" for r in outcome.results)
        lines.append(f"{outcome.model_name}: {params}; RMSE={outcome.rmse:.4f}; "
                     f"converged={outcome.converged}")
    return lines


def run_model_comparison(context):
    """Compare prediction errors of the fitted SIR and SEIR models on the data."""
    states = context["states"]
    infected = states["I"].to_numpy(dtype=float)
    recovered = states["R"].to_numpy(dtype=float)
    metrics = []
    for name, outcome in context["estimates"].items():
        metrics.append(compute_prediction_metric(f"{name} (infected)", infected, outcome.fitted[:, 0]))
        metrics.append(compute_prediction_metric(f"{name} (recovered)", recovered, outcome.fitted[:, 1]))
    write_model_comparison(RESULT_DIR / "model_comparison.txt", metrics)
    context["metrics"] = metrics
    return [f"{m.model_name}: MSE={m.mse:.4g}, MAE={m.mae:.4g}, R^2="
            f"{'n/a' if m.r_squared is None else format(m.r_squared, '.4f')}" for m in metrics]


def run_sensitivity(context):
    """Sensitivity of the SEIR outputs to beta, sigma and gamma."""
    rows = sensitivity_analysis()
    write_sensitivity_csv(rows, RESULT_DIR / "sensitivity_analysis.csv")
    indices = sensitivity_indices()
    write_sensitivity_summary(RESULT_DIR / "sensitivity_analysis_summary.txt", indices)
    context["sensitivity_indices"] = indices
    return [f"{name}: peak index={vals['peak']:.4f}, final-size index={vals['final']:.4f}"
            for name, vals in indices.items()]


def run_latent_comparison(context):
    """Compare SEIR outcomes with and without latent-period infectiousness."""
    rows = compare_latent_infectiousness(latent_factor=1.0)
    write_latent_comparison(RESULT_DIR / "latent_period_comparison.txt", rows)
    return [f"{'with' if r.includes_latent_infectiousness else 'without'} latent infectiousness: "
            f"peak={r.peak_infected:.4f}, final size={r.final_epidemic_size:.4f}" for r in rows]


def _isolation_metrics(model):
    """Peak infected, final recovered and approximate total infections for a solved model."""
    ever_infected = model.N - model.S[-1] - model.Sq[-1]
    return float(np.max(model.I)), float(model.R[-1]), float(ever_infected)


def run_isolation_model(context):
    """Seven-state isolation SEIR model: with and without isolation."""
    base = dict(MODEL_PARAMETERS["ISOLATION_SEIR"])
    no_iso_cfg = dict(base)
    no_iso_cfg["q"] = 0.0
    before = IsolationSEIRModel(no_iso_cfg)
    before.solve_ode()
    after = IsolationSEIRModel(base)
    after.solve_ode()
    plot_isolation_comparison(before, after, IMAGE_DIR / "isolation_comparison.png")
    peak_b, final_b, ever_b = _isolation_metrics(before)
    peak_a, final_a, ever_a = _isolation_metrics(after)
    peak_red = 100.0 * (1.0 - peak_a / peak_b) if peak_b > 0 else 0.0
    ever_red = 100.0 * (1.0 - ever_a / ever_b) if ever_b > 0 else 0.0
    context["isolation_effect"] = {"peak_reduction_pct": peak_red, "ever_infected_reduction_pct": ever_red}
    return [
        f"Without isolation: peak infected = {peak_b:.1f}, cumulative infections = {ever_b:.1f}",
        f"With isolation (q={base['q']}): peak infected = {peak_a:.1f}, "
        f"cumulative infections = {ever_a:.1f}",
        f"Isolation reduces peak infected by {peak_red:.2f}% and cumulative infections by {ever_red:.2f}%",
    ]


def run_spatial_model(context):
    """Spatial Brownian simulations for each isolation strategy, plus figures and frames."""
    base = dict(MODEL_PARAMETERS["SPATIAL"])
    outcomes = {}
    lines = []
    for strategy in default_isolation_strategies():
        cfg = dict(base)
        cfg["v1"] = strategy.exposed_isolation_rate
        cfg["v2"] = strategy.infectious_isolation_rate
        cfg["isolation_duration"] = strategy.isolation_duration_days
        model = SpatialBrownianModel(cfg)
        result = model.run_simulation()
        outcomes[strategy.name] = (model, result)

    baseline_result = outcomes["no_isolation"][1]
    baseline_peak = float(np.max(baseline_result["I"]))
    for name, (model, result) in outcomes.items():
        peak = float(np.max(result["I"]))
        ever = float(model.num_individuals - result["S"][-1])
        reduction = 100.0 * (1.0 - peak / baseline_peak) if baseline_peak > 0 else 0.0
        lines.append(f"{name}: peak infected = {peak:.1f}, ever infected = {ever:.1f}, "
                     f"peak reduction vs no isolation = {reduction:.2f}%")

    combined_model, combined_result = outcomes["combined_isolation"]
    plot_spatial_timeseries(combined_result, IMAGE_DIR / "spatial_brownian_timeseries.png",
                            baseline=baseline_result)
    grid = base["grid_size"]
    for index, snapshot in enumerate(combined_model.snapshots):
        save_spatial_frame(snapshot, grid, SPATIAL_FRAME_DIR / f"frame_{index}.png",
                           title=f"Day {snapshot['day']} (combined isolation)")
    lines.append(f"Animation frames written: {len(combined_model.snapshots)} in {SPATIAL_FRAME_DIR}")
    context["spatial_outcomes"] = outcomes
    return lines


def _model_fit_lines(context):
    """Model fit assessment derived from the estimation and metric results."""
    lines = []
    for name, outcome in context.get("estimates", {}).items():
        lines.append(f"{name}: RMSE = {outcome.rmse:.4f}, converged = {outcome.converged}")
    for metric in context.get("metrics", []):
        if metric.r_squared is not None:
            lines.append(f"{metric.model_name}: R^2 = {metric.r_squared:.4f}")
    return lines


def _conclusion_lines(context):
    """Model comparison conclusions."""
    lines = []
    infected = [m for m in context.get("metrics", []) if "(infected)" in m.model_name]
    if infected:
        best = min(infected, key=lambda m: m.mse)
        lines.append(f"Lowest error on infected series: {best.model_name} (MSE={best.mse:.4g})")
    effect = context.get("isolation_effect")
    if effect:
        lines.append(f"Isolation lowers the peak by {effect['peak_reduction_pct']:.2f}% "
                     f"in the compartment model")
    return lines


def main():
    """Run all stages and write the outputs. Returns a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ensure_output_dirs()
    try:
        save_config_json()
    except OSError as exc:
        logger.error("Could not write configuration JSON: %s", exc)

    context = {}
    sections = {}
    sections["Classic model simulations"] = _collect("classic models", run_classic_models, context)
    sections["Data preprocessing"] = _collect("data pipeline", run_data_pipeline, context)
    if "states" in context:
        sections["Parameter estimation"] = _collect("parameter estimation", run_parameter_estimation, context)
        sections["Prediction accuracy"] = _collect("model comparison", run_model_comparison, context)
    else:
        sections["Parameter estimation"] = ["Skipped: no processed data."]
        sections["Prediction accuracy"] = ["Skipped: no processed data."]
    sections["Sensitivity analysis"] = _collect("sensitivity", run_sensitivity, context)
    sections["Latent period comparison"] = _collect("latent comparison", run_latent_comparison, context)
    sections["Isolation SEIR model"] = _collect("isolation model", run_isolation_model, context)
    sections["Spatial Brownian model"] = _collect("spatial model", run_spatial_model, context)
    sections["Model fit assessment"] = _model_fit_lines(context)
    sections["Model comparison conclusions"] = _conclusion_lines(context)

    try:
        write_analysis_summary(REPORT_DIR / "analysis_summary.txt", sections)
    except OSError as exc:
        logger.error("Could not write analysis summary: %s", exc)
        return 1
    logger.info("All outputs written under %s", REPORT_DIR.parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
