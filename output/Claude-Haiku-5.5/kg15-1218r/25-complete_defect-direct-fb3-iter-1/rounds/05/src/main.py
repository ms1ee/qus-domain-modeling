"""Main entry point: runs all models, the real-data analysis and the evaluations.

Usage (from the project root):  python src/main.py
Each stage is run independently; a failing stage is reported and skipped.
"""

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import model_evaluation as evaluation  # noqa: E402
import parameter_estimation as estimation  # noqa: E402
import visualization as viz  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from validation import check_result_consistency  # noqa: E402


def log(message):
    """Print an information message."""
    print(f"[INFO] {message}")


def warn(message):
    """Print a warning message to stderr."""
    print(f"[WARN] {message}", file=sys.stderr)


def run_step(name, func, *args, **kwargs):
    """Run one pipeline stage; on error log it and return None so other stages continue."""
    try:
        result = func(*args, **kwargs)
    except Exception as exc:  # broad by design: keep the remaining stages running
        warn(f"{name} failed: {exc}")
        return None
    log(f"{name}: done")
    return result


def write_seir_summary(result, population, path):
    """Write a short text summary of the SEIR simulation."""
    metrics = evaluation.epidemic_metrics(result, population)
    lines = [
        "SEIR model summary (standard, non-infectious incubation)",
        f"Basic reproduction number beta/gamma = {result['R0_basic']:.4f}",
        f"Peak infectious count = {metrics['peak_I']:.2f} on day {metrics['peak_day']:.0f}",
        f"Final removed count = {metrics['final_R']:.2f}",
        f"Total infected = {metrics['total_infected']:.2f}",
    ]
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def stage_classic_models(summary):
    """SI, SIR and SEIR simulations with their figures."""
    si_model = SIModel()
    si_result = si_model.run_simulation()
    viz.plot_si(si_result, config.IMAGE_DIR / "SI_model_result.png")
    summary["si_issues"] = check_result_consistency(si_result, si_model.N)

    sir_model = SIRModel()
    sir_result = sir_model.run_simulation()
    viz.plot_sir(sir_result, config.IMAGE_DIR / "SIR_model_result.png")
    summary["sir_R0"] = sir_model.basic_reproduction_number()
    summary["sir_issues"] = check_result_consistency(sir_result, sir_model.N)

    seir_model = SEIRModel()
    seir_result = seir_model.run_simulation()
    viz.plot_seir(seir_result, config.IMAGE_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_result, seir_model.N,
                       config.PROCESSED_DATA_DIR / "seir_summary.txt")
    summary["seir_R0"] = seir_result["R0_basic"]
    summary["seir_issues"] = check_result_consistency(seir_result, seir_model.N)
    return True


def stage_data(summary):
    """Load the Hubei data, validate it and write the processed S, E, I, R files."""
    processor = DataProcessor()
    if not processor.load_raw_data(config.RAW_DATA_FILE):
        raise RuntimeError(f"cannot load {config.RAW_DATA_FILE}: "
                           f"{'; '.join(processor.issues)}")
    summary["data_issues"] = processor.validate_raw_data()
    compartments = processor.compute_compartments(config.HUBEI_POPULATION,
                                                  config.LATENT_DAYS)
    processor.save_processed_data(compartments, config.PROCESSED_DATA_DIR)
    summary["data_rows"] = len(compartments["I"])
    return compartments


def stage_estimation(compartments, summary):
    """Fit SIR and SEIR parameters to the real data and write the estimation file."""
    population = config.HUBEI_POPULATION
    sir_est = estimation.estimate_sir(compartments, population)
    seir_est = estimation.estimate_seir(compartments, population)
    estimation.write_parameter_estimation([sir_est, seir_est],
                                          config.RESULT_DIR / "parameter_estimation.txt")
    summary["estimates"] = [sir_est, seir_est]
    return sir_est, seir_est


