"""Main entry point: runs every model, the real-data pipeline, the isolation and
spatial studies, the sensitivity analysis and writes the analysis report.

Usage::

    python src/main.py [--skip-spatial] [--skip-data] [--seed 2024]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_model_predictions,
    latent_period_comparison,
    sensitivity_analysis,
    summarize_sensitivity,
    write_csv,
    write_latent_comparison,
    write_lines,
    write_model_comparison,
)
from models.isolation_seir_model import DEFAULT_ISOLATION_CONFIG, IsolationSEIRModel  # noqa: E402
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    estimate_seir_parameters,
    estimate_sir_parameters,
    write_parameter_estimation,
)
from settings import (  # noqa: E402
    EPIDEMIC_EXCEL_PATH,
    HUBEI_POPULATION,
    IMAGES_DIR,
    MODEL_CONFIG_PATH,
    PROCESSED_DATA_DIR,
    RAW_CSV_PATH,
    REPORTS_DIR,
    RESULTS_DIR,
    SPATIAL_FRAMES_DIR,
    ensure_directories,
    save_json,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_frame,
    plot_spatial_timeseries,
)

LOGGER = logging.getLogger("main")

SPATIAL_FRAME_INTERVAL = 10  # days between saved animation frames


def setup_logging():
    """Configure console logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def parse_args(argv=None):
    """Parse command-line options."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial Brownian study")
    parser.add_argument("--skip-data", action="store_true", help="skip the real-data pipeline")
    parser.add_argument("--seed", type=int, default=2024, help="random seed for the spatial model")
    return parser.parse_args(argv)


def model_parameter_defaults():
    """Default parameter configuration of every model, saved as JSON."""
    return {
        "SI": SI_DEFAULTS,
        "SIR": SIR_DEFAULTS,
        "SEIR": SEIR_DEFAULTS,
        "isolation_SEIR": DEFAULT_ISOLATION_CONFIG,
        "spatial_brownian": SPATIAL_DEFAULTS,
        "population_hubei": HUBEI_POPULATION,
    }


def _sir_validation_cases():
    """Configurations used to demonstrate parameter validation and edge cases."""
    return [
        ("valid baseline", {}),
        ("gamma = 0 (SI limit, valid)", {"gamma": 0}),
        ("negative beta (negative value)", {"beta": -0.05}),
        ("negative gamma (negative value)", {"gamma": -0.1}),
        ("dt = 2 (out of range)", {"dt": 2}),
        ("dt = 0.3 (incorrect time step)", {"dt": 0.3}),
        ("days = 0 (incorrect time parameter)", {"days": 0}),
        ("N = 0 (abnormal population)", {"N": 0}),
        ("S0 + I0 + R0 > N (abnormal initial conditions)", {"S0": 10000}),
    ]


def run_si_model(summary):
    """Run the SI model and save its figure."""
    result = SIModel().run_simulation()
    plot_si(result, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    summary["SI"] = {"final_infected": float(result["I"][-1]), "final_susceptible": float(result["S"][-1])}


def run_sir_model(summary):
    """Validate parameter edge cases, run the SIR model and save its figures."""
    validation_lines = []
    for label, cfg in _sir_validation_cases():
        try:
            SIRModel(cfg).run_simulation()
            validation_lines.append(f"{label}: accepted")
        except ValueError as exc:
            validation_lines.append(f"{label}: rejected -> {exc}")
            LOGGER.warning("SIR parameter check '%s' rejected: %s", label, exc)

    model = SIRModel()
    result = model.run_simulation()
    plot_sir(result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    summary["SIR"] = {
        "R0": model.basic_reproduction_number(),
        "peak_infected": float(result["I"].max()),
        "final_recovered": float(result["R"][-1]),
        "validation": validation_lines,
    }


def run_seir_model(summary):
    """Run the SEIR model, save its figure and summary text."""
    model = SEIRModel()
    result = model.run_simulation()
    plot_seir(result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    peak_index = int(result["I"].argmax())
    lines = [
        "SEIR model summary",
        f"R0 (beta*r/gamma): {result['R0_basic']:.4f}",
        f"Peak infected: {result['I'][peak_index]:.2f} on day {peak_index}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Final susceptible: {result['S'][-1]:.2f}",
    ]
    write_lines(lines, os.path.join(PROCESSED_DATA_DIR, "seir_summary.txt"))
    summary["SEIR"] = {"R0": result["R0_basic"], "peak_infected": float(result["I"].max()),
                       "peak_day": peak_index}


def run_real_data_pipeline(summary):
    """Load the Hubei data, preprocess it, fit SIR/SEIR and compare the models."""
    processor = DataProcessor()
    if not processor.load_raw_data(EPIDEMIC_EXCEL_PATH):
        raise RuntimeError(f"cannot load data file {EPIDEMIC_EXCEL_PATH}")
    write_lines(processor.match_log, os.path.join(RESULTS_DIR, "data_matching_log.txt"))
    summary["data_matching"] = {"mapping_accuracy": f"{processor.match_accuracy:.0%}",
                                "mapping": processor.column_mapping}
    issues = processor.validate_raw_data()
    summary["data_integrity_issues"] = issues or ["none"]
    processor.save_raw_csv(RAW_CSV_PATH)

    processor.preprocess()
    comps = processor.compute_compartments(HUBEI_POPULATION, latent_days=5)
    processor.save_processed_data(PROCESSED_DATA_DIR, comps)

    obs_i = comps["I"]
    obs_r = comps["R"]
    s0, e0, i0, r0 = comps["S"][0], comps["E"][0], max(comps["I"][0], 1.0), comps["R"][0]

    sir_fit = estimate_sir_parameters(obs_i, obs_r, HUBEI_POPULATION, s0, i0, r0)
    seir_fit = estimate_seir_parameters(obs_i, obs_r, HUBEI_POPULATION, s0, e0, i0, r0)
    write_parameter_estimation(
        [sir_fit, seir_fit], os.path.join(RESULTS_DIR, "parameter_estimation.txt")
    )

    predictions = {"SIR": sir_fit["predicted"], "SEIR": seir_fit["predicted"]}
    rows = compare_model_predictions(obs_i, obs_r, predictions)
    write_model_comparison(rows, os.path.join(RESULTS_DIR, "model_comparison.txt"))

    time = comps["time"]
    plot_real_data_fit(time, obs_i, obs_r, predictions, os.path.join(IMAGES_DIR, "real_data_fit.png"))

    latent = latent_period_comparison()
    write_latent_comparison(latent, os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))

    summary["parameter_estimation"] = {
        "SIR": {"parameters": sir_fit["parameters"], "R0": sir_fit["R0"], "metrics": sir_fit["metrics"]},
        "SEIR": {"parameters": seir_fit["parameters"], "R0": seir_fit["R0"], "metrics": seir_fit["metrics"]},
    }
    summary["prediction_accuracy"] = [
        f"{row['model']}: MSE_I={row['MSE_I']:.4f}, MAE_I={row['MAE_I']:.4f}, "
        f"MSE_R={row['MSE_R']:.4f}, MAE_R={row['MAE_R']:.4f}" for row in rows
    ]
    summary["model_comparison"] = f"best model by mean MSE: {rows[0]['model']}" if rows else "no rows"
    summary["latent_period"] = latent["difference"]


def _isolation_arrays(model):
    """Collect the solved isolation-model arrays into a dict."""
    return {name: getattr(model, name) for name in ("time", "S", "E", "I", "Sq", "Eq", "H", "R")}


def run_isolation_model(summary):
    """Run the isolation SEIR model with and without isolation measures."""
    cfg = dict(DEFAULT_ISOLATION_CONFIG)
    isolated_model = IsolationSEIRModel(cfg)
    isolated_model.solve_ode()
    baseline_cfg = dict(cfg, q=0.0, alpha=0.0, lambda_val=0.0, deltaH=0.0, deltaI=0.0, gammaI=0.0)
    baseline_model = IsolationSEIRModel(baseline_cfg)
    baseline_model.solve_ode()

    baseline = _isolation_arrays(baseline_model)
    isolated = _isolation_arrays(isolated_model)
    plot_isolation_comparison(baseline, isolated, os.path.join(IMAGES_DIR, "isolation_comparison.png"))

    base_peak = float(baseline["I"].max())
    iso_peak = float(isolated["I"].max())
    summary["isolation"] = {
        "peak_infected_without_isolation": base_peak,
        "peak_infected_with_isolation": iso_peak,
        "peak_reduction_pct": 100.0 * (base_peak - iso_peak) / base_peak if base_peak > 0 else 0.0,
        "final_susceptible_without": float(baseline["S"][-1]),
        "final_susceptible_with": float(isolated["S"][-1]),
    }


def run_spatial_model(summary, seed):
    """Run the spatial Brownian model, save frames and time series, and test isolation."""
    from visualization import plot_spatial_frame as _frame  # local alias for clarity

    cfg = dict(SPATIAL_DEFAULTS, seed=seed)
    model = SpatialBrownianModel(cfg)
    history = model.run_simulation()
    plot_spatial_timeseries(history, os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))

    for day in sorted(model.snapshots):
        if day % SPATIAL_FRAME_INTERVAL == 0:
            _frame(model.snapshots[day], day, model.grid_size,
                   os.path.join(SPATIAL_FRAMES_DIR, f"frame_{day}.png"))

    no_isolation = SpatialBrownianModel(dict(cfg, v1=0.0, v2=0.0)).run_simulation()
    summary["spatial"] = {
        "final_recovered_with_isolation": int(history["R"][-1]),
        "final_recovered_without_isolation": int(no_isolation["R"][-1]),
        "peak_exposed_plus_infected_with_isolation": int((history["E"] + history["I"]).max()),
        "peak_exposed_plus_infected_without_isolation": int((no_isolation["E"] + no_isolation["I"]).max()),
        "frames_saved": len([d for d in model.snapshots if d % SPATIAL_FRAME_INTERVAL == 0]),
    }


def run_sensitivity(summary):
    """Sensitivity analysis of the SEIR model; writes CSV and summary text."""
    rows = sensitivity_analysis()
    write_csv(rows, os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"))
    lines = summarize_sensitivity(rows)
    write_lines(lines, os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"))
    summary["sensitivity"] = [line for line in lines if line.strip()][-3:]


def write_analysis_summary(summary, errors):
    """Write the brief analysis report to reports/analysis_summary.txt."""
    lines = ["Analysis summary", "=" * 60, ""]
    for section, content in summary.items():
        lines.append(f"[{section}]")
        if isinstance(content, dict):
            for key, value in content.items():
                lines.append(f"  {key}: {value}")
        elif isinstance(content, (list, tuple)):
            for item in content:
                lines.append(f"  - {item}")
        else:
            lines.append(f"  {content}")
        lines.append("")
    lines.append("[errors]")
    if errors:
        lines.extend(f"  - {err}" for err in errors)
    else:
        lines.append("  none")
    lines.append("")
    return write_lines(lines, os.path.join(REPORTS_DIR, "analysis_summary.txt"))


def main(argv=None):
    """Program entry point. Returns 0 on success."""
    args = parse_args(argv)
    setup_logging()
    ensure_directories()
    save_json(model_parameter_defaults(), MODEL_CONFIG_PATH)

    summary = {}
    errors = []
    steps = [
        ("SI model", lambda: run_si_model(summary)),
        ("SIR model", lambda: run_sir_model(summary)),
        ("SEIR model", lambda: run_seir_model(summary)),
        ("isolation SEIR model", lambda: run_isolation_model(summary)),
        ("sensitivity analysis", lambda: run_sensitivity(summary)),
    ]
    if not args.skip_data:
        steps.append(("real data pipeline", lambda: run_real_data_pipeline(summary)))
    if not args.skip_spatial:
        steps.append(("spatial Brownian model", lambda: run_spatial_model(summary, args.seed)))

    for name, step in steps:
        LOGGER.info("Running %s", name)
        try:
            step()
        except Exception as exc:  # keep going so that other outputs are still produced
            LOGGER.exception("%s failed", name)
            errors.append(f"{name}: {exc}")

    write_analysis_summary(summary, errors)
    LOGGER.info("Finished with %d error(s). Outputs are in the output/ directory.", len(errors))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
