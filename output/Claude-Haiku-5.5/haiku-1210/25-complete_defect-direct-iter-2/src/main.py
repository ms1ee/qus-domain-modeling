"""Main program entry point.

Runs the SI, SIR and SEIR models, the Hubei data pipeline (preprocessing,
parameter estimation, prediction comparison, sensitivity analysis and the
latent-period study), the isolation SEIR model and the spatial Brownian-motion
model, then writes all figures, data files, result files and the analysis
summary under ``output/``.

Usage:
    python src/main.py [--config config/model_config.json] [--output output]
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import numpy as np

_SRC_DIR = Path(__file__).resolve().parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import report  # noqa: E402
import settings  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_latent_infectiousness,
    evaluate_models,
    run_sensitivity,
    summarise_seir,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_outputs,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_parameter_report  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_frames,
    plot_spatial_timeseries,
)

logger = logging.getLogger("main")


def parse_args(argv=None):
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Infectious disease dynamics study")
    parser.add_argument("--config", default=str(settings.CONFIG_PATH),
                        help="JSON configuration file (created with defaults if missing)")
    parser.add_argument("--output", default=str(settings.OUTPUT_DIR),
                        help="output root directory")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    return parser.parse_args(argv)


def ensure_directories(output_root):
    """Create the output directory tree required by the PRD."""
    root = Path(output_root)
    paths = {
        "root": root,
        "images": root / "images",
        "frames": root / "images" / "spatial_spread_frames",
        "data": root / "data",
        "results": root / "results",
        "reports": root / "reports",
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return paths


def guarded(name, errors, func, *args, **kwargs):
    """Run a pipeline stage; on failure log it, record the error and return None."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # one failing stage must not stop the others
        logger.exception("%s failed", name)
        errors.append(f"{name}: {exc}")
        return None


