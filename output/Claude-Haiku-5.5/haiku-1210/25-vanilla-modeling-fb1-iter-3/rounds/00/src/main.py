"""Main entry point: runs every model, the data pipeline and the analysis modules.

Usage (from the project root):
    python src/main.py
"""

import logging
import sys

import settings
from data_processing import HUBEI_POPULATION, DataProcessor
from model_evaluation import compare_models, latent_period_comparison, run_sensitivity
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_all, write_parameter_estimation
from plotting import (
    plot_fit_comparison,
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)
from report import write_analysis_summary

LOGGER = logging.getLogger("epidemic")


def setup_logging():
    """Configure console logging for the whole program."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def run_guarded(label, func, *args, **kwargs):
    """Run one pipeline stage; log and swallow errors so later stages still run."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # a failed stage must not stop the whole program
        LOGGER.error("%s failed: %s", label, exc)
        return None


def run_si(cfg):
    """Simulate the SI model and plot SI_model_result.png."""
    result = SIModel(cfg).run_simulation()
    plot_si_result(result, settings.IMAGES_DIR / "SI_model_result.png")
    LOGGER.info("SI model: final infected = %.1f", result["I"][-1])
    return result


def run_sir(cfg):
    """Simulate the SIR model, report R0 and plot SIR_model_result.png."""
    model = SIRModel(cfg)
    result = model.run_simulation()
    r0 = model.basic_reproduction_number()
    plot_sir_result(result, settings.IMAGES_DIR / "SIR_model_result.png")
    LOGGER.info("SIR model: R0 = %.3f, peak infected = %.1f", r0, max(result["I"]))
    return result


def run_seir(cfg):
    """Simulate the SEIR model, plot it and write data/seir_summary.txt."""
    result = SEIRModel(cfg).run_simulation()
    plot_seir_result(result, settings.IMAGES_DIR / "SEIR_model_result.png")
    peak_index = int(result["I"].argmax())
    lines = [
        "SEIR model summary",
        f"N = {cfg['N']}, beta = {cfg['beta']}, sigma = {cfg['sigma']}, "
        f"gamma = {cfg['gamma']}, r = {cfg['r']}, days = {cfg['days']}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infected = {result['I'][peak_index]:.2f} at day {result['time'][peak_index]:.0f}",
        f"Final recovered = {result['R'][-1]:.2f}",
    ]
    settings.write_lines(settings.PROCESSED_DIR / "seir_summary.txt", lines)
    return result


