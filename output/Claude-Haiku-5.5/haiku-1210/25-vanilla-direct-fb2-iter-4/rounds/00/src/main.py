"""Main entry point: runs every model module and writes the output files.

Usage (from the project root):
    python src/main.py [--config CONFIG.json] [--output-dir DIR] [--skip-spatial]

Outputs are written under <project>/output (or DIR) following the PRD tree:
images/, data/, results/ and reports/.
"""

import argparse
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import load_config, save_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from io_utils import write_lines  # noqa: E402
from model_evaluation import (  # noqa: E402
    check_result_consistency,
    compare_predictions,
    curve_summary,
    latent_period_comparison,
    run_sensitivity_analysis,
    write_analysis_summary,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import ParameterEstimator, write_estimation_report  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")


def add(summary, section, *lines):
    """Append text lines to a report section."""
    summary.setdefault(section, []).extend(str(line) for line in lines)


def build_directories(root):
    """Create the output folder tree defined in the PRD."""
    root = Path(root)
    dirs = {
        "root": root,
        "images": root / "images",
        "frames": root / "images" / "spatial_spread_frames",
        "data": root / "data",
        "results": root / "results",
        "reports": root / "reports",
    }
    for folder in dirs.values():
        folder.mkdir(parents=True, exist_ok=True)
    return dirs


def write_seir_summary(path, result, N):
    """Write the SEIR run summary and daily state table to data/seir_summary.txt."""
    m = curve_summary(result, N)
    lines = [
        "SEIR model summary",
        f"N = {N:g}",
        f"Basic reproduction number R0_basic = {result['R0_basic']:.4f}",
        f"Peak infected = {m['peak_infected']:.2f} at day {m['peak_day']:.0f}",
        f"Final epidemic size = {m['final_size']:.2f}",
        f"Final recovered = {m['final_recovered']:.2f}",
        "",
        "day\tS\tE\tI\tR",
    ]
    for day, s, e, i, r in zip(result["time"], result["S"], result["E"], result["I"], result["R"]):
        lines.append(f"{int(day)}\t{s:.2f}\t{e:.2f}\t{i:.2f}\t{r:.2f}")
    return write_lines(path, lines)


def demonstrate_sir_edge_cases(base, summary):
    """Feed invalid SIR configurations and record the error messages."""
    section = "Classic models"
    cases = [
        ("gamma = 0", {"gamma": 0}),
        ("negative beta", {"beta": -0.05}),
        ("negative population", {"N": -10}),
        ("zero days", {"days": 0}),
        ("initial conditions not summing to N", {"S0": 5000}),
    ]
    for label, override in cases:
        try:
            SIRModel({**base, **override})
            add(summary, section, f"edge case '{label}': accepted (unexpected)")
        except ValueError as exc:
            add(summary, section, f"edge case '{label}': rejected -> {exc}")


def run_classic_models(cfg, dirs, summary):
    """SI, SIR and SEIR models with their figures."""
    section = "Classic models"
    si_result = SIModel(cfg["si"]).run_simulation()
    plot_si(si_result, dirs["images"] / "SI_model_result.png")
    add(summary, section,
        f"SI: final infectious = {si_result['I'][-1]:.1f} of N = {cfg['si']['N']}")

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, dirs["images"] / "SIR_model_result.png",
             r0=sir_model.basic_reproduction_number)
    sir_m = curve_summary(sir_result, sir_model.N)
    add(summary, section,
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}",
        f"SIR: peak infectious = {sir_m['peak_infected']:.1f} at day {sir_m['peak_day']:.0f}, "
        f"final size = {sir_m['final_size']:.1f}")
    demonstrate_sir_edge_cases(cfg["sir"], summary)

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, dirs["images"] / "SEIR_model_result.png")
    write_seir_summary(dirs["data"] / "seir_summary.txt", seir_result, seir_model.N)
    seir_m = curve_summary(seir_result, seir_model.N)
    issues = check_result_consistency(seir_result, seir_model.N)
    add(summary, section,
        f"SEIR: R0_basic = {seir_result['R0_basic']:.3f}",
        f"SEIR: peak infectious = {seir_m['peak_infected']:.1f} at day {seir_m['peak_day']:.0f}",
        f"SEIR: consistency check = {'OK' if not issues else '; '.join(issues)}")


