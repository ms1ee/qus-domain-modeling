"""Main entry point.

Runs the classic SI/SIR/SEIR models, the Hubei real-data modelling and parameter
estimation, the isolation SEIR model, the spatial Brownian model, the model
evaluation (sensitivity, prediction error, latent period) and writes the
analysis summary. Run from the project root with:

    python src/main.py [--config CONFIG.json] [--data FILE.xlsx] [--output DIR]
"""

import argparse
import logging
import os
import sys

import numpy as np

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config import load_config, resolve_path, save_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from data_validation import check_raw_data_integrity, check_result_consistency  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_latent_infectivity, compute_error_metrics, run_sensitivity_analysis,
    write_latent_comparison, write_model_comparison, write_sensitivity_csv,
    write_sensitivity_summary)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_parameter_estimates  # noqa: E402
from report_generator import write_analysis_summary, write_text_lines  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison, plot_real_data_fit, plot_seir_model,
    plot_si_model, plot_sir_model, plot_spatial_frames, plot_spatial_timeseries)

LOGGER = logging.getLogger("epidemic_markov")

OUTPUT_SUBDIRS = {
    "images": "images",
    "frames": os.path.join("images", "spatial_spread_frames"),
    "data": "data",
    "results": "results",
    "reports": "reports",
}


def prepare_output_dirs(output_root):
    """Create the output directory tree and return the paths by key."""
    dirs = {}
    for key, sub in OUTPUT_SUBDIRS.items():
        path = os.path.join(output_root, sub)
        os.makedirs(path, exist_ok=True)
        dirs[key] = path
    return dirs


def _run_stage(name, status, func, *args):
    """Run one stage; record its status and never let an exception stop the run."""
    try:
        result = func(*args)
        status[name] = "OK" if result is not None else "SKIPPED"
        return result
    except Exception as exc:  # error handling: log and continue with other stages
        LOGGER.error("Stage '%s' failed: %s", name, exc, exc_info=True)
        status[name] = f"FAILED ({exc})"
        return None


def _peak(series):
    """Return (peak value, index of peak)."""
    arr = np.asarray(series, dtype=float)
    idx = int(np.argmax(arr))
    return float(arr[idx]), idx


def run_basic_models(cfg, dirs):
    """Stage 1: SI, SIR and SEIR simulations with figures and SEIR summary."""
    images = dirs["images"]

    si_model = SIModel(cfg["si"])
    si_res = si_model.run_simulation()
    plot_si_model(si_res, os.path.join(images, "SI_model_result.png"))

    sir_model = SIRModel(cfg["sir"])
    sir_res = sir_model.run_simulation()
    plot_sir_model(sir_res, os.path.join(images, "SIR_model_result.png"))

    seir_model = SEIRModel(cfg["seir"])
    seir_res = seir_model.run_simulation()
    plot_seir_model(seir_res, os.path.join(images, "SEIR_model_result.png"))

    for label, res, n_pop, keys in (
            ("SI", si_res, si_model.N, ("S", "I")),
            ("SIR", sir_res, sir_model.N, ("S", "I", "R")),
            ("SEIR", seir_res, seir_model.N, ("S", "E", "I", "R"))):
        for issue in check_result_consistency(res, n_pop, keys=keys):
            LOGGER.warning("%s consistency: %s", label, issue)

    peak_i, peak_day = _peak(seir_res["I"])
    lines = [
        "SEIR model summary",
        f"Population N = {seir_model.N:.0f}",
        f"Transmission rate beta = {seir_model.beta}",
        f"Incubation-to-infection rate sigma = {seir_model.sigma}",
        f"Recovery rate gamma = {seir_model.gamma}",
        f"Basic reproduction number beta/gamma = {seir_res['R0_basic']:.4f}",
        f"Peak infectious = {peak_i:.2f} at day {peak_day}",
        f"Final susceptible = {seir_res['S'][-1]:.2f}",
        f"Final recovered = {seir_res['R'][-1]:.2f}",
        f"Days simulated = {seir_model.days}",
    ]
    write_text_lines(os.path.join(dirs["data"], "seir_summary.txt"), lines)
    return {
        "SI": si_res, "SIR": sir_res, "SEIR": seir_res,
        "SI_N": si_model.N, "SIR_R0": sir_model.basic_reproduction_number(),
        "SEIR_R0": seir_res["R0_basic"],
    }


