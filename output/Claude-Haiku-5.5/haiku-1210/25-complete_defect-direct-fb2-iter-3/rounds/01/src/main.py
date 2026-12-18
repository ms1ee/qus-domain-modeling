"""Command-line entry point that runs the complete project pipeline.

Usage:
    python src/main.py [--base-dir DIR] [--config FILE] [--skip-spatial]
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

from data_processing import DataProcessor
from model_evaluation import (compare_isolation_effect,
                              compare_latent_infectiousness,
                              evaluate_spatial_isolation,
                              run_sensitivity_analysis,
                              summarize_epidemic,
                              write_model_comparison)
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import (estimate_seir, estimate_sir,
                                  write_parameter_estimation)
from project_config import (build_paths, ensure_output_dirs, load_config,
                            save_config)
from report import write_analysis_summary
from validation import check_result_consistency
from visualization import (plot_data_fit, plot_isolation_comparison,
                           plot_seir, plot_si, plot_sir,
                           plot_spatial_frame, plot_spatial_timeseries)

logger = logging.getLogger("epidemic")


def _log_issues(label, issues):
    for issue in issues:
        logger.warning("%s result check: %s", label, issue)


def write_seir_summary(result, population, path):
    """Write key SEIR outcomes to a text file."""
    summary = summarize_epidemic(result, population)
    lines = [
        "SEIR model summary",
        f"Population N = {population}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious = {summary['peak_infectious']:.4f} "
        f"on day {summary['peak_day']}",
        f"Final size (N - S_end) = {summary['final_size']:.4f}",
        f"Final S = {result['S'][-1]:.4f}, E = {result['E'][-1]:.4f}, "
        f"I = {result['I'][-1]:.4f}, R = {result['R'][-1]:.4f}",
    ]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_classic_models(cfg, paths):
    """Run and plot the SI, SIR and SEIR models."""
    si_model = SIModel(cfg["si"])
    si_result = si_model.run_simulation()
    _log_issues("SI", check_result_consistency(si_result, si_model.N,
                                               ["S", "I"]))
    plot_si(si_result, paths["images"] / "SI_model_result.png")

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    _log_issues("SIR", check_result_consistency(sir_result, sir_model.N,
                                                ["S", "I", "R"]))
    plot_sir(sir_result, sir_model.basic_reproduction_number(),
             paths["images"] / "SIR_model_result.png")
    logger.info("SIR basic reproduction number R0 = %.3f",
                sir_model.basic_reproduction_number())

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    _log_issues("SEIR", check_result_consistency(
        seir_result, seir_model.N, ["S", "E", "I", "R"]))
    plot_seir(seir_result, paths["images"] / "SEIR_model_result.png")
    write_seir_summary(seir_result, seir_model.N,
                       paths["data"] / "seir_summary.txt")
    return {"SI": si_result, "SIR": sir_result, "SEIR": seir_result}


def run_data_modeling(cfg, paths):
    """Load real data, derive compartments, estimate parameters and compare."""
    processor = DataProcessor()
    if not processor.load_raw_data(paths["raw_data"]):
        logger.warning("real data unavailable; data modelling skipped")
        return None
    population = cfg["data"]["population"]
    daily = processor.compute_daily_compartments(
        population=population, latent_days=cfg["data"]["latent_days"])
    processor.save_processed(daily, paths["data"])

    i_obs = daily["I"].to_numpy(dtype=float)
    r_obs = daily["R"].to_numpy(dtype=float)
    e_obs = daily["E"].to_numpy(dtype=float)
    sir_fit = estimate_sir(i_obs, r_obs, population)
    seir_fit = estimate_seir(i_obs, r_obs, e_obs, population)
    write_parameter_estimation({"SIR": sir_fit, "SEIR": seir_fit},
                               paths["results"] / "parameter_estimation.txt")

    persistence = np.concatenate([[i_obs[0]], i_obs[:-1]])
    predictions = {"SIR": sir_fit["fit"]["I"],
                   "SEIR": seir_fit["fit"]["I"],
                   "Persistence": persistence}
    comparison = write_model_comparison(i_obs, predictions,
                                        paths["results"] / "model_comparison.txt")
    plot_data_fit(i_obs, predictions, paths["images"] / "data_fit.png")
    return {"observed": daily, "sir": sir_fit, "seir": seir_fit,
            "comparison": comparison, "issues": list(processor.issues)}


def run_isolation(cfg, paths):
    """Run the isolation SEIR model and plot the with/without comparison."""
    model = IsolationSEIRModel(cfg["isolation"])
    model.solve_ode()
    comparison = compare_isolation_effect(cfg["isolation"])
    plot_isolation_comparison(comparison,
                              paths["images"] / "isolation_comparison.png")
    return comparison


def run_spatial(cfg, paths):
    """Run the spatial Brownian simulation, frames and time series."""
    sp_cfg = cfg["spatial"]
    grid = sp_cfg["grid_size"]
    interval = max(1, int(sp_cfg["frame_interval"]))
    frame_days = list(range(0, int(sp_cfg["days"]) + 1, interval))
    model = SpatialBrownianModel(sp_cfg)
    run = model.run_simulation(snapshot_days=frame_days)
    for day in sorted(run["snapshots"]):
        plot_spatial_frame(run["snapshots"][day], grid,
                           paths["spatial_frames"] / f"frame_{day}.png")
    plot_spatial_timeseries(run,
                            paths["images"] / "spatial_brownian_timeseries.png")
    _log_issues("spatial", check_result_consistency(
        run, sp_cfg["num_individuals"], ["S", "E", "I", "R"]))
    comparison = evaluate_spatial_isolation(sp_cfg)
    return {"run": run, "comparison": comparison,
            "population": sp_cfg["num_individuals"]}


def run_evaluation(cfg, paths):
    """Run sensitivity and latent-period analyses."""
    sens_cfg = cfg["sensitivity"]
    sensitivity = run_sensitivity_analysis(
        sens_cfg["base"], sens_cfg["parameters"], sens_cfg["relative_changes"],
        paths["results"] / "sensitivity_analysis.csv",
        paths["results"] / "sensitivity_analysis_summary.txt")
    latent = compare_latent_infectiousness(
        {"epidemic regime": sens_cfg["base"], "PRD default": cfg["seir"]},
        cfg["latent"]["epsilons"],
        paths["results"] / "latent_period_comparison.txt")
    return {"sensitivity": sensitivity, "latent": latent}


def build_sections(results):
    """Assemble the analysis summary sections from pipeline results."""
    sections = []
    seir = results["classic"]["SEIR"]
    sir = results["classic"]["SIR"]
    sir_r0 = float(results["sir_r0"])
    sections.append(("1. Classic model results", [
        f"SIR basic reproduction number R0 = {sir_r0:.3f}; "
        f"final size = {summarize_epidemic(sir, results['sir_N'])['final_size']:.1f}",
        f"SEIR basic reproduction number R0 = {seir['R0_basic']:.3f}; "
        f"peak infectious = {summarize_epidemic(seir, results['sir_N'])['peak_infectious']:.2f}",
    ]))

    data = results.get("data")
    fit_lines = []
    param_lines = []
    compare_lines = []
    if data is None:
        fit_lines.append("Real data unavailable; model fit assessment skipped.")
    else:
        for name in ("sir", "seir"):
            fit = data[name]
            fit_lines.append(
                f"{name.upper()} fit to active infections: MSE = "
                f"{fit['metrics']['I']['MSE']:.4g}, MAE = "
                f"{fit['metrics']['I']['MAE']:.4g}")
            param_lines.append(f"{name.upper()} parameters: " + ", ".join(
                f"{n} = {v:.4g}" for n, v in zip(fit["names"], fit["values"]))
                + f"; R0 = {fit['R0']:.3f}")
        for name, metrics in data["comparison"].items():
            compare_lines.append(f"{name}: MSE = {metrics['MSE']:.4g}, "
                                 f"MAE = {metrics['MAE']:.4g}")
        best = min(data["comparison"],
                   key=lambda n: data["comparison"][n]["MSE"])
        compare_lines.append(f"Best prediction accuracy (lowest MSE): {best}")
        compare_lines.extend(f"Data processing note: {x}" for x in data["issues"])
    sections.append(("2. Model fit assessment", fit_lines))
    sections.append(("3. Parameter estimation", param_lines))
    sections.append(("4. Prediction accuracy", compare_lines))

    sens = results["evaluation"]["sensitivity"]
    top = sens[sens["parameter"] == "beta"]
    sections.append(("5. Sensitivity analysis", [
        f"Parameters varied: {', '.join(sorted(set(sens['parameter'])))}",
        f"Rows written: {len(sens)} (see results/sensitivity_analysis.csv)",
        f"Largest final-size change for beta: "
        f"{top['final_size_change_pct'].abs().max():.2f}%"
        if not top.empty else "beta not varied",
    ]))

    iso = results["isolation"]["metrics"]
    spatial = results["spatial"]["comparison"]
    sections.append(("6. Isolation and spatial analysis", [
        f"Isolation model peak infectious: with = "
        f"{iso['with']['peak_infectious']:.2f}, without = "
        f"{iso['without']['peak_infectious']:.2f}",
        f"Isolation model ever infected: with = "
        f"{iso['with']['ever_infected']:.2f}, without = "
        f"{iso['without']['ever_infected']:.2f}",
        f"Spatial peak reduction from isolation: "
        f"{spatial['peak_reduction_pct']:.2f}%",
        f"Spatial final-size reduction from isolation: "
        f"{spatial['final_size_reduction_pct']:.2f}%",
    ]))

    latent = results["evaluation"]["latent"]
    lat_lines = [f"Latent infectiousness rows: {len(latent)}"]
    sections.append(("7. Latent period comparison", lat_lines))

    conclusions = []
    if data is not None:
        conclusions.append("Models were compared on observed active infections; "
                           "see the prediction accuracy section.")
    conclusions.append("Isolation of exposed and infectious individuals reduces "
                       "transmission when isolation rates are positive.")
    conclusions.append("Results depend on parameter choices stated in the PRD; "
                       "the PRD default beta gives R0 < 1 for SIR and SEIR.")
    sections.append(("8. Conclusions", conclusions))
    return sections


def main(argv=None):
    """Run the full pipeline; returns a process exit code."""
    parser = argparse.ArgumentParser(
        description="Markov chain and Brownian motion epidemic modelling.")
    parser.add_argument("--base-dir", default=None,
                        help="project root (defaults to the parent of src/)")
    parser.add_argument("--config", default=None,
                        help="optional JSON configuration file")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulation")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    paths = build_paths(args.base_dir)
    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as exc:
        logger.error("configuration error: %s", exc)
        return 1
    ensure_output_dirs(paths)
    save_config(cfg, paths["output"] / "config_used.json")

    try:
        classic = run_classic_models(cfg, paths)
        data = run_data_modeling(cfg, paths)
        isolation = run_isolation(cfg, paths)
        spatial = None
        if not args.skip_spatial:
            spatial = run_spatial(cfg, paths)
        evaluation = run_evaluation(cfg, paths)
    except (ValueError, RuntimeError, OSError) as exc:
        logger.error("pipeline failed: %s", exc)
        return 1

    results = {
        "classic": classic,
        "sir_r0": cfg["sir"]["beta"] / cfg["sir"]["gamma"],
        "sir_N": cfg["seir"]["N"],
        "data": data,
        "isolation": isolation,
        "spatial": spatial or {"comparison": {"peak_reduction_pct": float("nan"),
                                              "final_size_reduction_pct": float("nan")}},
        "evaluation": evaluation,
    }
    write_analysis_summary(paths["reports"] / "analysis_summary.txt",
                           build_sections(results))
    logger.info("pipeline complete; outputs written to %s", paths["output"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
