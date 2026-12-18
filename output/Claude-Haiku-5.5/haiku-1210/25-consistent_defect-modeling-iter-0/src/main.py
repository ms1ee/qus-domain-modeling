"""Main entry point: runs the complete PRD pipeline and writes every output.

Usage:
    python src/main.py [--skip-data] [--skip-spatial] [--verbose]
"""

from __future__ import annotations

import argparse
import logging
import sys

import numpy as np
import pandas as pd

import config
from data_management import check_result_consistency, save_json, write_dataframe_csv
from data_processing import DataProcessor
from model_evaluation import (
    ModelEvaluator,
    SensitivityAnalyzer,
    compare_latent_infectiousness,
    write_latent_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel
from models.isolation_strategy import standard_strategies
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator
from reporting import write_analysis_summary
from visualization import (
    plot_data_fit,
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("epidemic")


def setup_logging(verbose: bool) -> None:
    """Configure console logging."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def write_model_configuration() -> None:
    """Store all parameter presets as a JSON configuration file."""
    save_json(
        {
            "SI": config.SI_PARAMS,
            "SIR": config.SIR_PARAMS,
            "SEIR": config.SEIR_PARAMS,
            "ISOLATION_SEIR": config.ISOLATION_SEIR_PARAMS,
            "SPATIAL": config.SPATIAL_PARAMS,
            "ISOLATION_STRATEGIES": [s.to_dict() for s in standard_strategies()],
            "HUBEI_POPULATION": config.HUBEI_POPULATION,
            "INCUBATION_DAYS": config.DEFAULT_INCUBATION_DAYS,
        },
        config.MODEL_CONFIG_FILE,
    )


def demonstrate_sir_edge_cases() -> list[str]:
    """Run the SIR validation/edge-case handling on known anomalous inputs."""
    cases = {
        "negative beta": {"beta": -0.05},
        "gamma = 0 (valid, SI limit)": {"gamma": 0.0},
        "abnormal initial sum": {"S0": 100.0},
        "zero simulation days": {"days": 0},
        "negative population": {"N": -10},
        "non-numeric beta": {"beta": "fast"},
    }
    messages = []
    for label, override in cases.items():
        params = dict(config.SIR_PARAMS)
        params.update(override)
        try:
            model = SIRModel(params)
            model.run_simulation()
            messages.append(f"{label}: accepted (R0={model.basic_reproduction_number})")
        except ValueError as exc:
            messages.append(f"{label}: rejected -> {exc}")
    return messages


def run_classic_models(context: dict) -> None:
    """SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel(config.SI_PARAMS).run_simulation()
    plot_si_result(si_result, config.IMAGES_DIR / "SI_model_result.png")

    sir_result = SIRModel(config.SIR_PARAMS).run_simulation()
    plot_sir_result(sir_result, config.IMAGES_DIR / "SIR_model_result.png")

    seir_model = SEIRModel(config.SEIR_PARAMS)
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, config.IMAGES_DIR / "SEIR_model_result.png")

    summary = [
        f"SEIR model summary (N={seir_model.N}, days={config.SEIR_PARAMS['days']})",
        f"R0 (beta*r/gamma): {seir_result['R0_basic']:.4f}",
        f"Peak infectious: {seir_result['I'].max():.4f} on day {int(np.argmax(seir_result['I']))}",
        f"Final recovered: {seir_result['R'][-1]:.4f}",
        f"Final susceptible: {seir_result['S'][-1]:.4f}",
        f"Attack rate: {(seir_model.N - seir_result['S'][-1]) / seir_model.N:.4%}",
    ]
    config.DATA_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_OUT_DIR / "seir_summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")

    issues = {
        "SI": check_result_consistency(si_result, config.SI_PARAMS["N"], ("S", "I")),
        "SIR": check_result_consistency(sir_result, config.SIR_PARAMS["N"], ("S", "I", "R")),
        "SEIR": check_result_consistency(seir_result, config.SEIR_PARAMS["N"], ("S", "E", "I", "R")),
    }
    for name, problems in issues.items():
        if problems:
            logger.warning("%s consistency issues: %s", name, problems)
        else:
            logger.info("%s result consistency check passed", name)

    context["classic"] = {"SI": si_result, "SIR": sir_result, "SEIR": seir_result}
    context["sir_edge_cases"] = demonstrate_sir_edge_cases()
    context["consistency_issues"] = issues


