"""Main entry point: runs every model, the data pipeline and the evaluation.

Usage (from the project root):
    python src/main.py [--data-file data/epidemic_data.xlsx] [--skip-data]
                       [--skip-spatial] [--no-frames] [--config config/model_config.json]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# Make the src/ directory importable when run as a script.
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

import config as cfgmod  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    check_consistency,
    compare_models,
    latent_period_comparison,
    sensitivity_analysis,
    spatial_strategy_comparison,
    write_text_report,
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
    write_estimation_report,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--data-file", default=str(cfgmod.RAW_DATA_FILE),
                        help="Excel or CSV file with Hubei COVID-19 data")
    parser.add_argument("--config", default=str(cfgmod.MODEL_CONFIG_FILE),
                        help="JSON file with model parameters")
    parser.add_argument("--skip-data", action="store_true", help="skip the real-data pipeline")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial model")
    parser.add_argument("--no-frames", action="store_true", help="do not save animation frames")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    return parser.parse_args(argv)


def run_basic_models(configs: dict, report: list) -> dict:
    """SI, SIR and SEIR simulations with plots, plus SIR validation examples."""
    results = {}
    si_res = SIModel(configs["si"]).run_simulation()
    plot_si(si_res, cfgmod.IMAGES_DIR / "SI_model_result.png")
    results["SI"] = si_res
    report.append(("Classic models", [
        f"SI: final infectious = {si_res['I'][-1]:.1f} of N={configs['si']['N']}",
    ]))

    # Parameter validation demonstration (invalid inputs must raise, not crash).
    validation_lines = []
    bad_cases = [
        {"beta": -0.1}, {"gamma": -0.1}, {"N": 0}, {"S0": 5000}, {"days": 0}, {"dt": 2.0},
    ]
    for bad in bad_cases:
        try:
            SIRModel({**configs["sir"], **bad})
            validation_lines.append(f"{bad}: accepted (unexpected)")
        except ValueError as exc:
            validation_lines.append(f"{bad}: rejected -> {exc}")
            logger.info("SIR validation: %s", exc)

    zero_gamma = SIRModel({**configs["sir"], "gamma": 0.0})
    zero_res = zero_gamma.run_simulation()
    validation_lines.append(
        f"gamma=0 accepted: R0={zero_gamma.basic_reproduction_number()}, "
        f"final R={zero_res['R'][-1]:.1f} (SI behaviour)"
    )

    sir_model = SIRModel(configs["sir"])
    sir_res = sir_model.run_simulation()
    plot_sir(sir_res, cfgmod.IMAGES_DIR / "SIR_model_result.png")
    results["SIR"] = sir_res
    report.append(("SIR model", [
        f"R0 = beta/gamma = {sir_model.basic_reproduction_number():.3f}",
        f"Final removed fraction = {sir_res['R'][-1] / sir_model.N:.4f}",
        *validation_lines,
    ]))

    seir_model = SEIRModel(configs["seir"])
    seir_res = seir_model.run_simulation()
    plot_seir(seir_res, cfgmod.IMAGES_DIR / "SEIR_model_result.png")
    results["SEIR"] = seir_res
    summary_path = cfgmod.PROCESSED_DATA_DIR / "seir_summary.txt"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        "SEIR model summary\n"
        f"R0_basic = {seir_res['R0_basic']:.4f}\n"
        f"peak infectious = {seir_res['I'].max():.2f} on day {int(np.argmax(seir_res['I']))}\n"
        f"final susceptible = {seir_res['S'][-1]:.2f}\n"
        f"final removed = {seir_res['R'][-1]:.2f}\n",
        encoding="utf-8",
    )
    report.append(("SEIR model", [f"R0_basic = {seir_res['R0_basic']:.4f}"]))
    return results


def run_data_pipeline(configs: dict, data_file: Path, report: list):
    """Load real data, derive S/E/I/R, fit SI/SIR/SEIR and compare predictions."""
    dp = DataProcessor()
    if not dp.load_raw_data(data_file):
        msg = f"Could not load {data_file}; the real-data pipeline was skipped."
        logger.warning(msg)
        report.append(("Real data", [msg]))
        return None
    dp.save_raw_csv(cfgmod.RAW_CSV_FILE)
    processed = dp.preprocess()
    dp.save_standard_files(cfgmod.PROCESSED_DATA_DIR)
    N = dp.population
    I_obs = processed["I"].to_numpy(float)
    R_obs = processed["R"].to_numpy(float)
    E_obs = processed["E"].to_numpy(float)

    si_fit = fit_si(I_obs, N)
    sir_fit = fit_sir(I_obs, R_obs, N)
    seir_fit = fit_seir(E_obs, I_obs, R_obs, N)
    write_estimation_report(cfgmod.RESULTS_DIR / "parameter_estimation.txt",
                            [si_fit, sir_fit, seir_fit], N)
    comparison = compare_models(
        I_obs,
        {"SI": si_fit.fitted["I"], "SIR": sir_fit.fitted["I"], "SEIR": seir_fit.fitted["I"]},
        cfgmod.RESULTS_DIR / "model_comparison.txt",
    )
    report.append(("Real data preprocessing", [
        f"Rows loaded: {len(processed)}",
        f"Column matching accuracy: {100.0 * dp.match_accuracy:.1f}%",
        *[f"  {line}" for line in dp.match_log],
        f"Integrity issues: {dp.integrity_issues if dp.integrity_issues else 'none'}",
    ]))
    report.append(("Parameter estimation", [
        f"SIR: beta={sir_fit.values[0]:.5f}, gamma={sir_fit.values[1]:.5f}, "
        f"R0={sir_fit.extra['R0']:.3f}, RMSE(I)={sir_fit.rmse:.2f}",
        f"SEIR: beta={seir_fit.values[0]:.5f}, sigma={seir_fit.values[1]:.5f}, "
        f"gamma={seir_fit.values[2]:.5f}, RMSE(I)={seir_fit.rmse:.2f}",
        f"SI: k={si_fit.values[0]:.5f}, RMSE(I)={si_fit.rmse:.2f}",
    ]))
    best = comparison.iloc[0]
    report.append(("Model comparison", [
        *[f"{row['model']}: MSE={row['MSE']:.2f}, MAE={row['MAE']:.2f}"
          for _, row in comparison.iterrows()],
        f"Best model by MSE: {best['model']}",
    ]))
    return {"si": si_fit, "sir": sir_fit, "seir": seir_fit, "comparison": comparison}


def run_isolation_models(configs: dict, report: list) -> None:
    """Isolation SEIR model and the comparison with a no-isolation baseline."""
    iso_cfg = configs["isolation_seir"]
    isolated = IsolationSEIRModel(iso_cfg)
    iso_res = isolated.solve_ode()
    baseline_cfg = {**iso_cfg, "q": 0.0, "alpha": 0.0, "lambda_val": 0.0,
                    "deltaH": 0.0, "deltaI": 0.0, "gammaI": iso_cfg["gamma"]}
    base_res = IsolationSEIRModel(baseline_cfg).solve_ode()
    plot_isolation_comparison(base_res, iso_res, cfgmod.IMAGES_DIR / "isolation_comparison.png")
    N = iso_cfg["N"]
    base_total = N - base_res["S"][-1]
    iso_total = N - iso_res["S"][-1]
    report.append(("Isolation SEIR model", [
        f"Peak infectious without isolation: {base_res['I'].max():.1f}",
        f"Peak infectious with isolation: {iso_res['I'].max():.1f}",
        f"Total infected without isolation: {base_total:.1f}",
        f"Total infected with isolation: {iso_total:.1f}",
        f"Consistency issues: {check_consistency(iso_res, N, tol=1e-3) or 'none'}",
    ]))


def run_spatial_models(configs: dict, report: list, save_frames: bool) -> None:
    """Spatial Brownian-motion simulation, frames, time series and strategy comparison."""
    spatial_cfg = configs["spatial"]
    model = SpatialBrownianModel(spatial_cfg)
    frame_days = list(range(0, int(spatial_cfg["days"]) + 1, 10))
    res = model.run_simulation(snapshot_days=frame_days)
    plot_spatial_timeseries(res, cfgmod.IMAGES_DIR / "spatial_brownian_timeseries.png")
    if save_frames:
        save_spatial_frames(res["snapshots"], spatial_cfg["grid_size"], cfgmod.SPATIAL_FRAMES_DIR)
    spatial_strategy_comparison(spatial_cfg, cfgmod.RESULTS_DIR / "spatial_isolation_strategies.txt")
    report.append(("Spatial Brownian-motion model", [
        f"Individuals: {spatial_cfg['num_individuals']}, grid: {spatial_cfg['grid_size']}x"
        f"{spatial_cfg['grid_size']}",
        f"Total infections: {res['total_infections']}",
        f"Peak infectious: {res['I'].max():.0f} on day {int(np.argmax(res['I']))}",
        "Isolation strategy comparison: results/spatial_isolation_strategies.txt",
    ]))


def run_evaluation(report: list) -> None:
    """Sensitivity analysis and latent-period comparison."""
    df = sensitivity_analysis(cfgmod.RESULTS_DIR / "sensitivity_analysis.csv",
                              cfgmod.RESULTS_DIR / "sensitivity_analysis_summary.txt")
    latent = latent_period_comparison(cfgmod.RESULTS_DIR / "latent_period_comparison.txt")
    report.append(("Sensitivity analysis", [
        f"Rows written: {len(df)} (results/sensitivity_analysis.csv)",
        "Summary: results/sensitivity_analysis_summary.txt",
    ]))
    report.append(("Latent period (incubation infectiousness)", [
        f"Total infected without latent infectiousness: {latent.iloc[0]['total_infected']:.1f}",
        f"Total infected with latent infectiousness: {latent.iloc[1]['total_infected']:.1f}",
    ]))


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfgmod.ensure_output_dirs()
    configs = cfgmod.load_model_configs(Path(args.config))
    report: list = []
    try:
        run_basic_models(configs, report)
        if not args.skip_data:
            run_data_pipeline(configs, Path(args.data_file), report)
        else:
            report.append(("Real data", ["Skipped by command-line option."]))
        run_isolation_models(configs, report)
        if not args.skip_spatial:
            run_spatial_models(configs, report, save_frames=not args.no_frames)
        run_evaluation(report)
    except Exception as exc:  # report the failure in the summary rather than crashing silently
        logger.exception("Pipeline failed: %s", exc)
        report.append(("Error", [str(exc)]))
        write_text_report(cfgmod.REPORTS_DIR / "analysis_summary.txt", report)
        return 1
    write_text_report(cfgmod.REPORTS_DIR / "analysis_summary.txt", report)
    logger.info("Analysis complete. Outputs written to %s", cfgmod.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
