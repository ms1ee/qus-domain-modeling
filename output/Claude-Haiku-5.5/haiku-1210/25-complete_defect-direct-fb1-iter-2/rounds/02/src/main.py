"""Main entry point: runs every module and writes all deliverables.

Usage (from the project root):
    python src/main.py [--config path/to/model_config.json]
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np

# Make the sibling packages importable when run as a script.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as cfg_mod  # noqa: E402
import data_processing  # noqa: E402
import model_evaluation as evaluation  # noqa: E402
import parameter_estimation as pe  # noqa: E402
import visualization as viz  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402

logger = logging.getLogger("main")


def _safe(name, func, *args, **kwargs):
    """Run one pipeline stage; log and continue on failure."""
    try:
        logger.info("=== %s ===", name)
        return func(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - keep the pipeline going
        logger.exception("stage '%s' failed: %s", name, exc)
        return None


# ----------------------------------------------------------------------
# Stage 1: classic models
# ----------------------------------------------------------------------
def run_classic_models(cfg):
    si_model = SIModel(cfg["si"])
    si_res = si_model.run_simulation()
    viz.plot_si(si_res, cfg_mod.IMAGE_DIR / "SI_model_result.png")

    sir_model = SIRModel(cfg["sir"])
    sir_res = sir_model.run_simulation()
    viz.plot_sir(sir_res, cfg_mod.IMAGE_DIR / "SIR_model_result.png",
                 title=f"SIR model (R0 = {sir_model.basic_reproduction_number():.2f})")

    seir_model = SEIRModel(cfg["seir"])
    seir_res = seir_model.run_simulation()
    viz.plot_seir(seir_res, cfg_mod.IMAGE_DIR / "SEIR_model_result.png")
    _write_seir_summary(seir_model, seir_res, cfg_mod.PROCESSED_DIR / "seir_summary.txt")
    return {"SI": si_res, "SIR": sir_res, "SEIR": seir_res,
            "sir_R0": sir_model.basic_reproduction_number(),
            "seir_model": seir_model}


def _write_seir_summary(model, res, path):
    peak_idx = int(np.argmax(res["I"]))
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"N = {model.N}",
        f"beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}",
        f"basic reproduction number R0 = {res['R0_basic']:.4f}",
        f"peak infectious = {res['I'][peak_idx]:.2f} on day {peak_idx}",
        f"final recovered = {res['R'][-1]:.2f}",
        f"final susceptible = {res['S'][-1]:.2f}",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


# ----------------------------------------------------------------------
# Stage 2: real data
# ----------------------------------------------------------------------
def run_data_pipeline(cfg):
    dp = data_processing.DataProcessor()
    if not dp.load_raw_data(cfg_mod.RAW_DATA_FILE):
        logger.error("raw data could not be loaded from %s", cfg_mod.RAW_DATA_FILE)
        return None
    n_pop = float(cfg["population"])
    dp.compute_compartments(population=n_pop, latent_days=cfg["latent_days"])
    dp.save_processed(cfg_mod.PROCESSED_DIR)

    s_obs = dp.get_series("S")
    e_obs = dp.get_series("E")
    i_obs = dp.get_series("I")
    r_obs = dp.get_series("R")

    sir_fit = pe.estimate_sir(i_obs, r_obs, n_pop)
    seir_fit = pe.estimate_seir(e_obs, i_obs, r_obs, n_pop)
    pe.write_estimation_report([sir_fit, seir_fit],
                               cfg_mod.RESULT_DIR / "parameter_estimation.txt")

    # In-sample accuracy (fit over the whole series).
    observed = {"E": e_obs, "I": i_obs, "R": r_obs}
    in_sample = evaluation.compare_predictions(observed, {
        "SIR": {"I": sir_fit["fitted"]["I"], "R": sir_fit["fitted"]["R"]},
        "SEIR": {"E": seir_fit["fitted"]["E"], "I": seir_fit["fitted"]["I"],
                 "R": seir_fit["fitted"]["R"]},
    })

    # Hold-out accuracy: fit on the first part, predict the remainder.
    n_total = len(i_obs)
    n_train = max(5, int(n_total * float(cfg["estimation_holdout_fraction"])))
    holdout_index = slice(n_train, None)
    sir_train = pe.estimate_sir(i_obs[:n_train], r_obs[:n_train], n_pop)
    seir_train = pe.estimate_seir(e_obs[:n_train], i_obs[:n_train],
                                  r_obs[:n_train], n_pop)
    sir_pred = pe.predict_sir(
        sir_train["parameters"]["beta"], sir_train["parameters"]["gamma"],
        n_pop, pe.sir_initial_state(i_obs, r_obs, n_pop), n_total)
    seir_pred = pe.predict_seir(
        seir_train["parameters"]["beta"], seir_train["parameters"]["sigma"],
        seir_train["parameters"]["gamma"], n_pop,
        pe.seir_initial_state(e_obs, i_obs, r_obs, n_pop), n_total)
    holdout = evaluation.compare_predictions(observed, {
        "SIR": {"I": sir_pred["I"], "R": sir_pred["R"]},
        "SEIR": {"E": seir_pred["E"], "I": seir_pred["I"], "R": seir_pred["R"]},
    }, index=holdout_index)

    return {"sir_fit": sir_fit, "seir_fit": seir_fit,
            "in_sample": in_sample, "holdout": holdout,
            "n_train": n_train, "n_total": n_total,
            "s_obs": s_obs}


# ----------------------------------------------------------------------
# Stage 3: isolation model
# ----------------------------------------------------------------------
def _states_dict(model):
    out = {"time": np.asarray(model.time)}
    for name in ("S", "E", "I", "Sq", "Eq", "H", "R"):
        out[name] = np.asarray(getattr(model, name))
    return out


def run_isolation(cfg):
    iso_cfg = dict(cfg["isolation"])
    no_iso_cfg = dict(iso_cfg)
    no_iso_cfg["q"] = 0.0
    no_iso_cfg["alpha"] = 0.0

    baseline_model = IsolationSEIRModel(no_iso_cfg)
    baseline_model.solve_ode()
    isolated_model = IsolationSEIRModel(iso_cfg)
    isolated_model.solve_ode()

    baseline = _states_dict(baseline_model)
    isolated = _states_dict(isolated_model)
    viz.plot_isolation_comparison(baseline, isolated,
                                  cfg_mod.IMAGE_DIR / "isolation_comparison.png")
    return {"baseline": baseline, "isolated": isolated}


# ----------------------------------------------------------------------
# Stage 4: spatial Brownian model
# ----------------------------------------------------------------------
def _run_spatial_once(cfg, overrides=None, on_step=None):
    spatial_cfg = dict(cfg["spatial"])
    spatial_cfg.update(overrides or {})
    np.random.seed(int(cfg["spatial"]["random_seed"]))
    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation(on_step=on_step)
    return result


def run_spatial(cfg):
    interval = max(1, int(cfg["spatial"].get("frame_interval", 1)))

    def save_frame(model, index):
        if index % interval == 0:
            viz.save_spatial_frame(
                model.individuals, index,
                cfg_mod.FRAME_DIR / f"frame_{index}.png", model.grid_size)

    main_result = _run_spatial_once(cfg, on_step=save_frame)
    viz.plot_spatial_timeseries(main_result,
                                cfg_mod.IMAGE_DIR / "spatial_brownian_timeseries.png")

    spatial = cfg["spatial"]
    strategies = {
        "no_isolation": {"v1": 0.0, "v2": 0.0},
        "exposed_isolation_only": {"v1": spatial["v1"], "v2": 0.0},
        "infectious_isolation_only": {"v1": 0.0, "v2": spatial["v2"]},
        "full_isolation": {"v1": spatial["v1"], "v2": spatial["v2"]},
    }
    rows = []
    for name, overrides in strategies.items():
        res = _run_spatial_once(cfg, overrides=overrides)
        peak_idx = int(np.argmax(res["I"]))
        total = int(spatial["num_individuals"])
        rows.append({
            "strategy": name,
            "peak_infectious": int(res["I"][peak_idx]),
            "peak_day": float(res["time"][peak_idx]),
            "final_recovered": int(res["R"][-1]),
            "final_attack_rate": (total - int(res["S"][-1])) / total,
        })
    return {"main": main_result, "strategies": rows}


def write_spatial_strategies(rows, path):
    lines = ["Isolation strategy comparison (spatial model)", "=" * 60]
    lines.append(f"{'strategy':<28}{'peak_I':>8}{'peak_day':>10}"
                 f"{'final_R':>10}{'attack':>10}")
    for row in rows:
        lines.append(
            f"{row['strategy']:<28}{row['peak_infectious']:>8d}"
            f"{row['peak_day']:>10.1f}{row['final_recovered']:>10d}"
            f"{row['final_attack_rate']:>10.3f}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


# ----------------------------------------------------------------------
# Stage 5: evaluation
# ----------------------------------------------------------------------
def run_evaluation(cfg, classic, data, isolation):
    levels = cfg["sensitivity_levels"]
    change = float(cfg["sensitivity_change"])
    sens = evaluation.sensitivity_analysis(cfg["sir"], cfg["seir"], levels)
    sens.to_csv(cfg_mod.RESULT_DIR / "sensitivity_analysis.csv",
                index=False, float_format="%.6g")
    elasticities = evaluation.sensitivity_elasticities(sens, change)
    evaluation.write_sensitivity_summary(
        cfg_mod.RESULT_DIR / "sensitivity_analysis_summary.txt", sens, elasticities)

    seir_params = dict(cfg["seir"])
    if data is not None:
        seir_params.update(data["seir_fit"]["parameters"])
    seir_params.setdefault("N", cfg["population"])
    latent = evaluation.latent_period_comparison(
        n_pop=float(seir_params["N"]), beta=float(seir_params["beta"]),
        sigma=float(seir_params["sigma"]), gamma=float(seir_params["gamma"]),
        e0=float(cfg["seir"]["E0"]), i0=float(cfg["seir"]["I0"]),
        r0=float(cfg["seir"]["R0"]), days=int(cfg["seir"]["days"]))
    evaluation.write_latent_comparison(
        cfg_mod.RESULT_DIR / "latent_period_comparison.txt", latent,
        {"beta": seir_params["beta"], "sigma": seir_params["sigma"],
         "gamma": seir_params["gamma"], "N": seir_params["N"]})

    comparison_sections = []
    if data is not None:
        in_best = evaluation.best_model_by_mse(data["in_sample"])
        ho_best = evaluation.best_model_by_mse(data["holdout"])
        comparison_sections.append((
            "In-sample accuracy (fit on all observations)",
            data["in_sample"],
            f"lowest mean MSE: {in_best[0]}" if in_best else ""))
        comparison_sections.append((
            f"Hold-out accuracy (fit on first {data['n_train']} days, "
            f"predict the rest)",
            data["holdout"],
            f"lowest mean MSE: {ho_best[0]}" if ho_best else ""))
    evaluation.write_model_comparison(
        cfg_mod.RESULT_DIR / "model_comparison.txt", comparison_sections)
    return {"sensitivity": sens, "elasticities": elasticities, "latent": latent}


# ----------------------------------------------------------------------
# Stage 6: report
# ----------------------------------------------------------------------
def write_analysis_report(path, classic, data, isolation, spatial, evaluation_out):
    lines = ["Analysis summary", "=" * 60, ""]

    lines.append("1. Model fit assessment (classic models)")
    if classic:
        si = classic["SI"]
        lines.append(f"  SI: final infectious = {si['I'][-1]:.1f} of "
                     f"{si['S'][0] + si['I'][0]:.0f}")
        sir = classic["SIR"]
        lines.append(f"  SIR: R0 = {classic['sir_R0']:.2f}, peak infectious = "
                     f"{sir['I'].max():.1f}, final recovered = {sir['R'][-1]:.1f}")
        seir = classic["SEIR"]
        lines.append(f"  SEIR: R0 = {seir['R0_basic']:.2f}, peak infectious = "
                     f"{seir['I'].max():.1f}")
    else:
        lines.append("  classic models not available")
    lines.append("")

    lines.append("2. Parameter estimation results")
    if data:
        for fit in (data["sir_fit"], data["seir_fit"]):
            params = ", ".join(f"{k}={v:.5g}" for k, v in fit["parameters"].items())
            lines.append(f"  {fit['model']}: {params}; R0 = {fit['R0']:.3f}; "
                         f"RMSE I = {fit['rmse_I']:.1f}, RMSE R = {fit['rmse_R']:.1f}")
    else:
        lines.append("  real data unavailable; estimation skipped")
    lines.append("")

    lines.append("3. Prediction accuracy")
    if data:
        lines.append("  In-sample:")
        lines.append(_indent(data["in_sample"].to_string(index=False, float_format="%.3f")))
        lines.append("  Hold-out:")
        lines.append(_indent(data["holdout"].to_string(index=False, float_format="%.3f")))
    else:
        lines.append("  not available")
    lines.append("")

    lines.append("4. Sensitivity analysis")
    if evaluation_out:
        el = evaluation_out["elasticities"]
        if not el.empty:
            for _, row in el.iterrows():
                lines.append(f"  {row['model']} {row['parameter']} -> "
                             f"{row['metric']}: elasticity {row['elasticity']:.3f}")
    lines.append("")

    lines.append("5. Isolation effectiveness (seven-state model)")
    if isolation:
        base, iso = isolation["baseline"], isolation["isolated"]
        base_peak, iso_peak = float(base["I"].max()), float(iso["I"].max())
        reduction = 100.0 * (1.0 - iso_peak / base_peak) if base_peak > 0 else 0.0
        lines.append(f"  peak infectious without isolation = {base_peak:.2f}")
        lines.append(f"  peak infectious with isolation    = {iso_peak:.2f} "
                     f"(reduction {reduction:.2f}%)")
    lines.append("")

    lines.append("6. Spatial Brownian-motion isolation strategies")
    if spatial:
        for row in spatial["strategies"]:
            lines.append(f"  {row['strategy']}: peak infectious {row['peak_infectious']}, "
                         f"attack rate {row['final_attack_rate']:.3f}")
    lines.append("")

    lines.append("7. Model comparison conclusions")
    if data:
        ho = evaluation.best_model_by_mse(data["holdout"])
        if ho:
            lines.append(f"  On hold-out data the model with the lowest mean MSE is {ho[0]}.")
    lines.append("  Latent-period infectiousness results: see results/latent_period_comparison.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def _indent(text):
    return "\n".join("    " + line for line in text.splitlines())


# ----------------------------------------------------------------------
def main(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain / Brownian "
                                     "motion infectious disease modelling")
    parser.add_argument("--config", default=str(cfg_mod.CONFIG_FILE),
                        help="path to the JSON configuration file")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg_mod.ensure_output_dirs()
    cfg = cfg_mod.load_config(args.config)
    np.random.seed(int(cfg["random_seed"]))

    classic = _safe("classic models", run_classic_models, cfg)
    data = _safe("data pipeline", run_data_pipeline, cfg)
    isolation = _safe("isolation model", run_isolation, cfg)
    spatial = _safe("spatial model", run_spatial, cfg)
    evaluation_out = _safe("evaluation", run_evaluation, cfg, classic, data, isolation)
    if spatial is not None:
        _safe("spatial strategies", write_spatial_strategies, spatial["strategies"],
              cfg_mod.RESULT_DIR / "spatial_isolation_strategies.txt")
    _safe("analysis report", write_analysis_report,
          cfg_mod.REPORT_DIR / "analysis_summary.txt",
          classic, data, isolation, spatial, evaluation_out)
    logger.info("pipeline finished; outputs under %s", cfg_mod.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