def run_data_pipeline(context: dict) -> None:
    """Load real data, derive states, estimate parameters and compare predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(config.EPIDEMIC_DATA_FILE):
        logger.error("data loading failed; skipping data-driven analysis")
        context["data_error"] = "failed to load " + str(config.EPIDEMIC_DATA_FILE)
        return

    processor.save_raw_csv(config.RAW_CSV_FILE)
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.RESULTS_DIR / "column_matching_log.txt").write_text(
        "\n".join(processor.match_log) + "\n", encoding="utf-8"
    )

    states = processor.compute_states(config.HUBEI_POPULATION, config.DEFAULT_INCUBATION_DAYS)
    processor.export_text_files(states, config.DATA_OUT_DIR)

    estimator = ParameterEstimator(states, config.HUBEI_POPULATION, dt=config.ESTIMATION_DT)
    estimator.fit_all()
    estimator.write_report(config.RESULTS_DIR / "parameter_estimation.txt")

    observed = {"E": states["E"].to_numpy(float), "I": states["I"].to_numpy(float), "R": states["R"].to_numpy(float)}
    evaluator = ModelEvaluator(observed, estimator.predictions)
    evaluator.evaluate()
    evaluator.write_comparison(config.RESULTS_DIR / "model_comparison.txt")
    plot_data_fit(states, estimator.predictions, config.IMAGES_DIR / "data_fit.png")

    context["data"] = {
        "processor": processor,
        "states": states,
        "estimator": estimator,
        "evaluator": evaluator,
    }


def run_isolation_analysis(context: dict) -> None:
    """Compare the isolation SEIR model with and without isolation measures."""
    baseline_cfg = dict(config.ISOLATION_SEIR_PARAMS)
    baseline_cfg.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0})
    before = IsolationSEIRModel(baseline_cfg)
    before.solve_ode()
    after = IsolationSEIRModel(config.ISOLATION_SEIR_PARAMS)
    after.solve_ode()
    b = before.get_results()
    a = after.get_results()
    plot_isolation_comparison(b, a, config.IMAGES_DIR / "isolation_comparison.png")

    n = after.N
    metrics = {
        "peak_I_before": float(b["I"].max()),
        "peak_I_after": float(a["I"].max()),
        "peak_reduction_percent": float((1 - a["I"].max() / max(b["I"].max(), 1e-12)) * 100),
        "approx_total_infected_before": float(n - b["S"][-1]),
        "approx_total_infected_after": float(n - a["S"][-1] - a["Sq"][-1]),
        "hospitalised_peak_after": float(a["H"].max()),
    }
    context["isolation"] = metrics


def run_spatial_model(context: dict) -> None:
    """Spatial Brownian simulation, frames, time series and isolation strategy comparison."""
    model = SpatialBrownianModel(config.SPATIAL_PARAMS)
    result = model.run_simulation()
    plot_spatial_timeseries(result, config.IMAGES_DIR / "spatial_brownian_timeseries.png")

    interval = int(config.SPATIAL_PARAMS["frame_interval"])
    frames = [snap for snap in result["snapshots"] if snap["day"] % interval == 0]
    save_spatial_frames(frames, config.SPATIAL_FRAMES_DIR, config.SPATIAL_PARAMS["grid_size"])

    rows = []
    for strategy in standard_strategies(duration_days=14):
        strategy.validate()
        cfg = dict(config.SPATIAL_PARAMS)
        cfg.update(
            v1=strategy.exposed_isolation_rate,
            v2=strategy.infectious_isolation_rate,
            isolation_duration=strategy.duration_days,
        )
        run = SpatialBrownianModel(cfg).run_simulation(store_snapshots=False)
        total = float(config.SPATIAL_PARAMS["num_individuals"])
        rows.append(
            {
                "strategy": strategy.name,
                "exposed_isolation_rate": strategy.exposed_isolation_rate,
                "infectious_isolation_rate": strategy.infectious_isolation_rate,
                "duration_days": strategy.duration_days,
                "peak_infectious": float(run["I"].max()),
                "peak_day": int(np.argmax(run["I"])),
                "total_infected": total - float(run["S"][-1]),
                "mean_isolated": float(run["isolated"].mean()),
            }
        )
    table = pd.DataFrame(rows)
    write_dataframe_csv(table, config.RESULTS_DIR / "spatial_isolation_strategies.csv")
    context["spatial"] = {"result_summary": table, "frames": len(frames)}


def run_analysis(context: dict) -> None:
    """Parameter sensitivity and latent-period infectiousness comparisons."""
    analyzer = SensitivityAnalyzer(config.SEIR_PARAMS)
    analyzer.run()
    analyzer.write_csv(config.RESULTS_DIR / "sensitivity_analysis.csv")
    analyzer.write_summary(config.RESULTS_DIR / "sensitivity_analysis_summary.txt")

    latent = compare_latent_infectiousness(config.SEIR_PARAMS)
    write_latent_comparison(latent, config.RESULTS_DIR / "latent_period_comparison.txt")
    context["sensitivity"] = analyzer
    context["latent"] = latent


def build_report(context: dict) -> None:
    """Assemble the analysis summary report from all available results."""
    sections: list[tuple[str, list[str]]] = []

    data = context.get("data")
    if data is not None:
        estimator: ParameterEstimator = data["estimator"]
        fit_lines = []
        for model, info in estimator.fit_info.items():
            parts = [f"{key}={value:.4g}" for key, value in info.items() if isinstance(value, float)]
            fit_lines.append(f"{model}: " + ", ".join(parts))
        sections.append(("Model fit assessment", fit_lines))

        est_lines = []
        for model, items in estimator.results.items():
            for item in items:
                est_lines.append(
                    f"{model}.{item.parameter_name} = {item.fitted_value:.6g} "
                    f"(std error {item.estimation_error:.3g})"
                )
        sections.append(("Parameter estimation results", est_lines))

        evaluator: ModelEvaluator = data["evaluator"]
        acc_lines = []
        for model, variables in evaluator.errors.items():
            for var, err in variables.items():
                acc_lines.append(f"{model} [{var}]: MSE={err.mse:.4g}, MAE={err.mae:.4g}")
        best = evaluator.best_model("I")
        acc_lines.append(f"Best model for infectious series: {best}")
        sections.append(("Prediction accuracy analysis", acc_lines))
    elif context.get("data_error"):
        sections.append(("Data pipeline", [context["data_error"]]))

    sensitivity: SensitivityAnalyzer | None = context.get("sensitivity")
    if sensitivity is not None:
        sens_lines = [f"{name}: elasticity {value:+.4f}" for name, value in sensitivity.elasticity.items()]
        sections.append(("Sensitivity analysis results", sens_lines))

    latent: pd.DataFrame | None = context.get("latent")
    comparison_lines = []
    if latent is not None and len(latent) > 1:
        base_peak = latent.iloc[0]["peak_infectious"]
        comparison_lines.append(
            f"Latent infectiousness changes the SEIR peak by "
            f"{latent.iloc[1]['peak_change_percent']:+.2f}% (k={latent.iloc[1]['latent_infectivity']}) "
            f"relative to the baseline peak {base_peak:.2f}."
        )
    isolation = context.get("isolation")
    if isolation:
        comparison_lines.append(
            f"Isolation reduces the isolation-model peak infections by "
            f"{isolation['peak_reduction_percent']:.2f}%."
        )
    spatial = context.get("spatial")
    if spatial is not None:
        table = spatial["result_summary"]
        best_row = table.loc[table["total_infected"].idxmin()]
        comparison_lines.append(
            f"Spatial model: strategy '{best_row['strategy']}' gives the fewest total infections "
            f"({best_row['total_infected']:.0f})."
        )
    if context.get("sir_edge_cases"):
        comparison_lines.append("SIR parameter validation checks:")
        comparison_lines.extend("  " + m for m in context["sir_edge_cases"])
    sections.append(("Model comparison conclusions", comparison_lines))

    write_analysis_summary(
        config.REPORTS_DIR / "analysis_summary.txt",
        "Analysis summary: Markov chain and Brownian motion infectious disease models",
        sections,
    )


def main(argv=None) -> int:
    """Run the full pipeline; returns 0 on success, 1 if any step failed."""
    parser = argparse.ArgumentParser(description="Infectious disease model pipeline")
    parser.add_argument("--skip-data", action="store_true", help="skip real-data processing")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial simulation")
    parser.add_argument("--verbose", "-v", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    setup_logging(args.verbose)
    config.ensure_output_dirs()
    context: dict = {}
    failures: list[str] = []

    steps = [
        ("classic models", lambda: run_classic_models(context)),
        ("isolation model", lambda: run_isolation_analysis(context)),
        ("analysis", lambda: run_analysis(context)),
    ]
    if not args.skip_data:
        steps.append(("data pipeline", lambda: run_data_pipeline(context)))
    if not args.skip_spatial:
        steps.append(("spatial model", lambda: run_spatial_model(context)))

    try:
        write_model_configuration()
    except Exception as exc:  # noqa: BLE001
        logger.error("could not write configuration file: %s", exc)

    for name, step in steps:
        logger.info("running step: %s", name)
        try:
            step()
        except Exception as exc:  # noqa: BLE001 - continue with remaining steps
            logger.exception("step '%s' failed: %s", name, exc)
            failures.append(name)

    try:
        build_report(context)
    except Exception as exc:  # noqa: BLE001
        logger.exception("report generation failed: %s", exc)
        failures.append("report")

    if failures:
        logger.error("completed with failures: %s", ", ".join(failures))
        return 1
    logger.info("all steps completed; outputs written to %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