def run_data_pipeline(configs, sections):
    """Load the Hubei data, export standard files, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(settings.RAW_DATA_PATH):
        sections["data"].append(f"raw data could not be loaded from {settings.RAW_DATA_PATH}; "
                                "data-driven analysis skipped")
        return None
    sections["data"].append(f"column mapping accuracy: {processor.mapping_accuracy:.0%}")
    sections["data"] += [f"matched {field} <- '{col}'"
                         for field, col in processor.column_mapping.items()]
    sections["data"] += [f"integrity issue: {issue}" for issue in processor.integrity_issues]

    comp = processor.compute_compartments(HUBEI_POPULATION)
    processor.export_standard_files(settings.PROCESSED_DIR)
    settings.write_lines(
        settings.RESULTS_DIR / "column_matching_log.txt",
        [f"{entry['timestamp']:%Y-%m-%d %H:%M:%S} {entry['message']}"
         for entry in processor.match_log])

    i_obs = comp["I"].to_numpy(dtype=float)
    r_obs = comp["R"].to_numpy(dtype=float)
    e_obs = comp["E"].to_numpy(dtype=float)
    fits = fit_all(i_obs, r_obs, e_obs, HUBEI_POPULATION)
    write_parameter_estimation(fits, settings.RESULTS_DIR / "parameter_estimation.txt",
                               HUBEI_POPULATION, len(i_obs))
    for name, fit in fits.items():
        sections["model_fit"].append(f"{name}: RMSE(I) = {fit.rmse:.4g}, converged = {fit.success}")
        sections["parameter_estimation"].append(
            f"{name}: " + ", ".join(f"{k}={v:.5g}" for k, v in fit.parameters.items()))

    predictions = {name: fit.predictions["I"] for name, fit in fits.items()
                   if "I" in fit.predictions}
    rows = compare_models(i_obs, predictions, settings.RESULTS_DIR / "model_comparison.txt")
    for row in rows:
        sections["prediction_accuracy"].append(
            f"{row['model']}: MSE = {row['mse']:.6g}, MAE = {row['mae']:.6g}")
    if rows:
        best = min(rows, key=lambda row: row["mse"])
        sections["model_comparison"].append(
            f"best predictive model on this data: {best['model']} (lowest MSE)")
    plot_fit_comparison(i_obs, predictions, settings.IMAGES_DIR / "model_fit_comparison.png")
    return processor


def run_isolation(cfg, sections):
    """Compare the seven-state isolation model with and without isolation."""
    baseline_cfg = dict(cfg, q=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(cfg)
    isolated.solve_ode()

    def as_dict(model):
        return {"S": model.S, "E": model.E, "I": model.I, "R": model.R,
                "Sq": model.Sq, "Eq": model.Eq, "H": model.H}

    plot_isolation_comparison(as_dict(baseline), as_dict(isolated),
                              settings.IMAGES_DIR / "isolation_comparison.png")
    peak_base = float(baseline.I.max())
    peak_iso = float(isolated.I.max())
    reduction = 1.0 - peak_iso / peak_base if peak_base > 0 else 0.0
    total_base = float(cfg["N"] - baseline.S[-1])
    total_iso = float(cfg["N"] - isolated.S[-1] - isolated.Sq[-1])
    sections["isolation"] += [
        f"peak infectious without isolation = {peak_base:.2f}",
        f"peak infectious with isolation = {peak_iso:.2f}",
        f"peak reduction due to isolation = {reduction:.1%}",
        f"total susceptibles ever infected: without = {total_base:.2f}, with = {total_iso:.2f}",
    ]
    return isolated


def run_spatial(cfg, sections):
    """Run the spatial Brownian model under four isolation strategies."""
    strategies = {
        "no isolation": (0.0, 0.0),
        "exposed isolation": (float(cfg["v1"]), 0.0),
        "infectious isolation": (0.0, float(cfg["v2"])),
        "combined isolation": (float(cfg["v1"]), float(cfg["v2"])),
    }
    histories = {}
    for label, (v1, v2) in strategies.items():
        model = SpatialBrownianModel(dict(cfg, v1=v1, v2=v2))
        hist = model.run_simulation()
        histories[label] = hist
        peak_day = hist["time"][int(hist["I"].argmax())]
        sections["spatial"].append(
            f"{label}: peak infectious = {hist['I'].max():.0f} (day {peak_day:.0f}), "
            f"final cumulative infected = {hist['final_size']:.0f}")
    base_final = histories["no isolation"]["final_size"]
    combined_final = histories["combined isolation"]["final_size"]
    if base_final > 0:
        sections["spatial"].append(
            f"inhibition of final size by combined isolation: "
            f"{1.0 - combined_final / base_final:.1%}")
    plot_spatial_timeseries(histories, settings.IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(histories["combined isolation"]["snapshots"],
                                 settings.FRAMES_DIR, float(cfg["grid_size"]))
    sections["spatial"].append(f"saved {len(frames)} animation frames to {settings.FRAMES_DIR}")
    return histories


def run_studies(configs, sections):
    """Sensitivity analysis and latent-period comparison on the SEIR model."""
    factors = configs["SENSITIVITY"]["factors"]
    summary = run_sensitivity(configs["SEIR"], factors,
                              settings.RESULTS_DIR / "sensitivity_analysis.csv",
                              settings.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    sections["sensitivity"] += summary
    latent = latent_period_comparison(configs["SEIR"],
                                      settings.RESULTS_DIR / "latent_period_comparison.txt")
    sections["latent_period"] += [
        f"peak infected without latent infectiousness = {latent['peak_without_latent']:.2f}",
        f"peak infected with latent infectiousness = {latent['peak_with_latent']:.2f}",
        f"peak infected difference = {latent['peak_infected_difference']:.2f}",
    ]


def main(argv=None):
    """Run the complete pipeline; returns a process exit code."""
    setup_logging()
    settings.ensure_directories()
    configs = settings.load_or_create_configs()
    sections = {key: [] for _, key in write_analysis_summary.__globals__["SECTIONS"]}

    run_guarded("SI model", run_si, configs["SI"])
    run_guarded("SIR model", run_sir, configs["SIR"])
    run_guarded("SEIR model", run_seir, configs["SEIR"])
    run_guarded("data pipeline", run_data_pipeline, configs, sections)
    run_guarded("isolation model", run_isolation, configs["ISOLATION_SEIR"], sections)
    run_guarded("spatial model", run_spatial, configs["SPATIAL"], sections)
    run_guarded("model studies", run_studies, configs, sections)
    run_guarded("analysis report", write_analysis_summary,
                settings.REPORTS_DIR / "analysis_summary.txt", sections)
    LOGGER.info("pipeline finished; outputs are in %s", settings.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
