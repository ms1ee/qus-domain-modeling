"""Command-line entry point for the epidemic modelling program.

Running ``python src/main.py`` executes every module described in the PRD:
classic SI/SIR/SEIR models, Hubei data processing and parameter estimation,
the isolation SEIR model, the spatial Brownian model, sensitivity and
latent-period studies, and the final analysis report.
"""

import argparse
import logging
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402

from config import (  # noqa: E402
    CONFIG_FILE,
    DATA_FILE,
    DATA_OUT_DIR,
    FRAME_DIR,
    IMAGE_DIR,
    REPORT_DIR,
    RESULT_DIR,
    ensure_output_dirs,
    load_parameters,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_latent_infectiousness,
    compare_models,
    run_sensitivity_analysis,
    summarize_epidemic,
)
from models.isolation_seir_model import IsolationSEIRModel, no_isolation_config  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_file  # noqa: E402
from plotting import (  # noqa: E402
    plot_isolation_comparison,
    plot_model_fit,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_frames,
    plot_spatial_timeseries,
)
from reporting import build_report_lines, write_lines  # noqa: E402
from validation import check_result_consistency  # noqa: E402

logger = logging.getLogger("epidemic_program")

SIR_COMPARTMENTS = ("S", "I", "R")
SEIR_COMPARTMENTS = ("S", "E", "I", "R")
ISOLATION_COMPARTMENTS = ("S", "E", "I", "Sq", "Eq", "H", "R")


