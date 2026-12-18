"""Main entry point: runs all models, analyses and writes the output files.

Usage:  python src/main.py
"""

import logging
import sys

import numpy as np

import config as app_config
from data_processing import HUBEI_POPULATION, DataProcessor
from model_evaluation import (
    compare_latent_infectiousness,
    compare_predictions,
    write_latent_period_comparison,
    write_model_comparison,
)
from models.isolation_seir_model import DEFAULT_CONFIG as ISO_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_all, write_parameter_estimation
from report import build_analysis_summary, write_text
from sensitivity import run_sensitivity, write_sensitivity_outputs
from validation import check_mass_conservation
from visualization import (
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frame,
)

logger = logging.getLogger("main")
RANDOM_SEED = 42
FRAME_INTERVAL = 5


def run_classic_models():
    """Run SI, SIR and SEIR models and save their figures and summaries."""
    summary_lines = []

    si = SIModel().run_simulation()
    plot_si_result(si, app_config.IMAGES_DIR / "SI_model_result.png")
    summary_lines.append(f"SI: final infectious count = {si['I'][-1]:.2f} (200 days)")

    sir_model = SIRModel()
    sir = sir_model.run_simulation()
    plot_sir_result(sir, app_config.IMAGES_DIR / "SIR_model_result.png",
                    sir_model.basic_reproduction_number)
    summary_lines.append(
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}, "
        f"peak I = {sir['I'].max():.2f}"
    )

    seir_model = SEIRModel()
    seir = seir_model.run_simulation()
    plot_seir_result(seir, app_config.IMAGES_DIR / "SEIR_model_result.png")
    seir_text = (
        "SEIR model summary\n"
        f"R0_basic = {seir['R0_basic']:.4f}\n"
        f"peak I = {seir['I'].max():.4f} at day {int(np.argmax(seir['I']))}\n"
        f"final R = {seir['R'][-1]:.4f}\n"
    )
    write_text(app_config.PROCESSED_DATA_DIR / "seir_summary.txt", seir_text)
    summary_lines.append(f"SEIR: R0 = {seir['R0_basic']:.3f}, peak I = {seir['I'].max():.2f}")
    return summary_lines


def run_real_data_analysis(notes):
    """Preprocess real data, estimate parameters and compare model predictions."""
    processor = DataProcessor(population=HUBEI_POPULATION)
    if not processor.load_raw_data(str(app_config.RAW_DATA_FILE)):
        notes.append(f"Raw data could not be loaded: {processor.last_error}")
        return None

    daily = processor.compute_daily_series(incubation_days=5)
    processor.write_daily_series(app_config.PROCESSED_DATA_DIR)
    if not check_mass_conservation(
        {k: daily[k] for k in ("S", "E", "I", "R")}, HUBEI_POPULATION, tol=1e-4
    ):
        notes.append("Daily S+E+I+R does not equal the population at every day (clipping applied).")

    fits = estimate_all(daily, HUBEI_POPULATION)
    write_parameter_estimation(fits, app_config.RESULTS_DIR / "parameter_estimation.txt")
    if not fits:
        notes.append("No model could be fitted to the real data.")

    predictions = {name: res["trajectory"]["I"] for name, res in fits.items()}
    rows = compare_predictions(daily["I"], predictions) if predictions else []
    if rows:
        write_model_comparison(rows, app_config.RESULTS_DIR / "model_comparison.txt", "I")
    plot_real_data_fit(daily, fits, app_config.IMAGES_DIR / "real_data_fit.png")
    return {"fits": fits, "rows": rows, "daily": daily}


def build_base_seir_config(real):
    """SEIR configuration using fitted parameters and real initial states when available."""
    if not real or "SEIR" not in real["fits"]:
        return dict(SEIR_DEFAULTS)
    params = real["fits"]["SEIR"]["parameters"]
    daily = real["daily"]
    N = HUBEI_POPULATION
    E0 = max(float(daily["E"][0]), 0.0)
    I0 = max(float(daily["I"][0]), 1.0)
    R0 = max(float(daily["R"][0]), 0.0)
    return {
        "N": N,
        "beta": params["beta"],
        "sigma": params["sigma"],
        "gamma": params["gamma"],
        "S0": N - E0 - I0 - R0,
        "E0": E0,
        "I0": I0,
        "R0": R0,
        "days": SEIR_DEFAULTS["days"],
        "dt": 1.0,
    }


def _isolation_arrays(model):
    """Collect the solved state arrays of an isolation model."""
    return {
        "time": model.time, "S": model.S, "E": model.E, "I": model.I,
        "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
    }


