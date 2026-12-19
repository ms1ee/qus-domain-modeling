"""Main entry point: runs the models, data modelling, analyses and writes outputs.

Usage:
    python src/main.py [--config path/to/config.json]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import (  # noqa: E402
    IMAGE_DIR,
    FRAME_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    RESULT_DIR,
    REPORT_DIR,
    ensure_output_dirs,
    get_model_config,
    load_config,
    save_config,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_models,
    run_latent_period_comparison,
    run_sensitivity_analysis,
    summarize_sensitivity,
    write_latent_period_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    fit_seir,
    fit_si,
    fit_sir,
    write_parameter_report,
)
from report import write_analysis_summary, write_lines  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("epidemic")


def _run_step(label, func, *args, **kwargs):
    """Run one pipeline step; log failures and return None so the run continues."""
    try:
        logger.info("=== %s ===", label)
        return func(*args, **kwargs)
    except Exception:  # one failing module must not stop the whole pipeline
        logger.exception("Step '%s' failed", label)
        return None


def run_si_model(cfg):
    """Simulate the SI model and save SI_model_result.png."""
    model = SIModel(cfg["si"])
    result = model.run_simulation()
    plot_si(result, os.path.join(IMAGE_DIR, "SI_model_result.png"))
    return result


def run_sir_model(cfg):
    """Simulate the SIR model, report R0 and save SIR_model_result.png."""
    model = SIRModel(cfg["sir"])
    result = model.run_simulation()
    logger.info("SIR basic reproduction number R0 = %.4f",
                model.basic_reproduction_number)
    plot_sir(result, os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    return {"result": result, "R0": model.basic_reproduction_number}


def demonstrate_parameter_checks(cfg):
    """Show that unusual SIR parameters are rejected with clear messages."""
    messages = {}
    unusual = {
        "zero recovery rate": {"gamma": 0.0},
        "negative transmission rate": {"beta": -0.05},
    }
    for label, override in unusual.items():
        params = dict(cfg["sir"])
        params.update(override)
        try:
            SIRModel(params).run_simulation()
            messages[label] = "accepted"
        except ValueError as exc:
            messages[label] = f"rejected: {exc}"
            logger.warning("Unusual parameter (%s): %s", label, exc)
    return messages


def run_seir_model(cfg):
    """Simulate the SEIR model, write its summary and save SEIR_model_result.png."""
    model = SEIRModel(cfg["seir"])
    result = model.run_simulation()
    I = result["I"]
    lines = [
        "SEIR model summary",
        f"N = {model.N:.0f}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious count = {I.max():.2f} on day {int(I.argmax())}",
        f"Final recovered count = {result['R'][-1]:.2f}",
        f"Final susceptible count = {result['S'][-1]:.2f}",
    ]
    write_lines(os.path.join(PROCESSED_DATA_DIR, "seir_summary.txt"), lines)
    plot_seir(result, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    return result


def run_isolation_study(cfg):
    """Compare the isolation SEIR model with and without isolation measures."""
    iso_cfg = get_model_config("isolation_seir", cfg.get("isolation_seir"))
    baseline_cfg = dict(iso_cfg)
    baseline_cfg.update({"q": 0.0, "alpha": 0.0, "lambda_val": 0.0})

    baseline = IsolationSEIRModel(baseline_cfg).solve_ode()
    isolated = IsolationSEIRModel(iso_cfg).solve_ode()
    plot_isolation_comparison(baseline, isolated,
                              os.path.join(IMAGE_DIR, "isolation_comparison.png"))
    return {
        "peak_I_baseline": float(baseline["I"].max()),
        "peak_I_isolated": float(isolated["I"].max()),
        "final_R_baseline": float(baseline["R"][-1]),
        "final_R_isolated": float(isolated["R"][-1]),
        "peak_H_isolated": float(isolated["H"].max()),
    }


def run_spatial_study(cfg):
    """Run the spatial Brownian model with and without isolation."""
    spatial_cfg = get_model_config("spatial", cfg.get("spatial"))
    model = SpatialBrownianModel(spatial_cfg)
    iso_result = model.run_simulation()

    no_iso_cfg = dict(spatial_cfg)
    no_iso_cfg.update({"v1": 0.0, "v2": 0.0})
    no_iso_result = SpatialBrownianModel(no_iso_cfg).run_simulation()

    frames = save_spatial_frames(
        model.snapshots, model.grid_size, FRAME_DIR,
        interval=int(spatial_cfg.get("frame_interval", 5)),
    )
    plot_spatial_timeseries(iso_result,
                            os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"),
                            baseline=no_iso_result)
    logger.info("Saved %d spatial frames", len(frames))
    return {
        "peak_I_isolation": float(iso_result["I"].max()),
        "peak_I_no_isolation": float(no_iso_result["I"].max()),
        "total_infected_isolation": float(
            iso_result["E"][-1] + iso_result["I"][-1] + iso_result["R"][-1]),
        "total_infected_no_isolation": float(
            no_iso_result["E"][-1] + no_iso_result["I"][-1] + no_iso_result["R"][-1]),
        "frames": len(frames),
    }


def run_data_pipeline(cfg):
    """Load real data, preprocess, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.error("Real data could not be loaded; skipping data modelling")
        return None
    population = cfg["data"]["population"]
    processed = processor.preprocess(population, cfg["data"]["latent_days"])
    processor.save_processed(PROCESSED_DATA_DIR)

    N = float(population)
    E = processed["E"].to_numpy(dtype=float)
    I = processed["I"].to_numpy(dtype=float)
    R = processed["R"].to_numpy(dtype=float)

    estimates = {
        "SI": _run_step("SI estimation", fit_si, I, N),
        "SIR": _run_step("SIR estimation", fit_sir, I, R, N),
        "SEIR": _run_step("SEIR estimation", fit_seir, E, I, R, N),
    }
    write_parameter_report(os.path.join(RESULT_DIR, "parameter_estimation.txt"), estimates)

    predictions = {name: est["predicted_I"] for name, est in estimates.items() if est}
    comparison = compare_models(I, predictions)
    write_model_comparison(os.path.join(RESULT_DIR, "model_comparison.txt"), comparison)
    return {
        "match_log": processor.match_log,
        "I": I,
        "estimates": estimates,
        "comparison": comparison,
    }