def run_real_data(cfg, dirs):
    """Stage 2: Hubei data preprocessing, parameter estimation and model comparison."""
    real_cfg = cfg["real_data"]
    population = float(real_cfg["population"])
    raw_path = resolve_path(cfg["paths"]["raw_data"])

    processor = DataProcessor()
    if not processor.load_raw_data(raw_path):
        LOGGER.warning("Real data unavailable (%s); real-data modules skipped",
                       processor.last_error)
        return None
    for issue in check_raw_data_integrity(processor.raw_data):
        LOGGER.warning("Data integrity: %s", issue)

    comp = processor.compute_compartments(population, real_cfg["incubation_days"])
    processor.save_processed_data(comp, dirs["data"])

    observed = {"I": comp["I"], "R": comp["R"], "E": comp["E"]}
    estimator = ParameterEstimator(population, observed)
    estimates = estimator.fit_all()
    write_parameter_estimates(os.path.join(dirs["results"], "parameter_estimation.txt"),
                              estimates, population)

    days = comp["I"].size - 1
    i0 = float(comp["I"][0])
    r0 = float(comp["R"][0])
    e0 = float(comp["E"][0])

    p_si = estimates["SI"]["parameters"]
    p_sir = estimates["SIR"]["parameters"]
    p_seir = estimates["SEIR"]["parameters"]
    predictions = {
        "SI": SIModel({"N": population, "beta": p_si["beta_eff"], "r": 1.0,
                       "S0": population - i0, "I0": i0, "days": days,
                       "dt": 0.1}).run_simulation()["I"],
        "SIR": SIRModel({"N": population, "beta": p_sir["beta"],
                         "gamma": p_sir["gamma"], "I0": i0, "R0": r0,
                         "days": days, "dt": 0.1}).run_simulation()["I"],
        "SEIR": SEIRModel({"N": population, "beta": p_seir["beta"],
                           "sigma": p_seir["sigma"], "gamma": p_seir["gamma"],
                           "S0": max(population - e0 - i0 - r0, 0.0),
                           "E0": e0, "I0": i0, "R0": r0, "days": days,
                           "dt": 0.1}).run_simulation()["I"],
    }
    observed_i = comp["I"]
    metrics = {name: compute_error_metrics(observed_i, pred)
               for name, pred in predictions.items()}
    write_model_comparison(os.path.join(dirs["results"], "model_comparison.txt"),
                           metrics, observed_label="I")
    plot_real_data_fit(np.arange(observed_i.size, dtype=float), observed_i, predictions,
                       os.path.join(dirs["images"], "real_data_fit.png"))
    return {"estimates": estimates, "metrics": metrics, "observed_I": observed_i,
            "days": observed_i.size}


def run_isolation(cfg, dirs):
    """Stage 3: isolation SEIR with and without isolation measures."""
    with_model = IsolationSEIRModel(cfg["isolation"])
    with_model.solve_ode()
    with_res = with_model.get_results()

    no_cfg = dict(cfg["isolation"])
    no_cfg["q"] = 0.0  # disables contact-triggered isolation
    without_model = IsolationSEIRModel(no_cfg)
    without_model.solve_ode()
    without_res = without_model.get_results()

    plot_isolation_comparison(without_res, with_res,
                              os.path.join(dirs["images"], "isolation_comparison.png"))
    return {"with": with_res, "without": without_res}


def run_spatial(cfg, dirs):
    """Stage 4: spatial Brownian model with and without isolation strategies."""
    base = cfg["spatial"]
    no_iso = SpatialBrownianModel(dict(base, v1=0.0, v2=0.0)).run_simulation()
    iso = SpatialBrownianModel(dict(base)).run_simulation()
    plot_spatial_timeseries({"no isolation": no_iso, "with isolation": iso},
                            os.path.join(dirs["images"], "spatial_brownian_timeseries.png"))
    plot_spatial_frames(iso["snapshots"], base["grid_size"], dirs["frames"])
    return {"no_isolation": no_iso, "isolation": iso}


def run_evaluation(cfg, dirs):
    """Stage 5: sensitivity analysis and latent-period comparison."""
    analysis = run_sensitivity_analysis(cfg["sensitivity"], relative_change=0.1)
    write_sensitivity_csv(os.path.join(dirs["results"], "sensitivity_analysis.csv"),
                          analysis["rows"])
    write_sensitivity_summary(os.path.join(dirs["results"],
                                           "sensitivity_analysis_summary.txt"), analysis)
    latent = compare_latent_infectivity(cfg["sensitivity"],
                                        cfg["latent_period"]["latent_infectivity"])
    write_latent_comparison(os.path.join(dirs["results"], "latent_period_comparison.txt"),
                            latent)
    return {"sensitivity": analysis, "latent": latent}