def run_isolation_analysis():
    """Compare the seven-state model with and without isolation measures."""
    after_model = IsolationSEIRModel(dict(ISO_DEFAULTS))
    after_model.solve_ode()
    before_cfg = dict(ISO_DEFAULTS, q=0.0, lambda_val=0.0, alpha=0.0, deltaH=0.0)
    before_model = IsolationSEIRModel(before_cfg)
    before_model.solve_ode()

    before = _isolation_arrays(before_model)
    after = _isolation_arrays(after_model)
    plot_isolation_comparison(before, after, app_config.IMAGES_DIR / "isolation_comparison.png")

    N = after_model.N
    return {
        "peak_I_before": float(before["I"].max()),
        "peak_I_after": float(after["I"].max()),
        "ever_infected_before": float(N - before["S"][-1] - before["Sq"][-1]),
        "ever_infected_after": float(N - after["S"][-1] - after["Sq"][-1]),
    }


def run_spatial_analysis():
    """Run the spatial Brownian model with and without isolation strategies."""
    grid = SPATIAL_DEFAULTS["grid_size"]

    def frame_callback(day, individuals):
        if day % FRAME_INTERVAL == 0:
            save_spatial_frame(
                individuals, grid, day,
                app_config.SPATIAL_FRAMES_DIR / f"frame_{day}.png",
            )

    with_model = SpatialBrownianModel(dict(SPATIAL_DEFAULTS))
    hist_with = with_model.run_simulation(frame_callback=frame_callback)
    plot_spatial_timeseries(hist_with, app_config.IMAGES_DIR / "spatial_brownian_timeseries.png")

    without_model = SpatialBrownianModel(dict(SPATIAL_DEFAULTS, v1=0.0, v2=0.0))
    hist_without = without_model.run_simulation()

    N = float(SPATIAL_DEFAULTS["num_individuals"])
    return {
        "peak_I_with": float(hist_with["I"].max()),
        "peak_I_without": float(hist_without["I"].max()),
        "ever_with": float(N - hist_with["S"][-1]),
        "ever_without": float(N - hist_without["S"][-1]),
    }


def run_all():
    """Execute every module of the program and return the report context."""
    notes = []
    context = {"validation_notes": notes}

    context["classic"] = run_classic_models()

    real = None
    try:
        real = run_real_data_analysis(notes)
    except (ValueError, RuntimeError, OSError) as exc:
        logger.error("Real-data analysis failed: %s", exc)
        notes.append(f"Real-data analysis failed: {exc}")
    if real:
        context["fits"] = real["fits"]
        context["comparison_rows"] = real["rows"]

    base_seir = build_base_seir_config(real)

    try:
        iso = run_isolation_analysis()
        context["isolation"] = iso
    except (ValueError, RuntimeError) as exc:
        logger.error("Isolation analysis failed: %s", exc)
        notes.append(f"Isolation analysis failed: {exc}")

    try:
        context["spatial"] = run_spatial_analysis()
    except (ValueError, RuntimeError, OSError) as exc:
        logger.error("Spatial analysis failed: %s", exc)
        notes.append(f"Spatial analysis failed: {exc}")

    try:
        sens_df = run_sensitivity(base_seir)
        sens_text = write_sensitivity_outputs(
            sens_df,
            app_config.RESULTS_DIR / "sensitivity_analysis.csv",
            app_config.RESULTS_DIR / "sensitivity_analysis_summary.txt",
        )
        context["sensitivity_text"] = sens_text
    except (ValueError, RuntimeError, OSError) as exc:
        logger.error("Sensitivity analysis failed: %s", exc)
        notes.append(f"Sensitivity analysis failed: {exc}")

    try:
        latent = compare_latent_infectiousness(
            {k: base_seir[k] for k in ("beta", "sigma", "gamma")},
            base_seir["N"], base_seir["E0"], base_seir["I0"], base_seir["days"],
        )
        write_latent_period_comparison(
            latent, app_config.RESULTS_DIR / "latent_period_comparison.txt")
        context["latent"] = latent
    except (ValueError, RuntimeError, OSError) as exc:
        logger.error("Latent-period comparison failed: %s", exc)
        notes.append(f"Latent-period comparison failed: {exc}")

    return context


def main(argv=None):
    """Program entry point. Returns 0 on success, 1 on fatal error."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    try:
        app_config.ensure_output_dirs()
        np.random.seed(RANDOM_SEED)
        app_config.save_json(app_config.OUTPUT_DIR / "config.json", {
            "SI": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200},
            "SIR": {"N": 10000, "beta": 0.05, "gamma": 0.1, "days": 100},
            "SEIR": {k: SEIR_DEFAULTS[k] for k in SEIR_DEFAULTS},
            "isolation": ISO_DEFAULTS,
            "spatial": SPATIAL_DEFAULTS,
        })
        context = run_all()
        report = build_analysis_summary(context)
        write_text(app_config.REPORTS_DIR / "analysis_summary.txt", report)
        logger.info("All outputs written to %s", app_config.OUTPUT_DIR)
    except (OSError, ValueError, RuntimeError) as exc:
        logger.error("Fatal error: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
