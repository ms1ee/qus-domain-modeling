"""Main entry point: runs all models, data analysis and reports.

Usage:
    python src/main.py [--config params.json] [--output output_dir]

Every stage is isolated: a failure in one stage is logged and the remaining
stages still run, so the program does not crash on bad inputs.
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

from config import (
    RAW_DATA_FILE,
    build_output_paths,
    load_parameters,
    save_parameters,
)
from data_processing import DataProcessor
from evaluation import (
    compare_models,
    latent_period_comparison,
    run_sensitivity_analysis,
    summarize_seir,
    summarize_spatial,
    write_latent_period_comparison,
    write_lines,
    write_model_comparison,
    write_sensitivity_outputs,
    write_text_report,
)
from models.isolation_seir_model import COMPARTMENTS, IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import estimate_seir, estimate_sir, write_estimation_report
from validation import check_dataframe_integrity, check_result_consistency
from visualization import (
    plot_fit_to_data,
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("epidemic")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian motion epidemic models")
    parser.add_argument("--config", default=None, help="JSON parameter file (optional)")
    parser.add_argument("--output", default=None, help="output root directory (default: ./output)")
    return parser.parse_args(argv)


def _safe(label, func, *args):
    """Run a stage; log any exception and return None instead of crashing."""
    try:
        return func(*args)
    except Exception:  # keep the remaining stages running
        logger.exception("Stage '%s' failed; continuing with the next stage.", label)
        return None


def run_classic_models(params, paths):
    """SI, SIR and SEIR simulations with figures and the SEIR summary."""
    images = paths["images"]
    results = {}

    si_result = SIModel(params["si"]).run_simulation()
    problems = check_result_consistency(si_result, ["S", "I"], total=params["si"]["N"])
    logger.info("SI model: final I=%.1f (%d consistency issues)", si_result["I"][-1], len(problems))
    plot_si_result(si_result, images / "SI_model_result.png")
    results["SI"] = si_result

    try:
        sir_model = SIRModel(params["sir"])
        sir_result = sir_model.run_simulation()
        check_result_consistency(sir_result, ["S", "I", "R"], total=params["sir"]["N"])
        logger.info("SIR model: R0=%.3f, peak I=%.1f",
                    sir_model.basic_reproduction_number, float(np.max(sir_result["I"])))
        plot_sir_result(sir_result, images / "SIR_model_result.png")
        results["SIR"] = sir_result
    except ValueError as exc:
        logger.error("Invalid SIR parameters: %s", exc)

    seir_result = SEIRModel(params["seir"]).run_simulation()
    check_result_consistency(seir_result, ["S", "E", "I", "R"], total=params["seir"]["N"])
    plot_seir_result(seir_result, images / "SEIR_model_result.png")
    summary = summarize_seir(seir_result)
    write_lines(paths["data"] / "seir_summary.txt", [
        "SEIR model summary",
        "=" * 18,
        f"R0 (beta*r/gamma): {summary['R0_basic']:.4f}",
        f"Peak infectious  : {summary['peak_I']:.2f} on day {summary['peak_day']}",
        f"Final recovered  : {summary['final_R']:.2f}",
        f"Total infected   : {summary['total_infected']:.2f}",
    ])
    results["SEIR"] = seir_result
    results["SEIR_summary"] = summary
    return results


def run_real_data_stage(params, paths):
    """Load real data, derive S/E/I/R, estimate parameters and compare models."""
    data_cfg = params["data"]
    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        logger.warning("Real data unavailable at %s; data-driven stages skipped.", RAW_DATA_FILE)
        return None

    issues = check_dataframe_integrity(processor.raw_data)
    for issue in issues:
        logger.warning("Data integrity issue: %s", issue)

    daily = processor.compute_daily_compartments(data_cfg["population"], data_cfg["latent_days"])
    processor.save_processed(paths["data"])

    i_obs = daily["I"].to_numpy(dtype=float)
    r_obs = daily["R"].to_numpy(dtype=float)
    e_obs = daily["E"].to_numpy(dtype=float)
    n_pop = float(data_cfg["population"])
    n_points = i_obs.size

    sir_est = estimate_sir(i_obs, r_obs, n_pop)
    seir_est = estimate_seir(i_obs, r_obs, n_pop, E0=e_obs[0])
    write_estimation_report(sir_est, seir_est, paths["results"] / "parameter_estimation.txt",
                            n_points)

    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    predictions = {}
    if sir_est["success"] and n_points >= 2:
        sir_pred = SIRModel({
            "N": n_pop, "beta": sir_est["beta"], "gamma": sir_est["gamma"],
            "I0": i0, "R0": r0, "days": n_points - 1, "dt": 1.0,
        }).run_simulation()
        predictions["SIR"] = sir_pred["I"]
    if seir_est["success"] and n_points >= 2:
        seir_pred = SEIRModel({
            "N": n_pop, "beta": seir_est["beta_eff"], "r": 1.0,
            "sigma": seir_est["sigma"], "gamma": seir_est["gamma"],
            "E0": float(e_obs[0]), "I0": i0, "R0": r0,
            "days": n_points - 1, "dt": 1.0,
        }).run_simulation()
        predictions["SEIR"] = seir_pred["I"]

    comparison = compare_models(i_obs, predictions)
    write_model_comparison(comparison, paths["results"] / "model_comparison.txt")
    plot_fit_to_data(i_obs, predictions, paths["images"] / "real_data_fit.png",
                     title="Hubei data: observed vs model-predicted active infections")
    return {"sir": sir_est, "seir": seir_est, "comparison": comparison, "n_points": n_points}


def run_isolation_stage(params, paths):
    """Seven-compartment isolation SEIR model with and without isolation."""
    iso_cfg = params["isolation"]
    model = IsolationSEIRModel(iso_cfg)
    model.solve_ode()
    after = model.get_results()
    check_result_consistency(after, list(COMPARTMENTS), total=iso_cfg["N"])

    no_iso = IsolationSEIRModel(dict(iso_cfg, q=0.0, lambda_val=0.0, alpha=0.0))
    no_iso.solve_ode()
    before = no_iso.get_results()

    plot_isolation_comparison(before, after, paths["images"] / "isolation_comparison.png",
                              iso_cfg["N"])
    peak_before = float(np.max(before["I"]))
    peak_after = float(np.max(after["I"]))
    reduction = 100.0 * (peak_before - peak_after) / max(peak_before, 1e-12)
    logger.info("Isolation: peak I %.1f -> %.1f (%.2f%% reduction)",
                peak_before, peak_after, reduction)
    return {"before": before, "after": after, "peak_before": peak_before,
            "peak_after": peak_after, "reduction_pct": reduction}


def run_spatial_stage(params, paths):
    """Spatial Brownian model under three isolation strategies."""
    base = dict(params["spatial"])
    main_result = SpatialBrownianModel(base).run_simulation()
    check_result_consistency(main_result, ["S", "E", "I", "R"], total=base["num_individuals"])

    no_iso = SpatialBrownianModel(dict(base, v1=0.0, v2=0.0)).run_simulation()
    strong = SpatialBrownianModel(dict(base, v1=1.0, v2=1.0)).run_simulation()

    plot_spatial_timeseries(main_result, paths["images"] / "spatial_brownian_timeseries.png",
                            baseline=no_iso)
    frames = save_spatial_frames(main_result["snapshots"], base["grid_size"], paths["frames"])
    logger.info("Spatial animation frames written: %d", len(frames))

    summaries = {
        "default strategy (v1=%.3f, v2=%.3f)" % (base["v1"], base["v2"]): summarize_spatial(main_result),
        "no isolation (v1=0, v2=0)": summarize_spatial(no_iso),
        "strong isolation (v1=1, v2=1)": summarize_spatial(strong),
    }
    lines = []
    for name, summ in summaries.items():
        lines.append(f"{name}:")
        lines.append(f"  peak infectious     : {summ['peak_I']:.1f} (day {summ['peak_day']})")
        lines.append(f"  total ever infected : {summ['total_infected']:.1f}")
        lines.append(f"  peak isolated       : {summ['peak_isolated']:.1f}")
    return {"summaries": summaries, "lines": lines,
            "frames": len(frames), "main": main_result}


def run_evaluation_stage(params, paths):
    """Sensitivity analysis and latent-period infectiousness comparison."""
    analysis = params["analysis"]
    seir_cfg = params["seir"]
    df, elasticities = run_sensitivity_analysis(
        seir_cfg, analysis["sensitivity_parameters"], analysis["sensitivity_factors"])
    write_sensitivity_outputs(df, elasticities, paths["results"] / "sensitivity_analysis.csv",
                              paths["results"] / "sensitivity_analysis_summary.txt")

    latent = latent_period_comparison(seir_cfg, analysis["latent_levels"])
    write_latent_period_comparison(latent, paths["results"] / "latent_period_comparison.txt")
    return {"elasticities": elasticities, "latent": latent}


def write_analysis_report(paths, classic, real, iso, spatial, evaluation):
    """Assemble the brief analysis report at output/reports/analysis_summary.txt."""
    sections = []

    fit_lines = []
    if classic:
        if "SIR" in classic:
            summary = classic["SIR"]
            fit_lines.append(f"SIR: final recovered {summary['R'][-1]:.1f} of "
                             f"{summary['S'][0] + summary['I'][0] + summary['R'][0]:.0f}")
        if "SEIR_summary" in classic:
            s = classic["SEIR_summary"]
            fit_lines.append(f"SEIR: R0={s['R0_basic']:.3f}, peak I={s['peak_I']:.1f} "
                             f"on day {s['peak_day']}")
    if real:
        fit_lines.append(f"Real data (Hubei, {real['n_points']} days): SIR R^2(I)="
                         f"{real['sir']['r2_I']:.4f}, SEIR R^2(I)={real['seir']['r2_I']:.4f}")
    sections.append(("1. Model fit assessment", fit_lines))

    est_lines = []
    if real:
        sir_e, seir_e = real["sir"], real["seir"]
        est_lines.append(f"SIR: beta={sir_e['beta']:.6f}, gamma={sir_e['gamma']:.6f}, "
                         f"R0={sir_e['R0']:.4f}")
        est_lines.append(f"SEIR: beta*r={seir_e['beta_eff']:.6f}, sigma={seir_e['sigma']:.6f}, "
                         f"gamma={seir_e['gamma']:.6f}, R0={seir_e['R0']:.4f}")
    sections.append(("2. Parameter estimation results", est_lines))

    acc_lines = []
    if real:
        acc_lines = real["comparison"].to_string(index=False).splitlines()
    sections.append(("3. Prediction accuracy analysis", acc_lines))

    sens_lines = []
    if evaluation:
        for name, value in evaluation["elasticities"].items():
            sens_lines.append(f"elasticity of peak I wrt {name}: {value:+.4f}")
    sections.append(("4. Sensitivity analysis results", sens_lines))

    comp_lines = []
    if iso:
        comp_lines.append(f"Isolation: peak infectious reduced from {iso['peak_before']:.1f} "
                          f"to {iso['peak_after']:.1f} ({iso['reduction_pct']:.2f}%)")
    if spatial:
        comp_lines.extend(spatial["lines"])
    if evaluation:
        comp_lines.append("Latent-period infectiousness comparison:")
        comp_lines.extend(evaluation["latent"].to_string(index=False).splitlines())
    if real:
        best = real["comparison"].dropna(subset=["MSE"])
        if not best.empty:
            comp_lines.append(f"Best predictive model on real data: {best.iloc[0]['model']}")
    sections.append(("5. Model comparison conclusions", comp_lines))

    write_text_report(paths["reports"] / "analysis_summary.txt",
                      "Analysis summary: infectious disease models", sections)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    params = load_parameters(args.config)
    paths = build_output_paths(args.output)
    save_parameters(params, paths["config"] / "model_parameters.json")

    classic = _safe("classic models", run_classic_models, params, paths)
    real = _safe("real data", run_real_data_stage, params, paths)
    iso = _safe("isolation model", run_isolation_stage, params, paths)
    spatial = _safe("spatial model", run_spatial_stage, params, paths)
    evaluation = _safe("evaluation", run_evaluation_stage, params, paths)
    _safe("analysis report", write_analysis_report, paths, classic, real, iso, spatial,
          evaluation)

    logger.info("All stages finished. Outputs written to %s", paths["root"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
