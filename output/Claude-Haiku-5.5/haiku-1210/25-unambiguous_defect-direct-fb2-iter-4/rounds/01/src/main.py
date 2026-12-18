"""Main entry point: runs all models, the real-data analysis and writes all outputs.

Usage (from the project root):
    python src/main.py [--config config/default_config.json] [--skip-spatial]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

import config as app_config  # noqa: E402
import model_evaluation as me  # noqa: E402
import parameter_estimation as pe  # noqa: E402
import report  # noqa: E402
import validation as val  # noqa: E402
import visualization as viz  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402

logger = logging.getLogger("main")

SECTION_NAMES = (
    "Model fit assessment",
    "Parameter estimation",
    "Prediction accuracy",
    "Sensitivity analysis",
    "Model comparison conclusions",
    "Isolation and spatial results",
)


def _peak(series):
    arr = np.asarray(series, dtype=float)
    idx = int(np.argmax(arr))
    return float(arr[idx]), idx


def _guarded(name, func, *args):
    """Run one pipeline stage; log and continue on any failure."""
    try:
        return func(*args)
    except Exception:  # keep the remaining stages running
        logger.exception("Stage '%s' failed", name)
        return None


def run_classic_models(cfg, images_dir, sections):
    """SI, SIR and SEIR simulations with plots."""
    si_result = SIModel(cfg["si"]).run_simulation()
    viz.plot_si_result(si_result, os.path.join(images_dir, "SI_model_result.png"))
    peak, day = _peak(si_result["I"])
    sections["Model fit assessment"].append(
        f"SI: peak infected {peak:.1f} on day {day}; final infected {si_result['I'][-1]:.1f}."
    )

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    viz.plot_sir_result(sir_result, os.path.join(images_dir, "SIR_model_result.png"))
    peak, day = _peak(sir_result["I"])
    sections["Model fit assessment"].append(
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number():.3f}; "
        f"peak infected {peak:.1f} on day {day}."
    )
    # Demonstrate handling of unusual parameters without crashing.
    try:
        zero_gamma = SIRModel({**cfg["sir"], "gamma": 0.0})
        zero_gamma.run_simulation()
        logger.info("SIR with gamma=0 handled: R0 = %s", zero_gamma.basic_reproduction_number())
    except ValueError as exc:
        logger.error("SIR gamma=0 case rejected: %s", exc)
    try:
        SIRModel({**cfg["sir"], "beta": -0.01})
    except ValueError as exc:
        logger.warning("Invalid SIR parameter rejected as expected: %s", exc)

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    viz.plot_seir_result(seir_result, os.path.join(images_dir, "SEIR_model_result.png"))
    peak, day = _peak(seir_result["I"])
    lines = [
        f"N = {seir_model.N:.0f}, basic R0 = {seir_result['R0_basic']:.3f}",
        f"Peak infected {peak:.1f} on day {day}; final recovered {seir_result['R'][-1]:.1f}.",
    ]
    sections["Model fit assessment"].extend(lines)
    summary_path = os.path.join(app_config.OUTPUT_DIR, "data", "seir_summary.txt")
    app_config.ensure_parent_dir(summary_path)
    with open(summary_path, "w", encoding="utf-8") as fh:
        fh.write("SEIR model summary\n" + "=" * 40 + "\n")
        fh.write("\n".join(lines) + "\n")
        for key in ("S", "E", "I", "R"):
            fh.write(f"final {key} = {seir_result[key][-1]:.4f}\n")
    issues = val.check_finite_non_negative(seir_result)
    val.log_issues(issues, "SEIR result")


def run_real_data_analysis(cfg, sections):
    """Load the Hubei data, derive S/E/I/R, estimate parameters and compare models."""
    processor = DataProcessor()
    if not processor.load_raw_data(app_config.RAW_DATA_PATH):
        logger.error("Real data analysis skipped: cannot load %s", app_config.RAW_DATA_PATH)
        sections["Parameter estimation"].append("Real data unavailable; estimation skipped.")
        return None

    population = cfg["data"]["population"]
    processor.compute_compartments(population, cfg["data"]["latent_days"])
    processor.save_processed(
        [app_config.DATA_DIR, os.path.join(app_config.OUTPUT_DIR, "data")]
    )
    frame_issues = val.check_compartment_frame(processor.compartments, population)
    val.log_issues(frame_issues, "Compartment data")

    series = {key: processor.get_series(key) for key in ("S", "E", "I", "R")}
    fits = pe.estimate_all(series, population)
    pe.write_parameter_estimation(
        os.path.join(app_config.OUTPUT_DIR, "results", "parameter_estimation.txt"), fits
    )
    for fit in fits:
        sections["Parameter estimation"].append(
            f"{fit['model']}: "
            + ", ".join(
                f"{n} = {v:.5f} (+/-{e:.5f})"
                for n, v, e in zip(fit["names"], fit["values"], fit["errors"])
            )
            + f"; R0 = {fit['R0']:.3f}; RMSE = {fit['rmse']:.2f}."
        )
        sections["Model fit assessment"].append(
            f"{fit['model']} fit to real data: RMSE = {fit['rmse']:.2f}, "
            f"converged = {fit['success']}."
        )

    if fits:
        rows = me.compare_models(series["I"], series["R"], fits)
        me.write_model_comparison(
            os.path.join(app_config.OUTPUT_DIR, "results", "model_comparison.txt"), rows
        )
        for row in rows:
            sections["Prediction accuracy"].append(
                f"{row['model']}: MSE_I = {row['MSE_I']:.2f}, MAE_I = {row['MAE_I']:.2f}, "
                f"MSE_R = {row['MSE_R']:.2f}, MAE_R = {row['MAE_R']:.2f}."
            )
        best = me.best_model_name(rows)
        sections["Model comparison conclusions"].append(
            f"Best model by MSE of infectious cases: {best}."
        )
        sections["Model comparison conclusions"].append(
            "Estimated parameters are in-sample fits; the baseline shows whether "
            "the mechanistic models improve on a constant prediction."
        )
    return fits


def run_sensitivity_and_latent(cfg, sections):
    """Sensitivity analysis and latent-period comparison (SEIR)."""
    results_dir = os.path.join(app_config.OUTPUT_DIR, "results")
    rows = me.sensitivity_analysis(cfg["seir"])
    me.write_sensitivity_csv(os.path.join(results_dir, "sensitivity_analysis.csv"), rows)
    summary_lines = me.write_sensitivity_summary(
        os.path.join(results_dir, "sensitivity_analysis_summary.txt"), rows
    )
    sections["Sensitivity analysis"].extend(summary_lines)

    latent_rows = me.latent_period_comparison(cfg["seir"])
    me.write_latent_comparison(
        os.path.join(results_dir, "latent_period_comparison.txt"), latent_rows
    )
    base_peak = latent_rows[0]["peak_infected"] if latent_rows else 0.0
    sections["Model comparison conclusions"].append(
        "Latent-period infectiousness comparison: "
        + "; ".join(
            f"c={r['latent_infectiousness']:.1f} peak={r['peak_infected']:.1f}"
            for r in latent_rows
        )
        + f" (base peak {base_peak:.1f})."
    )


def _series_dict(model, keys):
    data = {"time": np.asarray(model.time, dtype=float)}
    for key in keys:
        data[key] = np.asarray(getattr(model, key), dtype=float)
    return data


def run_isolation(cfg, images_dir, sections):
    """Seven-state isolation model with and without isolation measures."""
    iso_cfg = dict(cfg["isolation"])
    no_iso_cfg = dict(iso_cfg, q=0.0)
    keys = ("I", "H", "Eq", "Sq", "R", "S", "E")
    with_iso = IsolationSEIRModel(iso_cfg)
    with_iso.solve_ode()
    without = IsolationSEIRModel(no_iso_cfg)
    without.solve_ode()

    viz.plot_isolation_comparison(
        _series_dict(without, keys),
        _series_dict(with_iso, keys),
        os.path.join(images_dir, "isolation_comparison.png"),
    )
    peak_no, day_no = _peak(without.I)
    peak_iso, day_iso = _peak(with_iso.I)
    cum_no = float(without.R[-1] + without.H[-1] + without.I[-1])
    cum_iso = float(with_iso.R[-1] + with_iso.H[-1] + with_iso.I[-1])
    reduction = 100.0 * (peak_no - peak_iso) / peak_no if peak_no > 0 else 0.0
    sections["Isolation and spatial results"].extend(
        [
            f"Without isolation: peak infected {peak_no:.1f} (day {day_no}), "
            f"cumulative cases {cum_no:.1f}.",
            f"With isolation (q={iso_cfg['q']}): peak infected {peak_iso:.1f} (day {day_iso}), "
            f"cumulative cases {cum_iso:.1f}.",
            f"Peak reduction from isolation: {reduction:.2f}%.",
        ]
    )
    issues = val.check_population_conservation(
        {k: getattr(with_iso, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")},
        with_iso.initial_state.sum(),
    )
    val.log_issues(issues, "Isolation model")


def run_spatial(cfg, images_dir, sections):
    """Spatial Brownian model with isolation; frames, time series and comparison."""
    spatial_cfg = dict(cfg["spatial"])
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation(snapshot_interval=cfg["frame_interval"])
    viz.plot_spatial_timeseries(result, os.path.join(images_dir, "spatial_brownian_timeseries.png"))
    frames = viz.save_spatial_frames(
        model.snapshots,
        spatial_cfg["grid_size"],
        os.path.join(images_dir, "spatial_spread_frames"),
    )
    logger.info("Saved %d spatial frames", len(frames))

    no_iso = SpatialBrownianModel(dict(spatial_cfg, v1=0.0, v2=0.0))
    baseline = no_iso.run_simulation()
    peak_iso, day_iso = _peak(result["I"])
    peak_no, day_no = _peak(baseline["I"])
    reduction = 100.0 * (peak_no - peak_iso) / peak_no if peak_no > 0 else 0.0
    sections["Isolation and spatial results"].extend(
        [
            f"Spatial model with isolation: peak infected {peak_iso:.0f} (day {day_iso}), "
            f"final recovered {result['R'][-1]:.0f}.",
            f"Spatial model without isolation: peak infected {peak_no:.0f} (day {day_no}), "
            f"final recovered {baseline['R'][-1]:.0f}.",
            f"Isolation reduces the peak by {reduction:.1f}% in the spatial model.",
            f"Animation frames written: {len(frames)}.",
        ]
    )
    issues = val.check_finite_non_negative(result)
    val.log_issues(issues, "Spatial result")


def build_arg_parser():
    parser = argparse.ArgumentParser(description="Infectious disease modeling pipeline")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial model")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    return parser


def main(argv=None):
    """Run the whole pipeline. Returns the process exit code."""
    args = build_arg_parser().parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, str(args.log_level).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cfg = app_config.load_config(args.config)
    app_config.ensure_output_tree()
    if not os.path.isfile(app_config.DEFAULT_CONFIG_PATH):
        app_config.save_config(cfg, app_config.DEFAULT_CONFIG_PATH)

    np.random.seed(int(cfg["data"]["random_seed"]))
    images_dir = os.path.join(app_config.OUTPUT_DIR, "images")
    sections = {name: [] for name in SECTION_NAMES}

    _guarded("classic models", run_classic_models, cfg, images_dir, sections)
    _guarded("real data", run_real_data_analysis, cfg, sections)
    _guarded("sensitivity", run_sensitivity_and_latent, cfg, sections)
    _guarded("isolation", run_isolation, cfg, images_dir, sections)
    if not args.skip_spatial:
        _guarded("spatial", run_spatial, cfg, images_dir, sections)

    report.write_analysis_summary(
        os.path.join(app_config.OUTPUT_DIR, "reports", "analysis_summary.txt"), sections
    )
    logger.info("Pipeline finished; outputs written to %s", app_config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