def run_sensitivity(cfg):
    """Run the SEIR sensitivity analysis and write CSV and summary files."""
    df = run_sensitivity_analysis(cfg["seir"])
    write_sensitivity_outputs(
        df,
        os.path.join(RESULT_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"),
    )
    return df


def run_latent_study(cfg):
    """Compare SEIR outcomes with and without infectiousness during incubation."""
    df = run_latent_period_comparison(cfg["seir"])
    write_latent_period_comparison(os.path.join(RESULT_DIR, "latent_period_comparison.txt"), df)
    return df


def build_report(results):
    """Assemble the analysis summary sections from the pipeline results."""
    sections = []

    data_res = results.get("data")
    if data_res:
        sections.append(("Data matching log", data_res["match_log"]))
        fit_lines = []
        for name, est in data_res["estimates"].items():
            if est:
                fit_lines.append(
                    f"{name}: RMSE(I) = {est['rmse_I']:.4g}, MAE(I) = {est['mae_I']:.4g}")
            else:
                fit_lines.append(f"{name}: estimation failed")
        sections.append(("Model fit assessment", fit_lines))

        param_lines = []
        for name in ("SIR", "SEIR"):
            est = data_res["estimates"].get(name)
            if est:
                param_lines.append(
                    f"{name}: beta = {est['beta']:.4g}, gamma = {est['gamma']:.4g}, "
                    f"R0 = {est['R0_basic']:.4g}")
        if data_res["estimates"].get("SI"):
            param_lines.append(
                f"SI: beta*r = {data_res['estimates']['SI']['beta_times_r']:.4g}")
        sections.append(("Parameter estimation results", param_lines))

        comparison = data_res["comparison"]
        acc_lines = [] if comparison.empty else comparison.to_string(
            index=False, float_format=lambda v: f"{v:.4g}").splitlines()
        sections.append(("Prediction accuracy analysis", acc_lines))
        if not comparison.empty:
            best = comparison.iloc[0]
            sections.append(("Model comparison conclusion", [
                f"Best fitting model on the Hubei data: {best['model']} "
                f"(MSE = {best['MSE']:.4g}, MAE = {best['MAE']:.4g})."
            ]))

    sens_df = results.get("sensitivity")
    if sens_df is not None:
        sections.append(("Sensitivity analysis results", summarize_sensitivity(sens_df)))

    iso = results.get("isolation")
    if iso:
        sections.append(("Isolation measures", [
            f"Peak infectious without isolation: {iso['peak_I_baseline']:.2f}",
            f"Peak infectious with isolation: {iso['peak_I_isolated']:.2f}",
            f"Final recovered without isolation: {iso['final_R_baseline']:.2f}",
            f"Final recovered with isolation: {iso['final_R_isolated']:.2f}",
        ]))

    spatial = results.get("spatial")
    if spatial:
        sections.append(("Spatial Brownian transmission", [
            f"Peak infectious with isolation: {spatial['peak_I_isolation']:.1f}",
            f"Peak infectious without isolation: {spatial['peak_I_no_isolation']:.1f}",
            f"Total infected with isolation: {spatial['total_infected_isolation']:.1f}",
            f"Total infected without isolation: {spatial['total_infected_no_isolation']:.1f}",
        ]))

    latent = results.get("latent")
    if latent is not None:
        sections.append(("Latent-period infectiousness", latent.to_string(
            index=False, float_format=lambda v: f"{v:.4g}").splitlines()))

    checks = results.get("parameter_checks")
    if checks:
        sections.append(("Unusual parameter handling",
                         [f"{k}: {v}" for k, v in checks.items()]))
    return sections


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Epidemic model pipeline")
    parser.add_argument("--config", default=None,
                        help="optional JSON configuration file overriding PRD defaults")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the full pipeline. Returns a process exit code."""
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_dirs()
    cfg = load_config(args.config)
    save_config(cfg, os.path.join(PROCESSED_DATA_DIR, "model_config.json"))

    results = {}
    results["si"] = _run_step("SI model", run_si_model, cfg)
    results["sir"] = _run_step("SIR model", run_sir_model, cfg)
    results["parameter_checks"] = _run_step("Parameter checks",
                                            demonstrate_parameter_checks, cfg)
    results["seir"] = _run_step("SEIR model", run_seir_model, cfg)
    results["data"] = _run_step("Real data modelling", run_data_pipeline, cfg)
    results["isolation"] = _run_step("Isolation SEIR", run_isolation_study, cfg)
    results["spatial"] = _run_step("Spatial Brownian model", run_spatial_study, cfg)
    results["sensitivity"] = _run_step("Sensitivity analysis", run_sensitivity, cfg)
    results["latent"] = _run_step("Latent-period comparison", run_latent_study, cfg)

    _run_step("Analysis summary", write_analysis_summary,
              os.path.join(REPORT_DIR, "analysis_summary.txt"), build_report(results))
    logger.info("Pipeline finished. Outputs are in the output/ directory.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