def build_report_sections(status, basic, real, iso, spatial, evaluation):
    """Assemble the sections of the analysis summary."""
    sections = [("Run status", [f"{name}: {state}" for name, state in status.items()])]

    if basic:
        si_final = float(basic["SI"]["I"][-1])
        sir_peak, sir_day = _peak(basic["SIR"]["I"])
        seir_peak, seir_day = _peak(basic["SEIR"]["I"])
        sections.append(("Classic model results", [
            f"SI: final infectious = {si_final:.1f} of N = {basic['SI_N']:.0f}",
            f"SIR: R0 = beta/gamma = {basic['SIR_R0']:.3f}; peak infected = "
            f"{sir_peak:.1f} at day {sir_day}",
            f"SEIR: R0 = beta/gamma = {basic['SEIR_R0']:.3f}; peak infected = "
            f"{seir_peak:.1f} at day {seir_day}",
        ]))

    if real:
        fit_lines = [f"Observed days: {real['days']}"]
        for name in ("SI", "SIR", "SEIR"):
            est = real["estimates"][name]
            params = ", ".join(f"{k} = {v:.5g}" for k, v in est["parameters"].items())
            fit_lines.append(f"{name}: {params}; RMSE(I) = {est['rmse_I']:.4g}"
                             f"; converged = {est['success']}")
            if "R0" in est:
                fit_lines.append(f"  {name} R0 (beta/gamma) = {est['R0']:.4f}")
        sections.append(("Model fit assessment and parameter estimation", fit_lines))

        acc = [f"{name}: MSE = {m['MSE']:.4g}, MAE = {m['MAE']:.4g}, RMSE = {m['RMSE']:.4g}"
               for name, m in real["metrics"].items()]
        best = min(real["metrics"], key=lambda k: real["metrics"][k]["MSE"])
        acc.append(f"Best prediction accuracy (lowest MSE): {best}")
        sections.append(("Prediction accuracy analysis", acc))

    if evaluation:
        sens = evaluation["sensitivity"]
        sens_lines = [f"{name}: final-size elasticity = {coeffs['final_size']:.3f}, "
                      f"peak-infected elasticity = {coeffs['peak_infected']:.3f}"
                      for name, coeffs in sens["coefficients"].items()]
        sections.append(("Sensitivity analysis results", sens_lines))
        latent = evaluation["latent"]
        names = list(latent)
        if len(names) == 2:
            a, b = latent[names[0]], latent[names[1]]
            sections.append(("Latent-period infectiousness", [
                f"Final size: without = {a['final_size']:.2f}, with = {b['final_size']:.2f}",
                f"Peak infected: without = {a['peak_infected']:.2f}, "
                f"with = {b['peak_infected']:.2f}",
            ]))

    conclusions = []
    if iso:
        peak_with, _ = _peak(iso["with"]["I"])
        peak_without, _ = _peak(iso["without"]["I"])
        reduction = 100.0 * (1.0 - peak_with / peak_without) if peak_without > 0 else 0.0
        conclusions.append(f"Isolation (improved SEIR): peak infectious reduced from "
                           f"{peak_without:.1f} to {peak_with:.1f} ({reduction:.1f}%).")
    if spatial:
        peak_no, _ = _peak(spatial["no_isolation"]["I"])
        peak_iso, _ = _peak(spatial["isolation"]["I"])
        cum_no = float(spatial["no_isolation"]["cumulative_infected"][-1])
        cum_iso = float(spatial["isolation"]["cumulative_infected"][-1])
        conclusions.append(f"Spatial model: peak infectious {peak_no:.0f} without isolation "
                           f"vs {peak_iso:.0f} with isolation; cumulative infected "
                           f"{cum_no:.0f} vs {cum_iso:.0f}.")
    if real:
        best = min(real["metrics"], key=lambda k: real["metrics"][k]["MSE"])
        conclusions.append(f"Among SI, SIR and SEIR, {best} gives the lowest prediction "
                           f"error on the Hubei data.")
    if evaluation:
        conclusions.append("Including infectiousness in the incubation period raises the "
                           "effective reproduction number and the final epidemic size.")
    if not conclusions:
        conclusions.append("No stage produced results; check the log for errors.")
    sections.append(("Model comparison conclusions", conclusions))
    return sections


def run_all(cfg, dirs):
    """Execute all stages and return the report sections and failure count."""
    status = {}
    basic = _run_stage("classic models", status, run_basic_models, cfg, dirs)
    real = _run_stage("real data modelling", status, run_real_data, cfg, dirs)
    iso = _run_stage("isolation SEIR", status, run_isolation, cfg, dirs)
    spatial = _run_stage("spatial Brownian model", status, run_spatial, cfg, dirs)
    evaluation = _run_stage("model evaluation", status, run_evaluation, cfg, dirs)
    sections = build_report_sections(status, basic, real, iso, spatial, evaluation)
    failures = sum(1 for state in status.values() if state.startswith("FAILED"))
    return sections, failures


def main(argv=None):
    """Command-line entry point. Returns a process exit code."""
    parser = argparse.ArgumentParser(
        description="Markov chain / Brownian motion epidemic modelling pipeline.")
    parser.add_argument("--config", default=None,
                        help="JSON configuration file (default: config/model_config.json)")
    parser.add_argument("--data", default=None,
                        help="raw Excel data file (overrides the configured path)")
    parser.add_argument("--output", default=None,
                        help="output directory (overrides the configured path)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(args.config)
    if args.data:
        cfg["paths"]["raw_data"] = args.data
    if args.output:
        cfg["paths"]["output_dir"] = args.output
    try:
        config_path = save_config(cfg, cfg["paths"]["config_file"])
        LOGGER.info("Configuration saved to %s", config_path)
    except OSError as exc:
        LOGGER.warning("Could not save configuration: %s", exc)

    output_root = resolve_path(cfg["paths"]["output_dir"])
    dirs = prepare_output_dirs(output_root)
    sections, failures = run_all(cfg, dirs)
    report_path = write_analysis_summary(os.path.join(dirs["reports"], "analysis_summary.txt"),
                                         sections)
    LOGGER.info("Analysis summary written to %s", report_path)
    LOGGER.info("Finished with %d failed stage(s)", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