def write_seir_summary(path, model, result):
    """Write the SEIR run summary to output/data/seir_summary.txt."""
    summary = summarise_seir(result, model.N)
    lines = [
        "SEIR model summary (PRD parameters unless configured otherwise)",
        "=" * 60,
        f"N = {model.N:,.0f}, beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}",
        f"S0 = {model.S0}, E0 = {model.E0}, I0 = {model.I0}, R0 = {model.R0}",
        f"Simulation length: {model.days} days",
        f"Basic reproduction number R0 = beta/gamma = {result['R0_basic']:.4f}",
        f"Peak infectious count = {summary['peak_I']:.4f} on day {summary['peak_day']}",
        f"Final removed count R(T) = {summary['final_R']:.4f}",
        f"Total infected (N - S(T)) = {summary['total_infected']:.4f}",
    ]
    file_path = os.fspath(path)
    with open(file_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return file_path


def run_classic_models(cfg, paths):
    """Run and plot the SI, SIR and SEIR models."""
    summary = {}
    si_model = SIModel(cfg["SI"])
    si = si_model.run_simulation()
    plot_si_result(si_model.time, si, paths["images"] / "SI_model_result.png")
    summary["SI"] = {"final_S": float(si["S"][-1]), "final_I": float(si["I"][-1]),
                     "peak_I": float(np.max(si["I"]))}

    sir_model = SIRModel(cfg["SIR"])
    sir = sir_model.run_simulation()
    r0 = sir_model.basic_reproduction_number()
    plot_sir_result(sir_model.time, sir, paths["images"] / "SIR_model_result.png", r0)
    summary["SIR"] = {"R0": r0, "peak_I": float(np.max(sir["I"])),
                      "final_R": float(sir["R"][-1])}

    seir_model = SEIRModel(cfg["SEIR"])
    seir = seir_model.run_simulation()
    plot_seir_result(seir["time"], seir, paths["images"] / "SEIR_model_result.png")
    write_seir_summary(paths["data"] / "seir_summary.txt", seir_model, seir)
    summary["SEIR"] = {**summarise_seir(seir, seir_model.N), "R0_basic": seir["R0_basic"]}
    return summary


def build_base_config(seir_cfg, arrays, fits, population, n_days):
    """SEIR configuration initialised from the data (and fitted rates when available)."""
    base = dict(seir_cfg)
    base.update({
        "N": float(population),
        "S0": float(arrays["S"][0]),
        "E0": float(arrays["E"][0]),
        "I0": float(arrays["I"][0]),
        "R0": float(arrays["R"][0]),
        "days": int(n_days),
    })
    if "SEIR" in fits:
        params = fits["SEIR"]["parameters"]
        base.update({"beta": params["beta"], "sigma": params["sigma"], "gamma": params["gamma"]})
    return base


def run_data_pipeline(cfg, paths):
    """Data preprocessing, parameter estimation, model comparison, sensitivity and latent study."""
    dcfg = cfg["DATA"]
    acfg = cfg["ANALYSIS"]
    population = float(dcfg["population"])
    raw_path = settings.PROJECT_ROOT / dcfg["raw_data"]

    processor = DataProcessor()
    if not processor.load_raw_data(str(raw_path)):
        raise RuntimeError(f"cannot load Hubei data file {raw_path}")
    issues = processor.validate_data(expected_rows=dcfg.get("expected_rows"))
    for issue in issues:
        logger.warning("data check: %s", issue)
    processor.clean_data()
    processor.compute_compartments(population, int(dcfg["latent_days"]))
    processor.save_processed_data(paths["data"])
    arrays = processor.get_arrays()
    first_date, last_date = processor.date_span()

    estimator = ParameterEstimator(population, arrays["I"], arrays["R"], arrays["E"],
                                   float(dcfg["train_fraction"]))
    fits = estimator.fit_all()
    write_parameter_report(fits, paths["results"] / "parameter_estimation.txt", population,
                           estimator.n_train, estimator.n, (first_date, last_date))

    rows = evaluate_models(fits, arrays["I"], estimator.n_train)
    write_model_comparison(rows, paths["results"] / "model_comparison.txt")

    base = build_base_config(cfg["SEIR"], arrays, fits, population, estimator.n)
    frame, elasticities = run_sensitivity(base, acfg["sensitivity_factors"])
    write_sensitivity_outputs(frame, elasticities,
                              paths["results"] / "sensitivity_analysis.csv",
                              paths["results"] / "sensitivity_analysis_summary.txt")

    latent_rows = compare_latent_infectiousness(base, float(acfg["latent_epsilon"]))
    write_latent_comparison(latent_rows, paths["results"] / "latent_period_comparison.txt")

    return {
        "n_days": estimator.n,
        "first_date": first_date,
        "last_date": last_date,
        "issues": issues,
        "fits": fits,
        "comparison_rows": rows,
        "elasticities": elasticities,
        "latent_rows": latent_rows,
    }


def _isolation_series(model):
    """Dictionary of the trajectories used in the isolation comparison chart."""
    return {"I": model.I, "E": model.E, "H": model.H}


def run_isolation(cfg, paths):
    """Run the isolation SEIR model with and without isolation measures."""
    iso_cfg = cfg["ISOLATION_SEIR"]
    after = IsolationSEIRModel(iso_cfg)
    after.solve_ode()
    before = IsolationSEIRModel(IsolationSEIRModel.no_isolation_config(iso_cfg))
    before.solve_ode()
    plot_isolation_comparison(after.time, _isolation_series(before), _isolation_series(after),
                              paths["images"] / "isolation_comparison.png")
    return {
        "peak_I_before": float(np.max(before.I)),
        "peak_I_after": float(np.max(after.I)),
        "peak_day_before": int(before.time[np.argmax(before.I)]),
        "peak_day_after": int(after.time[np.argmax(after.I)]),
        "ever_infected_before": float(before.N - before.S[-1] - before.Sq[-1]),
        "ever_infected_after": float(after.N - after.S[-1] - after.Sq[-1]),
    }


def run_spatial(cfg, paths):
    """Run the spatial Brownian-motion model and compare isolation strategies."""
    scfg = cfg["SPATIAL"]
    interval = int(cfg["ANALYSIS"]["frame_interval"])
    model = SpatialBrownianModel(scfg)
    series = model.run_simulation()
    plot_spatial_timeseries(series, paths["images"] / "spatial_brownian_timeseries.png")
    frames = plot_spatial_frames(model.history, float(scfg["grid_size"]),
                                 paths["frames"], interval)

    strategies = {
        "no isolation": (0.0, 0.0),
        "configured": (model.v1, model.v2),
        "strong isolation": (1.0, 1.0),
    }
    comparison = {}
    for label, (v1, v2) in strategies.items():
        if label == "configured":
            run = series
        else:
            variant = dict(scfg)
            variant.update({"v1": v1, "v2": v2})
            run = SpatialBrownianModel(variant).run_simulation()
        peak_idx = int(np.argmax(run["I"]))
        comparison[label] = {
            "peak_I": float(run["I"][peak_idx]),
            "peak_day": int(run["time"][peak_idx]),
            "final_R": float(run["R"][-1]),
            "ever_infected": float(model.num_individuals - run["S"][-1]),
        }
    return {"frames": len(frames), "comparison": comparison}


def build_sections(classic, data_info, isolation, spatial, errors):
    """Assemble the analysis summary sections from the stage results."""
    sections = []

    body = []
    if classic:
        body.append(f"SI: final S = {classic['SI']['final_S']:.1f}, "
                    f"final I = {classic['SI']['final_I']:.1f}, "
                    f"peak I = {classic['SI']['peak_I']:.1f}")
        body.append(f"SIR: R0 = beta/gamma = {classic['SIR']['R0']:.3f}, "
                    f"peak I = {classic['SIR']['peak_I']:.2f}, "
                    f"final R = {classic['SIR']['final_R']:.2f}")
        body.append(f"SEIR: R0 = beta/gamma = {classic['SEIR']['R0_basic']:.3f}, "
                    f"peak I = {classic['SEIR']['peak_I']:.2f} on day "
                    f"{classic['SEIR']['peak_day']}, final R = {classic['SEIR']['final_R']:.2f}")
    sections.append(("1. Classic models (SI, SIR, SEIR)", body))

    if data_info:
        body = [f"Observed days: {data_info['n_days']} "
                f"({data_info['first_date']} to {data_info['last_date']})"]
        body.append("Data validation issues: " + ("; ".join(data_info["issues"])
                                                  if data_info["issues"] else "none"))
        body += report.fit_assessment_lines(data_info["fits"])
    else:
        body = ["The Hubei data pipeline did not complete (see error list)."]
    sections.append(("2. Real data modelling and parameter estimation", body))

    sections.append(("3. Prediction accuracy comparison",
                     report.comparison_lines(data_info["comparison_rows"]) if data_info else []))
    sections.append(("4. Sensitivity analysis (elasticity of peak infections)",
                     report.elasticity_lines(data_info["elasticities"]) if data_info else []))

    latent_body = []
    if data_info:
        for row in data_info["latent_rows"]:
            latent_body.append(f"{row['label']}: R0 (NGM) = {row['R0_next_generation']:.4f}, "
                               f"peak I = {row['peak_I']:.2f}, "
                               f"total infected = {row['total_infected']:.2f}")
    sections.append(("5. Infectiousness during the incubation period", latent_body))

    body = []
    if isolation:
        body.append(f"Peak I without isolation = {isolation['peak_I_before']:.2f} "
                    f"(day {isolation['peak_day_before']}); with isolation = "
                    f"{isolation['peak_I_after']:.2f} (day {isolation['peak_day_after']})")
        body.append(f"Cumulative infections without isolation = "
                    f"{isolation['ever_infected_before']:.2f}; with isolation = "
                    f"{isolation['ever_infected_after']:.2f}")
    sections.append(("6. Isolation mechanism SEIR model", body))

    body = []
    if spatial:
        body.append(f"Animation frames written: {spatial['frames']}")
        for label, stats in spatial["comparison"].items():
            body.append(f"{label}: peak I = {stats['peak_I']:.1f} (day {stats['peak_day']}), "
                        f"ever infected = {stats['ever_infected']:.1f}, "
                        f"final R = {stats['final_R']:.1f}")
    sections.append(("7. Spatial Brownian-motion model", body))

    sections.append(("8. Run errors", errors if errors else ["none"]))
    return sections


def main(argv=None):
    """Program entry point. Returns 0 on full success, 1 if any stage failed."""
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, str(args.log_level).upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(message)s")
    paths = ensure_directories(args.output)

    config_file = Path(args.config)
    if not config_file.is_file():
        settings.save_config(settings.default_config(), config_file)
        logger.info("default configuration written to %s", config_file)
    try:
        cfg = settings.load_config(config_file)
    except ValueError as exc:
        logger.error("invalid configuration: %s", exc)
        return 1

    errors = []
    classic = guarded("classic models", errors, run_classic_models, cfg, paths)
    data_info = guarded("data pipeline", errors, run_data_pipeline, cfg, paths)
    isolation = guarded("isolation model", errors, run_isolation, cfg, paths)
    spatial = guarded("spatial model", errors, run_spatial, cfg, paths)

    sections = build_sections(classic, data_info, isolation, spatial, errors)
    summary_path = report.write_analysis_summary(paths["reports"] / "analysis_summary.txt",
                                                 sections)
    logger.info("analysis summary written to %s", summary_path)
    if errors:
        logger.warning("completed with %d error(s)", len(errors))
        return 1
    logger.info("all stages completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
