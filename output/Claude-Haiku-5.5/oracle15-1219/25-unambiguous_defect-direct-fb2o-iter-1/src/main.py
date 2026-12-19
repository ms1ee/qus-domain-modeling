"""Main entry point: runs all models, data analysis, evaluation and reporting.

Usage (from the project root):
    python src/main.py [--config config/model_parameters.json]
                       [--data-path data/epidemic_data.xlsx]
                       [--skip-data] [--skip-spatial]
"""

import argparse
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config as project_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    run_latent_period_comparison,
    run_sensitivity_analysis,
    run_spatial_isolation_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    estimate_parameters,
    write_estimation_report,
)
from report import write_analysis_summary  # noqa: E402
from validation import find_result_issues  # noqa: E402
from visualization import (  # noqa: E402
    make_frame_callback,
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Markov chain / Brownian motion infectious disease modelling"
    )
    parser.add_argument("--config", default=None,
                        help="JSON parameter file (defaults to config/model_parameters.json)")
    parser.add_argument("--data-path", default=str(project_config.RAW_DATA_PATH),
                        help="Excel file with Hubei COVID-19 data")
    parser.add_argument("--skip-data", action="store_true",
                        help="skip the real-data pipeline")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulations")
    parser.add_argument("--log-level", default="INFO",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    return parser.parse_args(argv)


def _safe(label, func, *args, **kwargs):
    """Run one pipeline stage; log failures and return None instead of crashing."""
    try:
        return func(*args, **kwargs)
    except Exception:  # noqa: BLE001 - keep the remaining stages running
        logger.exception("stage '%s' failed", label)
        return None


def _validation_lines(name, result, population):
    """Summarise consistency checks for one result."""
    issues = find_result_issues(result, population)
    if not issues:
        return [f"{name}: consistency checks passed"]
    return [f"{name}: {issue}" for issue in issues]


def demonstrate_parameter_checks(params):
    """Show that invalid SIR parameters are rejected with ValueError."""
    cases = {
        "zero recovery rate (gamma=0)": {"gamma": 0},
        "negative transmission rate (beta=-0.05)": {"beta": -0.05},
    }
    lines = []
    for label, override in cases.items():
        cfg = dict(params["SIR"])
        cfg.update(override)
        try:
            SIRModel(cfg)
            message = "accepted (unexpected)"
        except ValueError as exc:
            message = f"rejected: {exc}"
        logger.info("parameter check %s -> %s", label, message)
        lines.append(f"{label}: {message}")
    return lines


def run_classic_models(params):
    """Run the SI, SIR and SEIR models and save their figures."""
    results = {}
    population = params["SI"]["N"]
    si_result = _safe("SI model", lambda: SIModel(params["SI"]).run_simulation())
    if si_result is not None:
        results["SI"] = si_result
        _safe("SI plot", plot_si, si_result, project_config.IMAGES_DIR / "SI_model_result.png")

    sir_result = _safe("SIR model", lambda: SIRModel(params["SIR"]).run_simulation())
    if sir_result is not None:
        results["SIR"] = sir_result
        _safe("SIR plot", plot_sir, sir_result, project_config.IMAGES_DIR / "SIR_model_result.png")
        logger.info("SIR basic reproduction number R0 = %.3f",
                    params["SIR"]["beta"] / params["SIR"]["gamma"])

    seir_model = _safe("SEIR model", SEIRModel, params["SEIR"])
    if seir_model is not None:
        seir_result = _safe("SEIR run", seir_model.run_simulation)
        if seir_result is not None:
            results["SEIR"] = seir_result
            _safe("SEIR plot", plot_seir, seir_result,
                  project_config.IMAGES_DIR / "SEIR_model_result.png")
            logger.info("SEIR basic reproduction number R0 = %.3f",
                        seir_result["R0_basic"])

    results["checks"] = demonstrate_parameter_checks(params)
    results["population"] = population
    return results


def run_isolation_model(params):
    """Run the seven-state isolation model with and without isolation."""
    iso_cfg = dict(params["ISOLATION"])
    baseline_cfg = dict(iso_cfg)
    baseline_cfg["q"] = 0.0

    def simulate(cfg):
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        return model.as_dict()

    isolated = _safe("isolation model", simulate, iso_cfg)
    baseline = _safe("isolation baseline", simulate, baseline_cfg)
    if isolated is None or baseline is None:
        return None
    _safe("isolation plot", plot_isolation_comparison, baseline, isolated,
          project_config.IMAGES_DIR / "isolation_comparison.png")
    peak_with = float(isolated["I"].max())
    peak_without = float(baseline["I"].max())
    logger.info("isolation: peak I %.1f (without) vs %.1f (with isolation)",
                peak_without, peak_with)
    return {"baseline": baseline, "isolated": isolated,
            "population": iso_cfg["N"]}


def run_spatial(params):
    """Run the spatial Brownian model, save frames and the time series."""
    spatial_cfg = dict(params["SPATIAL"])
    frame_interval = int(spatial_cfg.pop("frame_interval", 5))
    strategies = spatial_cfg.pop("isolation_strategies", [])

    def simulate():
        model = SpatialBrownianModel(spatial_cfg)
        callback = make_frame_callback(project_config.SPATIAL_FRAMES_DIR, frame_interval)
        return model.run_simulation(frame_callback=callback)

    result = _safe("spatial simulation", simulate)
    if result is None:
        return None
    _safe("spatial time series", plot_spatial_timeseries, result,
          project_config.IMAGES_DIR / "spatial_brownian_timeseries.png")
    analysis = _safe(
        "spatial isolation analysis", run_spatial_isolation_analysis,
        spatial_cfg, strategies, (42, 43, 44),
        project_config.RESULTS_DIR / "spatial_isolation_comparison.txt",
    )
    return {"result": result, "analysis": analysis,
            "population": spatial_cfg["num_individuals"]}


def run_data_pipeline(params, data_path):
    """Load real data, compute compartments, fit parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        logger.error("real-data pipeline skipped: could not load %s", data_path)
        return None
    population = params["DATA"]["population"]
    compartments = processor.compute_compartments(
        population, params["DATA"]["incubation_days"]
    )
    if compartments is None:
        return None
    _safe("save processed data", processor.save_processed_data,
          project_config.PROCESSED_DATA_DIR)
    estimates = _safe("parameter estimation", estimate_parameters,
                      compartments, population)
    if estimates is not None:
        _safe("write estimation report", write_estimation_report, estimates,
              project_config.RESULTS_DIR / "parameter_estimation.txt")
    comparison = None
    if estimates is not None:
        comparison = _safe(
            "model comparison", compare_models, compartments, population,
            estimates, project_config.RESULTS_DIR / "model_comparison.txt",
        )
    return {"compartments": compartments, "estimates": estimates,
            "comparison": comparison, "population": population}


def run_evaluation(params):
    """Run sensitivity analysis and the latent-period comparison."""
    evaluation = params.get("EVALUATION", {})
    factors = tuple(evaluation.get("sensitivity_factors", [0.8, 1.0, 1.2]))
    epsilons = tuple(evaluation.get("latent_epsilons", [0.0, 0.5, 1.0]))
    sensitivity = _safe(
        "sensitivity analysis", run_sensitivity_analysis,
        {"SIR": params["SIR"], "SEIR": params["SEIR"]}, factors,
        project_config.RESULTS_DIR / "sensitivity_analysis.csv",
        project_config.RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    latent = _safe(
        "latent period comparison", run_latent_period_comparison,
        params["SEIR"], epsilons,
        project_config.RESULTS_DIR / "latent_period_comparison.txt",
    )
    return {"sensitivity": sensitivity, "latent": latent}


def build_report(classic, estimation, isolation, spatial, evaluation):
    """Assemble the analysis summary sections."""
    sections = []

    fit_lines = []
    for name in ("SI", "SIR", "SEIR"):
        if name in classic and classic[name] is not None:
            population = classic.get("population", 10000)
            fit_lines.extend(_validation_lines(name, classic[name], population))
    fit_lines.extend(classic.get("checks", []))
    if isolation is not None:
        fit_lines.append(
            f"isolation model peak I: without {float(isolation['baseline']['I'].max()):.1f}, "
            f"with {float(isolation['isolated']['I'].max()):.1f}"
        )
    sections.append(("Model fit assessment", fit_lines or ["no model results"]))

    est_lines = []
    if estimation and estimation.get("estimates"):
        for name, est in estimation["estimates"].items():
            values = ", ".join(
                f"{p}={v:.5f}" for p, v in zip(est["names"], est["values"])
            )
            est_lines.append(f"{name}: {values}; R0={est['R0']:.3f}; RMSE={est['rmse']:.1f}")
    else:
        est_lines.append("parameter estimation not available (data missing or failed)")
    sections.append(("Parameter estimation results", est_lines))

    pred_lines = []
    if estimation and estimation.get("comparison"):
        comp = estimation["comparison"]
        pred_lines.append(comp["table"].to_string(index=False, float_format=lambda v: f"{v:.4g}"))
        pred_lines.append(f"best model for I (MSE): {comp['best_model_I']}")
    else:
        pred_lines.append("prediction accuracy not available")
    sections.append(("Prediction accuracy analysis", pred_lines))

    sens_lines = []
    if evaluation and evaluation.get("sensitivity") is not None:
        _, indices = evaluation["sensitivity"]
        for row in indices.itertuples(index=False):
            sens_lines.append(
                f"{row.model} {row.parameter}: index={row.sensitivity_index:.4f}"
            )
    else:
        sens_lines.append("sensitivity analysis not available")
    sections.append(("Sensitivity analysis results", sens_lines))

    comparison_lines = []
    if spatial and spatial.get("analysis") is not None:
        comparison_lines.append("Spatial isolation strategies:")
        comparison_lines.append(
            spatial["analysis"].to_string(index=False, float_format=lambda v: f"{v:.4g}")
        )
    if evaluation and evaluation.get("latent") is not None:
        comparison_lines.append("Latent-period infectiousness:")
        comparison_lines.append(
            evaluation["latent"].to_string(index=False, float_format=lambda v: f"{v:.4g}")
        )
    if not comparison_lines:
        comparison_lines.append("no comparison results")
    sections.append(("Model comparison conclusions", comparison_lines))
    return sections


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, str(args.log_level).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    project_config.ensure_output_dirs()
    params = project_config.load_config(args.config)
    if not project_config.CONFIG_PATH.exists() and args.config is None:
        project_config.save_config(params)

    classic = run_classic_models(params)
    estimation = None
    if not args.skip_data:
        estimation = run_data_pipeline(params, args.data_path)
    isolation = run_isolation_model(params)
    spatial = None if args.skip_spatial else run_spatial(params)
    evaluation = run_evaluation(params)

    sections = build_report(classic, estimation, isolation, spatial, evaluation)
    _safe(
        "analysis summary", write_analysis_summary,
        project_config.REPORTS_DIR / "analysis_summary.txt", sections,
    )
    logger.info("pipeline finished; outputs are in %s", project_config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
