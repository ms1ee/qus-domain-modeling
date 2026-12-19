"""Main entry point: runs all models, the real-data pipeline, the isolation and
spatial studies, the evaluation and writes the analysis report.

Usage (from the project root):  python src/main.py [optional_config.json]
"""

import argparse
import logging
import os
import sys

import numpy as np

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import (EPIDEMIC_XLSX, FRAME_DIR, IMAGE_DIR, PROCESSED_DIR,  # noqa: E402
                    REPORT_DIR, RESULT_DIR, OUTPUT_DIR, load_config)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_predictions, latent_period_comparison,  # noqa: E402
                              run_sensitivity_analysis, write_latent_period_comparison,
                              write_model_comparison, write_sensitivity_results)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (fit_seir, fit_sir,  # noqa: E402
                                  write_parameter_estimation)
from utils import (check_result_consistency, ensure_directories, save_csv,  # noqa: E402
                   save_json, write_lines)
from visualization import (plot_isolation_comparison, plot_seir,  # noqa: E402
                           plot_si, plot_sir, plot_spatial_timeseries,
                           save_spatial_frames)

logger = logging.getLogger("main")

SPATIAL_SCENARIOS = [
    ("no isolation", 0.0, 0.0),
    ("exposed isolation only (v1)", 1 / 5, 0.0),
    ("infectious isolation only (v2)", 0.0, 1 / 3),
    ("full isolation (v1 and v2)", 1 / 5, 1 / 3),
]


def run_si(cfg):
    """Run the SI model and save its figure."""
    result = SIModel(cfg).run_simulation()
    plot_si(result, os.path.join(IMAGE_DIR, "SI_model_result.png"))
    logger.info("SI model: final infectious = %.1f", result["I"][-1])
    return result