def setup_logging():
    """Configure console logging for the program."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")


def _safe(step_name, func, *args):
    """Run one program step; log failures and return None so later steps continue."""
    try:
        return func(*args)
    except Exception as exc:  # keep the pipeline going after a failed step
        logger.error("step '%s' failed: %s", step_name, exc)
        logger.debug(traceback.format_exc())
        return None


def _check(name, series, population, compartments):
    """Log any consistency issues found in a simulation output."""
    issues = check_result_consistency(series, population, compartments)
    for issue in issues:
        logger.warning("%s: %s", name, issue)
    return issues


# --------------------------------------------------------------------- classic models
def run_classic_models(params):
    """Run SI, SIR and SEIR models and produce their figures and summary."""
    lines = []

    si_model = SIModel(params["si"])
    si_result = si_model.run_simulation()
    _check("SI", si_result, si_model.N, SIR_COMPARTMENTS[:2])
    plot_si(si_result, os.path.join(IMAGE_DIR, "SI_model_result.png"))
    lines.append(f"SI: final infectious = {si_result['I'][-1]:.2f}, "
                 f"final susceptible = {si_result['S'][-1]:.2f}")

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    _check("SIR", sir_result, sir_model.N, SIR_COMPARTMENTS)
    logger.info("SIR basic reproduction number R0 = beta/gamma = %.3f",
                sir_model.basic_reproduction_number)
    plot_sir(sir_result, os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    lines.append(f"SIR: R0 = {sir_model.basic_reproduction_number:.3f}, "
                 f"peak infectious = {np.max(sir_result['I']):.2f}")

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    _check("SEIR", seir_result, seir_model.N, SEIR_COMPARTMENTS)
    plot_seir(seir_result, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    seir_summary = summarize_epidemic(seir_result)
    lines.append(f"SEIR: R0 = {seir_result['R0_basic']:.3f}, "
                 f"peak infectious = {seir_summary['peak_infectious']:.2f} "
                 f"(day {seir_summary['peak_day']})")

    write_lines(os.path.join(DATA_OUT_DIR, "seir_summary.txt"), [
        "SEIR model summary (PRD parameters)",
        f"N = {seir_model.N}",
        f"beta = {seir_model.beta}, sigma = {seir_model.incubation_to_infection_rate}, "
        f"gamma = {seir_model.gamma}, r = {seir_model.contact_rate}",
        f"R0_basic = {seir_result['R0_basic']:.4f}",
        f"peak infectious = {seir_summary['peak_infectious']:.4f} "
        f"at day {seir_summary['peak_day']}",
        f"final removed = {seir_summary['final_removed']:.4f}",
        f"final susceptible = {seir_summary['final_susceptible']:.4f}",
    ])
    return lines


# ------------------------------------------------------------------------ data pipeline
def run_data_pipeline(params, data_path):
    """Load the Hubei data, compute S/E/I/R and write the processed text files."""
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        logger.error("could not load %s; data-based analyses are skipped", data_path)
        return None
    df = processor.compute_compartments(params["population_hubei"])
    processor.save_processed(DATA_OUT_DIR)
    logger.info("data loaded: %d rows x %d columns", processor.row_count,
                processor.column_count)
    return processor, df


def run_estimation_and_comparison(processor, df, params):
    """Fit SIR and SEIR models, compare their predictions and write the results."""
    population = params["population_hubei"]
    observed = {"I": df["I"].to_numpy(dtype=float), "R": df["R"].to_numpy(dtype=float)}
    estimator = ParameterEstimator(observed, population, dt=params["estimation_dt"])
    sir_fit = estimator.fit_sir()
    seir_fit = estimator.fit_seir()

    info = {
        "source": processor.source_path,
        "rows": processor.row_count,
        "columns": processor.column_count,
        "days": estimator.days + 1,
        "population": population,
    }
    write_estimation_file(os.path.join(RESULT_DIR, "parameter_estimation.txt"),
                          {"SIR": sir_fit, "SEIR": seir_fit}, info)

    predictions = {
        "SIR": estimator.predict("SIR", sir_fit),
        "SEIR": estimator.predict("SEIR", seir_fit),
    }
    comparison = compare_models(observed, predictions,
                                os.path.join(RESULT_DIR, "model_comparison.txt"))
    plot_model_fit(observed, predictions, os.path.join(IMAGE_DIR, "hubei_model_fit.png"))

    lines = []
    for fit in (sir_fit, seir_fit):
        for name, item in fit["parameters"].items():
            lines.append(f"{fit['model']} {name} = {item['value']:.5g} "
                         f"+/- {item['error']:.3g}")
        lines.append(f"{fit['model']} normalized RMSE = {fit['normalized_rmse']:.5f}")
    return {"fits": {"SIR": sir_fit, "SEIR": seir_fit},
            "comparison": comparison, "lines": lines}


# ---------------------------------------------------------------- isolation SEIR
def run_isolation_study(params):
    """Compare the isolation SEIR model with and without isolation measures."""
    iso_config = params["isolation"]
    baseline = IsolationSEIRModel(no_isolation_config(iso_config))
    base_result = baseline.solve_ode()
    isolated = IsolationSEIRModel(iso_config)
    iso_result = isolated.solve_ode()

    _check("Isolation SEIR", iso_result, isolated.N, ISOLATION_COMPARTMENTS)
    plot_isolation_comparison(base_result, iso_result,
                              os.path.join(IMAGE_DIR, "isolation_comparison.png"))

    base_peak = float(np.max(base_result["I"]))
    iso_peak = float(np.max(iso_result["I"]))
    reduction = (base_peak - iso_peak) / base_peak * 100.0 if base_peak > 0 else 0.0
    return [
        f"Peak infectious without isolation: {base_peak:.2f}",
        f"Peak infectious with isolation: {iso_peak:.2f}",
        f"Reduction of peak infectious: {reduction:.2f}%",
        f"Final removed without isolation: {base_result['R'][-1]:.2f}",
        f"Final removed with isolation: {iso_result['R'][-1]:.2f}",
        f"Peak hospitalised: {float(np.max(iso_result['H'])):.2f}",
    ]


# ------------------------------------------------------------------- spatial model
def run_spatial_study(params):
    """Run the spatial Brownian model for each isolation strategy."""
    base = params["spatial"]
    strategies = params["spatial_strategies"]
    series_by_name = {}
    models_by_name = {}
    for strategy in strategies:
        cfg = dict(base)
        cfg.update({"v1": strategy["v1"], "v2": strategy["v2"],
                    "isolation_duration": strategy["isolation_duration"]})
        model = SpatialBrownianModel(cfg)
        series_by_name[strategy["name"]] = model.run_simulation()
        models_by_name[strategy["name"]] = model
        _check(f"spatial[{strategy['name']}]", series_by_name[strategy["name"]],
               model.num_individuals, SIR_COMPARTMENTS[:0] + ("S", "E", "I", "R"))

    if "none" not in series_by_name or "default" not in series_by_name:
        raise ValueError("spatial_strategies must include the 'none' and 'default' cases")

    plot_spatial_timeseries(series_by_name["default"], series_by_name["none"],
                            os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"))
    frames = plot_spatial_frames(models_by_name["default"].snapshots, base["grid_size"],
                                 FRAME_DIR, params["frame_interval"])
    logger.info("saved %d spatial frames", len(frames))

    n = base["num_individuals"]
    none_total = n - series_by_name["none"]["S"][-1]
    lines = []
    for strategy in strategies:
        series = series_by_name[strategy["name"]]
        total = n - series["S"][-1]
        peak_index = int(np.argmax(series["I"]))
        reduction = ((none_total - total) / none_total * 100.0) if none_total > 0 else 0.0
        lines.append(
            f"{strategy['name']}: v1={strategy['v1']:.3f}, v2={strategy['v2']:.3f}, "
            f"duration={strategy['isolation_duration']} days | peak infectious "
            f"{series['I'][peak_index]:.0f} (day {peak_index}) | total infected "
            f"{total:.0f} | reduction vs none {reduction:.2f}%"
        )
    lines.append(f"frames saved: {len(frames)}")
    return lines


# ---------------------------------------------------------------- evaluation studies
def run_sensitivity(params):
    """Sensitivity analysis of the SEIR model."""
    elasticities = run_sensitivity_analysis(
        params["seir"], params["sensitivity_variation"],
        os.path.join(RESULT_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"),
    )
    return [f"{name}: peak elasticity {peak:.4f}, final-size elasticity {final:.4f}"
            for name, (peak, final) in elasticities.items()]


def run_latent(params):
    """Latent-period (incubation infectiousness) comparison."""
    results = compare_latent_infectiousness(
        params["seir"], params["latent_infectiousness"],
        os.path.join(RESULT_DIR, "latent_period_comparison.txt"),
    )
    without = results["without_incubation_infectiousness"]
    with_inc = results["with_incubation_infectiousness"]
    return [
        f"peak infectious without incubation infectiousness: {without['peak_infectious']:.2f}",
        f"peak infectious with incubation infectiousness: {with_inc['peak_infectious']:.2f}",
        f"final removed without: {without['final_removed']:.2f}, "
        f"with: {with_inc['final_removed']:.2f}",
    ]


# --------------------------------------------------------------------- main flow
def write_analysis_report(sections):
    """Write output/reports/analysis_summary.txt from (title, lines) sections."""
    lines = build_report_lines("Analysis summary: infectious disease models", sections)
    return write_lines(os.path.join(REPORT_DIR, "analysis_summary.txt"), lines)


def main(argv=None):
    """Execute the whole program. Returns a process exit code."""
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion "
                                                 "epidemic modelling program.")
    parser.add_argument("--config", default=CONFIG_FILE,
                        help="JSON file with model parameters")
    parser.add_argument("--data", default=DATA_FILE,
                        help="Excel file with Hubei COVID-19 data")
    args = parser.parse_args(argv)

    setup_logging()
    ensure_output_dirs()
    params = load_parameters(args.config)
    sections = []

    logger.info("running classic SI/SIR/SEIR models")
    classic = _safe("classic models", run_classic_models, params)
    sections.append(("1. Classic models", classic or ["not available (see log)"]))

    logger.info("processing Hubei data and estimating parameters")
    data_result = _safe("data pipeline", run_data_pipeline, params, args.data)
    if data_result is None:
        sections.append(("2. Data and parameter estimation",
                         ["data not available; see log for the reason"]))
        sections.append(("3. Model fit and prediction accuracy",
                         ["skipped: no data"]))
    else:
        processor, df = data_result
        sections.append(("2. Data processing", [
            f"source: {processor.source_path}",
            f"rows x columns: {processor.row_count} x {processor.column_count}",
            f"daily series written to {DATA_OUT_DIR} (s.txt, e.txt, i.txt, r.txt)",
        ]))
        estimation = _safe("parameter estimation", run_estimation_and_comparison,
                           processor, df, params)
        if estimation is None:
            sections.append(("3. Parameter estimation", ["estimation failed; see log"]))
            sections.append(("4. Model fit and prediction accuracy", ["not available"]))
        else:
            sections.append(("3. Parameter estimation", estimation["lines"]))
            comparison = estimation["comparison"]
            sections.append(("4. Model fit and prediction accuracy", [
                *[f"{row['model']} {row['variable']}: MSE={row['MSE']:.4f}, "
                  f"MAE={row['MAE']:.4f}" for row in comparison["rows"]],
                f"Conclusion: {comparison['conclusion']}",
            ]))

    logger.info("running isolation SEIR model")
    isolation = _safe("isolation study", run_isolation_study, params)
    sections.append(("5. Isolation SEIR model", isolation or ["not available (see log)"]))

    logger.info("running spatial Brownian model")
    spatial = _safe("spatial study", run_spatial_study, params)
    sections.append(("6. Spatial Brownian model", spatial or ["not available (see log)"]))

    logger.info("running sensitivity analysis")
    sensitivity = _safe("sensitivity analysis", run_sensitivity, params)
    sections.append(("7. Sensitivity analysis", sensitivity or ["not available (see log)"]))

    logger.info("running latent-period comparison")
    latent = _safe("latent-period comparison", run_latent, params)
    sections.append(("8. Infectiousness during incubation",
                     latent or ["not available (see log)"]))

    sections.append(("9. Model comparison conclusions", [
        "Classic models describe the transmission structure; the Hubei fit indicates "
        "which compartment model tracks the observed active and removed counts best.",
        "Isolation reduces the infectious peak; spatial isolation strategies quantify "
        "the inhibition of transmission.",
    ]))

    report_path = _safe("analysis report", write_analysis_report, sections)
    if report_path:
        logger.info("analysis summary written to %s", report_path)
    logger.info("program finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
