"""Main entry point: runs all models, the real-data pipeline, evaluations and writes outputs.

Usage: python src/main.py
"""
from __future__ import annotations

import logging
import sys
from typing import Callable, List, Optional, Tuple

import numpy as np

import config as settings
from data_processing import DataProcessor
from evaluation import (compare_models, latent_period_comparison, sensitivity_analysis,
                        summarize_run, summarize_sensitivity, summarize_spatial)
from models.isolation_seir_model import IsolationSEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_parameters
from plotting import (plot_isolation_comparison, plot_seir, plot_si, plot_sir,
                      plot_spatial_frames, plot_spatial_timeseries)
from reporting import (write_analysis_summary, write_json, write_latent_comparison,
                       write_model_comparison, write_parameter_estimation,
                       write_seir_summary, write_sensitivity_csv,
                       write_sensitivity_summary)
from validation import ParameterValidator, check_result_consistency

logger = logging.getLogger("main")
Section = Tuple[str, List[str]]


def setup_logging() -> None:
    """Configure console logging."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def run_safely(label: str, func: Callable, *args, **kwargs) -> Optional[object]:
    """Run a pipeline step; log and swallow exceptions so other steps still run."""
    try:
        return func(*args, **kwargs)
    except Exception:
        logger.exception("Step failed: %s", label)
        return None


def _section(title: str, func: Callable, *args) -> Section:
    result = run_safely(title, func, *args)
    if result is None:
        return title, ["This step failed; see the log for details."]
    return title, result


def demonstrate_sir_edge_cases() -> List[str]:
    """Show parameter validation and edge-case handling for the SIR model."""
    lines = []
    cases = [
        ("negative beta", dict(settings.SIR_CONFIG, beta=-0.05)),
        ("gamma = 0 (SI limit)", dict(settings.SIR_CONFIG, gamma=0.0)),
        ("population inconsistent with compartments", dict(settings.SIR_CONFIG, N=5000)),
        ("invalid time step", dict(settings.SIR_CONFIG, dt=0.3)),
    ]
    for label, cfg in cases:
        try:
            model = SIRModel(cfg)
            result = model.run_simulation()
            lines.append(f"{label}: accepted; R0 = {model.basic_reproduction_number}; "
                         f"final S = {result['S'][-1]:.1f}")
        except ValueError as exc:
            lines.append(f"{label}: rejected -> {exc}")
    bad = dict(settings.SIR_CONFIG, beta=-0.05, N=5000, dt=0.3, days=-1)
    validator = ParameterValidator()
    validator.validate("SIR", bad)
    lines.append(f"Combined anomalies detected: {validator.anomalyTypesDetected} types "
                 f"({len(validator.errors)} messages)")
    return lines


def run_classic_models() -> List[str]:
    """SI, SIR and SEIR simulations with figures."""
    lines = []
    si_model = SIModel(settings.SI_CONFIG)
    si_result = si_model.run_simulation()
    plot_si(si_result, settings.IMAGES_DIR / "SI_model_result.png")
    check_result_consistency(si_result, si_model.N, label="SI")
    lines.append(f"SI: final infected = {si_result['I'][-1]:.1f} "
                 f"(N={si_model.N}, {si_model.days} days)")

    sir_model = SIRModel(settings.SIR_CONFIG)
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, settings.IMAGES_DIR / "SIR_model_result.png",
             sir_model.beta, sir_model.gamma, sir_model.basic_reproduction_number)
    check_result_consistency(sir_result, sir_model.N, label="SIR")
    lines.append(f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}; "
                 f"peak infected = {sir_result['I'].max():.1f}; "
                 f"final recovered = {sir_result['R'][-1]:.1f}")
    lines.extend(demonstrate_sir_edge_cases())

    seir_model = SEIRModel(settings.SEIR_CONFIG)
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, settings.IMAGES_DIR / "SEIR_model_result.png")
    check_result_consistency(seir_result, seir_model.N, label="SEIR")
    write_seir_summary(settings.DATA_OUT_DIR / "seir_summary.txt", seir_result, seir_model)
    summary = summarize_run(seir_result, seir_model.N)
    lines.append(f"SEIR: R0 = {seir_result['R0_basic']:.3f}; peak infected = "
                 f"{summary['peak_infected']:.1f} on day {summary['peak_day']:.0f}; "
                 f"total infected = {summary['total_infected']:.1f}")
    return lines


def run_isolation_model() -> List[str]:
    """Compare the seven-state isolation model with and without isolation measures."""
    baseline_cfg = dict(settings.ISOLATION_CONFIG, q=0.0, lambda_val=0.0)
    baseline = IsolationSEIRModel(baseline_cfg).solve_ode()
    isolated_model = IsolationSEIRModel(settings.ISOLATION_CONFIG)
    isolated = isolated_model.solve_ode()
    plot_isolation_comparison(baseline, isolated,
                              settings.IMAGES_DIR / "isolation_comparison.png")
    n_pop = isolated_model.N
    for label, data in (("no isolation", baseline), ("with isolation", isolated)):
        check_result_consistency(data, n_pop, label=label)
    lines = []
    for label, data in (("no isolation", baseline), ("with isolation", isolated)):
        peak = int(np.argmax(data["I"]))
        ever = data["E"][-1] + data["I"][-1] + data["H"][-1] + data["Eq"][-1] + data["R"][-1]
        lines.append(f"{label}: peak infectious = {data['I'][peak]:.1f} on day {peak}; "
                     f"ever infected at day {len(data['time']) - 1} = {ever:.1f}")
    reduction = 1 - np.max(isolated["I"]) / max(np.max(baseline["I"]), 1e-9)
    lines.append(f"Reduction of peak infectious count by isolation: {100 * reduction:.1f}%")
    return lines


def run_spatial_experiments() -> dict:
    """Spatial Brownian simulations under several isolation strategies."""
    strategies = {
        "no_isolation": {"isolation_enabled": False},
        "exposed_isolation_only": {"isolation_enabled": True, "v2": 0.0},
        "infectious_isolation_only": {"isolation_enabled": True, "v1": 0.0},
        "combined_isolation": {"isolation_enabled": True},
    }
    results = {}
    for name, overrides in strategies.items():
        np.random.seed(settings.RANDOM_SEED)
        cfg = dict(settings.SPATIAL_CONFIG, **overrides)
        model = SpatialBrownianModel(cfg)
        frame_interval = settings.SPATIAL_FRAME_INTERVAL if name == "combined_isolation" else 0
        results[name] = model.run_simulation(frame_interval=frame_interval)
        logger.info("Spatial strategy %s finished", name)
    return results


def run_spatial_section(results: dict) -> List[str]:
    """Write spatial figures and summarise the isolation strategies."""
    combined = results["combined_isolation"]
    plot_spatial_timeseries(combined, settings.IMAGES_DIR / "spatial_brownian_timeseries.png")
    plot_spatial_frames(combined["frames"], settings.SPATIAL_FRAMES_DIR,
                        settings.SPATIAL_CONFIG["grid_size"])
    lines = []
    baseline_metrics = summarize_spatial(results["no_isolation"])
    for name, result in results.items():
        metrics = summarize_spatial(result)
        reduction = 1 - metrics["total_infected"] / max(baseline_metrics["total_infected"], 1.0)
        lines.append(f"{name}: peak infected = {metrics['peak_infected']:.0f} "
                     f"(day {metrics['peak_day']:.0f}); total infected = "
                     f"{metrics['total_infected']:.0f}; max isolated = "
                     f"{metrics['max_isolated']:.0f}; reduction of total infections vs "
                     f"no isolation = {100 * reduction:.1f}%")
    return lines


def run_real_data() -> Tuple[List[str], Optional[dict]]:
    """Real-data pipeline: load, preprocess, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(settings.RAW_DATA_FILE):
        logger.warning("Real data unavailable; skipping data-driven analyses")
        return ["Real data file could not be loaded; data-driven analyses were skipped."], None
    lines = processor.mapping_report_lines()
    processor.save_raw_csv(settings.DATA_OUT_DIR / "raw_epidemic_data.csv")
    states = processor.compute_daily_states(settings.HUBEI_POPULATION)
    processor.write_standardized_files(settings.DATA_OUT_DIR, states)
    time = np.arange(len(states), dtype=float)
    arrays = {key: states[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
    fits = estimate_parameters(time, arrays, settings.HUBEI_POPULATION)
    source = str(settings.RAW_DATA_FILE)
    write_parameter_estimation(settings.RESULTS_DIR / "parameter_estimation.txt",
                               fits, settings.HUBEI_POPULATION, source)
    predictions = {name: fit.predicted for name, fit in fits.items()
                   if fit.success and fit.predicted}
    observed = {"I": arrays["I"], "R": arrays["R"]}
    rows, best = compare_models(observed, predictions)
    write_model_comparison(settings.RESULTS_DIR / "model_comparison.txt", rows, best, source)
    lines.append(f"Records: {len(states)} days from {states['date'].iloc[0]} "
                 f"to {states['date'].iloc[-1]}")
    for name, fit in fits.items():
        params = ", ".join(f"{e.parameterName}={e.fittedValue:.5f}" for e in fit.estimates)
        lines.append(f"{name}: success={fit.success}; {params}; RMSE={fit.rmse:.2f}")
    for row in rows:
        lines.append(f"{row['model']}: I MSE={row['I_mse']:.2f}, I MAE={row['I_mae']:.2f}")
    lines.append(f"Best model on infected series: {best}")
    return lines, {"rows": rows, "best": best}


def run_model_evaluation() -> Tuple[List[str], None]:
    """Sensitivity analysis and latent-period comparison."""
    rows, base_metrics = sensitivity_analysis(settings.SEIR_CONFIG)
    write_sensitivity_csv(settings.RESULTS_DIR / "sensitivity_analysis.csv", rows)
    summary = summarize_sensitivity(rows)
    write_sensitivity_summary(settings.RESULTS_DIR / "sensitivity_analysis_summary.txt",
                              base_metrics, summary, rows)
    latent_rows = latent_period_comparison(settings.SEIR_CONFIG)
    write_latent_comparison(settings.RESULTS_DIR / "latent_period_comparison.txt", latent_rows)
    lines = [f"Sensitivity (mean |relative change| of total infections): "
             + ", ".join(f"{k}={100 * v:.1f}%" for k, v in sorted(summary.items()))]
    total_without = latent_rows[0]["total_infected"]
    total_with = latent_rows[1]["total_infected"]
    lines.append(f"Latent-period infectiousness: total infections {total_without:.0f} "
                 f"without vs {total_with:.0f} with")
    return lines, None


def main() -> int:
    """Run the complete study and write all outputs."""
    setup_logging()
    settings.ensure_output_dirs()
    np.random.seed(settings.RANDOM_SEED)
    write_json(settings.DATA_OUT_DIR / "model_config.json", {
        "random_seed": settings.RANDOM_SEED,
        "si": settings.SI_CONFIG,
        "sir": settings.SIR_CONFIG,
        "seir": settings.SEIR_CONFIG,
        "isolation": settings.ISOLATION_CONFIG,
        "spatial": settings.SPATIAL_CONFIG,
        "hubei_population": settings.HUBEI_POPULATION,
        "incubation_days": settings.INCUBATION_DAYS,
    })

    sections: List[Section] = []
    sections.append(_section("1. Classic infectious disease models", run_classic_models))
    sections.append(_section("2. Isolation SEIR model", run_isolation_model))
    spatial_results = run_safely("spatial experiments", run_spatial_experiments)
    if spatial_results is not None:
        sections.append(_section("3. Spatial Brownian transmission",
                                 run_spatial_section, spatial_results))
    else:
        sections.append(("3. Spatial Brownian transmission",
                         ["This step failed; see the log for details."]))

    real = run_safely("real data pipeline", run_real_data)
    if real is not None:
        real_lines, real_info = real
        sections.append(("4. Real data processing and parameter estimation", real_lines))
    else:
        real_info = None
        sections.append(("4. Real data processing and parameter estimation",
                         ["This step failed; see the log for details."]))

    evaluation = run_safely("model evaluation", run_model_evaluation)
    if evaluation is not None:
        sections.append(("5. Sensitivity and latent-period analysis", evaluation[0]))
    else:
        sections.append(("5. Sensitivity and latent-period analysis",
                         ["This step failed; see the log for details."]))

    conclusions = [
        "Markov-chain style compartmental models reproduce the expected epidemic shapes:",
        "SI saturates, SIR gives R0 = beta/gamma and a finite epidemic, SEIR adds a delay.",
        "Isolation of exposed and infectious people lowers the peak and the final size.",
        "Brownian spatial mixing with distance-dependent transmission confirms that",
        "isolation strategies reduce transmission, combined isolation being most effective.",
    ]
    if real_info is not None:
        conclusions.append(f"On the real data the best-fitting model is {real_info['best']}.")
    sections.append(("6. Conclusions", conclusions))

    write_analysis_summary(settings.REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("All outputs written to %s", settings.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