def run_real_data(cfg, dirs, summary):
    """Load real data, compute S/E/I/R, estimate parameters and compare models."""
    data_cfg = cfg["data"]
    path = PROJECT_ROOT / data_cfg["path"]
    processor = DataProcessor(
        population=data_cfg["population"],
        incubation_days=data_cfg["incubation_days"],
    )
    if not processor.load_raw_data(str(path)):
        add(summary, "Real data", f"data file could not be loaded: {path}")
        return
    add(summary, "Real data", f"column mapping accuracy = {processor.mapping_accuracy:.0%}")
    add(summary, "Real data", *processor.match_log)
    processor.compute_daily_series()
    processor.save_processed(dirs["data"])
    series = processor.get_series()

    estimator = ParameterEstimator(
        N=data_cfg["population"],
        I_obs=series["I"],
        R_obs=series["R"],
        E_obs=series["E"],
    )
    estimates = {
        "SI": estimator.fit_si(),
        "SIR": estimator.fit_sir(),
        "SEIR": estimator.fit_seir(),
    }
    write_estimation_report(dirs["results"] / "parameter_estimation.txt", estimates)

    section = "Parameter estimation results"
    for name, est in estimates.items():
        params = ", ".join(f"{k}={v:.4g}" for k, v in est["params"].items())
        add(summary, section, f"{name}: {params} (RMSE on I = {est['rmse_I']:.2f})")

    predictions = {name: est["predicted_I"] for name, est in estimates.items()}
    comparison = compare_predictions(series["I"], predictions)
    write_model_comparison(dirs["results"] / "model_comparison.txt",
                           "I (active confirmed cases)", comparison)
    section = "Prediction accuracy analysis"
    for name, m in comparison["metrics"].items():
        add(summary, section, f"{name}: MSE = {m['MSE']:.2f}, MAE = {m['MAE']:.2f}")
    add(summary, "Model comparison conclusions",
        f"Lowest-MSE model on active cases: {comparison['best_model']}",
        "SIR/SEIR fits use recovered counts as well; compare their RMSE on I with the SI fit.")
    add(summary, "Model fit assessment",
        f"Real data rows used: {len(series['I'])}",
        *processor.integrity_issues if processor.integrity_issues else ["no integrity issues"])


def run_sensitivity(cfg, dirs, summary):
    """One-at-a-time sensitivity analysis and latent-period comparison."""
    result = run_sensitivity_analysis(
        cfg["seir"],
        variation=cfg["sensitivity"]["variation"],
        csv_path=dirs["results"] / "sensitivity_analysis.csv",
        summary_path=dirs["results"] / "sensitivity_analysis_summary.txt",
    )
    add(summary, "Sensitivity analysis",
        f"most influential parameter on final size: {result['most_sensitive']}",
        f"variation applied: +/-{cfg['sensitivity']['variation']:.0%}")
    latent = latent_period_comparison(cfg["seir"], dirs["results"] / "latent_period_comparison.txt")
    add(summary, "Latent period comparison",
        *[f"{label}: final size = {m['final_size']:.2f}" for label, m in latent.items()])


def to_isolation_dict(model):
    """Convert a solved IsolationSEIRModel into a plain dictionary of arrays."""
    return {
        "time": model.time,
        "S": model.S,
        "E": model.E,
        "I": model.I,
        "cumulative_infected": model.cumulative_infected(),
    }