def run_sir(cfg):
    """Run the SIR model, save its figures and report R0."""
    model = SIRModel(cfg)
    result = model.run_simulation()
    for issue in check_result_consistency(result, population=model.N, keys=("S", "I", "R")):
        logger.warning("SIR consistency: %s", issue)
    plot_sir(result, os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    logger.info("SIR model: R0 = %s, peak I = %.1f", model.basic_reproduction_number,
                float(np.max(result["I"])))
    return model, result


def demonstrate_sir_validation():
    """Show that invalid SIR parameters are detected with specific messages."""
    cases = {
        "negative gamma": {"gamma": -0.1},
        "negative beta": {"beta": -0.05},
        "out-of-range beta": {"beta": 50.0},
        "abnormal initial conditions": {"S0": -5},
        "inconsistent initial conditions": {"S0": 9000},
        "non-positive population": {"N": 0},
        "incorrect time parameter (days)": {"days": 0},
        "incorrect time parameter (dt)": {"dt": 2.0},
    }
    base = dict(SIRModel.DEFAULT_CONFIG)
    for label, override in cases.items():
        try:
            SIRModel(dict(base, **override))
            logger.info("Validation '%s': accepted", label)
        except ValueError as exc:
            logger.info("Validation '%s': rejected -> %s", label, exc)
    try:
        model = SIRModel(dict(base, gamma=0.0))
        model.run_simulation()
        logger.info("Edge case gamma=0: runs as SI model, R0 = %s",
                    model.basic_reproduction_number)
    except ValueError as exc:
        logger.error("Unexpected rejection of gamma=0: %s", exc)


def run_seir(cfg):
    """Run the SEIR model, save its figure and summary file."""
    model = SEIRModel(cfg)
    result = model.run_simulation()
    plot_seir(result, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    lines = [
        "SEIR model summary",
        f"Population N = {model.N}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious = {np.max(result['I']):.2f} at day {int(np.argmax(result['I']))}",
        f"Final recovered = {result['R'][-1]:.2f}",
        f"Final susceptible = {result['S'][-1]:.2f}",
    ]
    write_lines(os.path.join(PROCESSED_DIR, "seir_summary.txt"), lines)
    return model, result


def run_data_pipeline(cfg):
    """Load real data, produce S/E/I/R files, fit parameters and compare predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(EPIDEMIC_XLSX):
        logger.warning("Epidemic data unavailable (%s); skipping real-data modelling",
                       EPIDEMIC_XLSX)
        return None
    processor.save_raw_csv(os.path.join(PROCESSED_DIR, "raw_epidemic_data.csv"))
    N = float(cfg["data"]["population"])
    comp = processor.compute_compartments(N, cfg["data"]["latent_days"])
    processor.save_compartments(PROCESSED_DIR)

    I_obs, R_obs, E_obs = comp["I"], comp["R"], comp["E"]
    sir_fit = fit_sir(I_obs, R_obs, N)
    seir_fit = fit_seir(I_obs, R_obs, N, E_obs[0])
    write_parameter_estimation(os.path.join(RESULT_DIR, "parameter_estimation.txt"),
                               sir_fit, seir_fit, N)

    days = len(I_obs) - 1
    predictions = {}
    if sir_fit is not None:
        sir_cfg = {"N": N, "beta": sir_fit["beta"], "gamma": sir_fit["gamma"],
                   "S0": N - I_obs[0] - R_obs[0], "I0": I_obs[0], "R0": R_obs[0],
                   "days": days, "dt": 1.0}
        predictions["SIR (fitted)"] = SIRModel(sir_cfg).run_simulation()["I"]
    if seir_fit is not None:
        seir_cfg = {"N": N, "beta": seir_fit["beta"], "sigma": seir_fit["sigma"],
                    "gamma": seir_fit["gamma"], "r": 1.0, "S0": None,
                    "E0": E_obs[0], "I0": I_obs[0], "R0": R_obs[0],
                    "days": days, "dt": 1.0}
        predictions["SEIR (fitted)"] = SEIRModel(seir_cfg).run_simulation()["I"]
    metrics = compare_predictions(I_obs, predictions) if predictions else {}
    notes = [f"Column mapping accuracy: {processor.mapping_accuracy:.0%}"]
    write_model_comparison(os.path.join(RESULT_DIR, "model_comparison.txt"),
                           metrics, len(I_obs), notes)
    return {"N": N, "sir_fit": sir_fit, "seir_fit": seir_fit, "I_obs": I_obs,
            "metrics": metrics, "mapping_accuracy": processor.mapping_accuracy,
            "observed_peak": float(np.max(I_obs)), "n_days": len(I_obs)}


def run_isolation(cfg):
    """Compare the seven-state isolation model with and without isolation."""
    after = IsolationSEIRModel(cfg)
    after.solve_ode()
    before_cfg = dict(cfg, q=0.0)
    before = IsolationSEIRModel(before_cfg)
    before.solve_ode()
    after_d = {"time": after.time, "I": after.I, "H": after.H, "Sq": after.Sq, "Eq": after.Eq}
    before_d = {"time": before.time, "I": before.I, "H": before.H}
    plot_isolation_comparison(before_d, after_d, os.path.join(IMAGE_DIR, "isolation_comparison.png"))
    return {
        "peak_I_before": float(np.max(before.I)), "peak_I_after": float(np.max(after.I)),
        "peak_H_before": float(np.max(before.H)), "peak_H_after": float(np.max(after.H)),
        "infected_before": float(before.N - before.S[-1]),
        "infected_after": float(after.N - after.S[-1]),
        "R0": after.basic_reproduction_number,
    }


def run_spatial(cfg):
    """Run the spatial Brownian-motion model under the isolation strategies."""
    rows = []
    full_model, full_result = None, None
    for name, v1, v2 in SPATIAL_SCENARIOS:
        model = SpatialBrownianModel(dict(cfg, v1=v1, v2=v2))
        result = model.run_simulation()
        peak = float(np.max(result["I"]))
        peak_day = int(np.argmax(result["I"]))
        total = float(model.num_individuals - result["S"][-1])
        rows.append([name, v1, v2, peak, peak_day, total, float(result["R"][-1])])
        logger.info("Spatial scenario '%s': peak I = %d, ever infected = %d",
                    name, peak, total)
        if name.startswith("full"):
            full_model, full_result = model, result
    save_csv(os.path.join(RESULT_DIR, "spatial_isolation_scenarios.csv"),
             ["scenario", "v1", "v2", "peak_infected", "peak_day", "ever_infected",
              "final_recovered"], rows)
    plot_spatial_timeseries(full_result, os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"))
    save_spatial_frames(full_model.snapshots, FRAME_DIR, full_model.grid_size)
    return {"rows": rows}


def run_evaluation(cfg, data_summary):
    """Sensitivity analysis and latent-period comparison."""
    rows, elasticities = run_sensitivity_analysis(cfg["seir"])
    ranking = write_sensitivity_results(os.path.join(RESULT_DIR, "sensitivity_analysis.csv"),
                                        os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"),
                                        rows, elasticities)
    observed = data_summary["I_obs"] if data_summary else None
    scenarios = latent_period_comparison(cfg["seir"], observed)
    write_latent_period_comparison(os.path.join(RESULT_DIR, "latent_period_comparison.txt"),
                                   scenarios)
    return {"ranking": ranking, "latent": scenarios}


def write_report(cfg, si_res, sir_info, seir_info, data_summary, iso, spatial, evaluation):
    """Write the brief analysis summary report."""
    sir_model, _ = sir_info
    seir_model, seir_res = seir_info
    lines = ["ANALYSIS SUMMARY", "=" * 60, "", "1. Model fit assessment"]
    lines += [
        f"  SI : final infectious = {si_res['I'][-1]:.1f} of N = {cfg['si']['N']}",
        f"  SIR: R0 = {sir_model.basic_reproduction_number:.3f}, "
        f"peak I = {np.max(sir_info[1]['I']):.1f}",
        f"  SEIR: R0 = {seir_res['R0_basic']:.3f}, peak I = {np.max(seir_res['I']):.1f}",
    ]
    lines += ["", "2. Parameter estimation results"]
    if data_summary is None:
        lines.append("  Real data not available; estimation skipped.")
    else:
        sf, ef = data_summary["sir_fit"], data_summary["seir_fit"]
        if sf:
            lines.append(f"  SIR fit: beta = {sf['beta']:.4f}, gamma = {sf['gamma']:.4f}, "
                         f"R0 = {sf['R0']:.3f}, RMSE(I) = {sf['rmse_I']:.1f}")
        if ef:
            lines.append(f"  SEIR fit: beta = {ef['beta']:.4f}, sigma = {ef['sigma']:.4f}, "
                         f"gamma = {ef['gamma']:.4f}, RMSE(I) = {ef['rmse_I']:.1f}")
        lines.append(f"  Column mapping accuracy: {data_summary['mapping_accuracy']:.0%}")
    lines += ["", "3. Prediction accuracy analysis"]
    if data_summary and data_summary["metrics"]:
        for name, vals in data_summary["metrics"].items():
            lines.append(f"  {name}: MSE = {vals['MSE']:.2f}, MAE = {vals['MAE']:.2f}")
    else:
        lines.append("  Not available (no observed data).")
    lines += ["", "4. Sensitivity analysis"]
    for name, value in evaluation["ranking"]:
        lines.append(f"  {name}: elasticity of peak = {value:+.4f}")
    lines += ["", "5. Isolation and spatial results"]
    lines += [
        f"  Isolation model peak I: {iso['peak_I_before']:.0f} (no isolation) vs "
        f"{iso['peak_I_after']:.0f} (with isolation)",
        f"  Isolation model ever infected: {iso['infected_before']:.0f} vs "
        f"{iso['infected_after']:.0f}",
    ]
    for row in spatial["rows"]:
        lines.append(f"  Spatial '{row[0]}': peak I = {row[3]:.0f}, ever infected = {row[5]:.0f}")
    lines += ["", "6. Model comparison conclusions"]
    if data_summary and data_summary["metrics"]:
        best = min(data_summary["metrics"].items(), key=lambda kv: kv[1]["MSE"])[0]
        lines.append(f"  Best-fitting model against observed data (lowest MSE): {best}")
    lines.append("  Isolation and latent-period results are reported in results/.")
    write_lines(os.path.join(REPORT_DIR, "analysis_summary.txt"), lines)


def main(argv=None):
    """Run the complete project workflow."""
    parser = argparse.ArgumentParser(description="Markov chain epidemic models")
    parser.add_argument("config", nargs="?", default=None, help="optional JSON config file")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    cfg = load_config(args.config)
    ensure_directories([OUTPUT_DIR, IMAGE_DIR, FRAME_DIR, PROCESSED_DIR, RESULT_DIR, REPORT_DIR])
    save_json(os.path.join(OUTPUT_DIR, "config_used.json"), cfg)

    si_res = run_si(cfg["si"])
    sir_info = run_sir(cfg["sir"])
    demonstrate_sir_validation()
    seir_info = run_seir(cfg["seir"])
    data_summary = run_data_pipeline(cfg)
    iso = run_isolation(cfg["isolation"])
    spatial = run_spatial(cfg["spatial"])
    evaluation = run_evaluation(cfg, data_summary)
    write_report(cfg, si_res, sir_info, seir_info, data_summary, iso, spatial, evaluation)
    logger.info("All outputs written to %s", OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