def stage_comparison(compartments, estimates, summary):
    """Compare prediction errors of the fitted models against the observed data."""
    sir_est, seir_est = estimates
    observed_i = compartments["I"]
    persistence_i = np.concatenate(([observed_i[0]], observed_i[:-1]))
    persistence_r = np.concatenate(([compartments["R"][0]], compartments["R"][:-1]))
    predictions = {
        "SIR (fitted)": {"I": sir_est["fitted"]["I"], "R": sir_est["fitted"]["R"]},
        "SEIR (fitted)": {"I": seir_est["fitted"]["I"], "R": seir_est["fitted"]["R"]},
        "Persistence baseline": {"I": persistence_i, "R": persistence_r},
    }
    rows = evaluation.compare_models(observed_i, compartments["R"], predictions)
    evaluation.write_model_comparison(rows, config.RESULT_DIR / "model_comparison.txt")
    summary["comparison_rows"] = rows
    return rows


def stage_isolation(summary):
    """Isolation SEIR model: compare with and without isolation measures."""
    isolated_cfg = dict(config.DEFAULT_ISOLATION_CONFIG)
    baseline_cfg = dict(isolated_cfg, q=0.0, alpha=0.0, deltaI=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(isolated_cfg)
    isolated.solve_ode()
    base_res, iso_res = baseline.results(), isolated.results()
    viz.plot_isolation_comparison(base_res, iso_res,
                                  config.IMAGE_DIR / "isolation_comparison.png")
    summary["isolation"] = {
        "peak_I_baseline": float(np.max(base_res["I"])),
        "peak_I_isolation": float(np.max(iso_res["I"])),
        "final_R_baseline": float(base_res["R"][-1]),
        "final_R_isolation": float(iso_res["R"][-1]),
    }
    return summary["isolation"]


def stage_spatial(summary):
    """Spatial Brownian model with and without isolation, plus animation frames."""
    base = dict(config.DEFAULT_SPATIAL_CONFIG)
    with_isolation = SpatialBrownianModel(base)
    history_with = with_isolation.run_simulation()
    without_isolation = SpatialBrownianModel(dict(base, v1=0.0, v2=0.0))
    history_without = without_isolation.run_simulation()
    viz.plot_spatial_timeseries(
        {"with isolation": history_with, "without isolation": history_without},
        config.IMAGE_DIR / "spatial_brownian_timeseries.png",
    )
    viz.save_spatial_frames(with_isolation.snapshots, with_isolation.grid_size,
                            config.SPATIAL_FRAME_DIR)
    summary["spatial"] = {
        "peak_I_with": float(np.max(history_with["I"])),
        "peak_I_without": float(np.max(history_without["I"])),
        "final_R_with": float(history_with["R"][-1]),
        "final_R_without": float(history_without["R"][-1]),
    }
    return summary["spatial"]


def stage_evaluation(summary):
    """Sensitivity analysis and the latent-period (incubation infectiousness) study."""
    df = evaluation.run_sensitivity_analysis()
    evaluation.write_sensitivity_outputs(
        df,
        config.RESULT_DIR / "sensitivity_analysis.csv",
        config.RESULT_DIR / "sensitivity_analysis_summary.txt",
    )
    summary["sensitivity"] = df
    rows = evaluation.run_latent_period_comparison()
    evaluation.write_latent_period_comparison(rows,
                                              config.RESULT_DIR / "latent_period_comparison.txt")
    summary["latent_rows"] = rows
    return True


def main():
    """Run every stage in order and write the analysis report."""
    config.ensure_output_dirs()
    summary = {}
    run_step("configuration export", config.save_json,
             config.ALL_DEFAULT_CONFIGS, config.MODEL_CONFIG_FILE)
    run_step("classic models (SI, SIR, SEIR)", stage_classic_models, summary)

    compartments = run_step("data processing", stage_data, summary)
    if compartments is not None:
        estimates = run_step("parameter estimation", stage_estimation,
                             compartments, summary)
        if estimates is not None:
            run_step("model comparison", stage_comparison, compartments, estimates, summary)
    else:
        warn("skipping parameter estimation and model comparison (no data)")

    run_step("isolation SEIR model", stage_isolation, summary)
    run_step("spatial Brownian model", stage_spatial, summary)
    run_step("sensitivity and latent-period analysis", stage_evaluation, summary)
    run_step("analysis report", evaluation.write_analysis_summary, summary,
             config.REPORT_DIR / "analysis_summary.txt")
    log(f"Outputs written under {config.OUTPUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