def run_isolation(cfg, dirs, summary):
    """Compare the seven-state isolation model with and without isolation."""
    section = "Isolation measures"
    iso = IsolationSEIRModel(cfg["isolation"])
    iso.solve_ode()
    base_cfg = dict(cfg["isolation"])
    base_cfg.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0})
    base = IsolationSEIRModel(base_cfg)
    base.solve_ode()
    plot_isolation_comparison(to_isolation_dict(base), to_isolation_dict(iso),
                              dirs["images"] / "isolation_comparison.png")
    peak_base = float(np.max(base.I))
    peak_iso = float(np.max(iso.I))
    ever_base = float(base.cumulative_infected()[-1])
    ever_iso = float(iso.cumulative_infected()[-1])
    reduction = 100.0 * (1.0 - ever_iso / ever_base) if ever_base > 0 else float("nan")
    add(summary, section,
        f"peak infectious: without isolation = {peak_base:.2f}, with isolation = {peak_iso:.2f}",
        f"ever infected at day {iso.days}: without = {ever_base:.2f}, with = {ever_iso:.2f}",
        f"reduction in ever infected due to isolation: {reduction:.2f}%")
    issues = check_result_consistency(
        {k: getattr(iso, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")},
        iso.N, keys=("S", "E", "I", "Sq", "Eq", "H", "R"))
    add(summary, section, f"isolation model consistency check = {'OK' if not issues else '; '.join(issues)}")


def run_spatial(cfg, dirs, summary):
    """Spatial Brownian simulation with and without isolation, plus animation frames."""
    section = "Spatial Brownian simulation"
    sp_cfg = dict(cfg["spatial"])
    iso_model = SpatialBrownianModel({**sp_cfg, "isolation_enabled": True})
    iso_hist = iso_model.run_simulation()
    base_model = SpatialBrownianModel({**sp_cfg, "isolation_enabled": False})
    base_hist = base_model.run_simulation()

    plot_spatial_timeseries(
        {"with isolation": iso_hist, "without isolation": base_hist},
        dirs["images"] / "spatial_brownian_timeseries.png",
    )
    frames = save_spatial_frames(
        iso_model.snapshots,
        iso_model.grid_size,
        dirs["frames"],
        interval=int(sp_cfg.get("frame_interval", 5)),
    )
    ever_iso = float(iso_hist["E"][-1] + iso_hist["I"][-1] + iso_hist["R"][-1])
    ever_base = float(base_hist["E"][-1] + base_hist["I"][-1] + base_hist["R"][-1])
    reduction = 100.0 * (1.0 - ever_iso / ever_base) if ever_base > 0 else float("nan")
    add(summary, section,
        f"individuals = {iso_model.num_individuals}, grid = {iso_model.grid_size:g}x{iso_model.grid_size:g}",
        f"peak infectious: with isolation = {iso_hist['I'].max():.0f}, "
        f"without = {base_hist['I'].max():.0f}",
        f"ever infected at end: with isolation = {ever_iso:.0f}, without = {ever_base:.0f}",
        f"isolation inhibition of spread: {reduction:.1f}%",
        f"animation frames written: {len(frames)}")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Infectious disease modelling pipeline")
    parser.add_argument("--config", default=None, help="JSON configuration file")
    parser.add_argument("--output-dir", default=None, help="output directory (default: <project>/output)")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial simulation")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the whole pipeline.  Returns a process exit code."""
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        cfg = load_config(args.config)
    except ValueError as exc:
        logger.error("configuration error: %s", exc)
        return 1

    np.random.seed(int(cfg["seed"]))
    output_root = Path(args.output_dir) if args.output_dir else PROJECT_ROOT / "output"
    dirs = build_directories(output_root)
    save_config(cfg, dirs["reports"] / "run_config.json")

    summary = {}
    steps = [
        ("classic models", run_classic_models),
        ("real data", run_real_data),
        ("sensitivity and latent period", run_sensitivity),
        ("isolation model", run_isolation),
    ]
    if not args.skip_spatial:
        steps.append(("spatial simulation", run_spatial))

    for name, func in steps:
        try:
            func(cfg, dirs, summary)
            logger.info("completed: %s", name)
        except Exception as exc:  # keep the pipeline going and record the failure
            logger.exception("step failed: %s", name)
            add(summary, "Errors", f"{name} failed: {exc}")

    report_path = write_analysis_summary(dirs["reports"] / "analysis_summary.txt", summary)
    logger.info("analysis summary written to %s", report_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
