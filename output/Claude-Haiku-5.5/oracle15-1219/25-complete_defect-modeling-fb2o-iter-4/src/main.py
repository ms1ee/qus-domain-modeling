"""Main entry point: runs all models, analyses and writes the output files.

Usage:
    python src/main.py [--config config/model_parameters.json] [--data data/epidemic_data.xlsx]
                       [--output output] [--frame-interval 1]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import get_default_config, load_config, save_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from data_validation import DataValidator  # noqa: E402
from evaluation import (  # noqa: E402
    best_model,
    compare_latent_infectiousness,
    evaluate_predictions,
    run_sensitivity_analysis,
    write_latent_comparison,
    write_model_comparison,
    write_sensitivity_summary,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    ParameterEstimator,
    estimate_seir,
    estimate_sir,
    write_estimation_report,
)
from report import write_analysis_summary  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_model,
    plot_si_model,
    plot_sir_model,
    plot_spatial_timeseries,
    save_spatial_frame,
)

logger = logging.getLogger("epidemic_project")


class ReportBuilder:
    """Collects report sections, conclusions and errors from each stage."""

    def __init__(self) -> None:
        self.sections: List[Tuple[str, List[str]]] = []
        self.conclusions: List[str] = []
        self.errors: List[str] = []

    def add(self, title: str, lines: List[str]) -> None:
        self.sections.append((title, list(lines)))

    def conclude(self, text: str) -> None:
        self.conclusions.append(text)

    def fail(self, stage: str, exc: Exception) -> None:
        message = f"{stage} failed: {exc}"
        logger.error(message)
        self.errors.append(message)
        self.add(f"{stage} (error)", [message])


def build_output_dirs(root: Path) -> Dict[str, Path]:
    """Create the output folder structure described in the PRD."""
    dirs = {
        "root": root,
        "images": root / "images",
        "frames": root / "images" / "spatial_spread_frames",
        "data": root / "data",
        "results": root / "results",
        "reports": root / "reports",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def run_classic_models(cfg: dict, dirs: Dict[str, Path], report: ReportBuilder, dpi: int) -> None:
    """SI, SIR and SEIR simulations with their figures."""
    lines: List[str] = []

    si_result = SIModel(cfg["si"]).run_simulation()
    plot_si_model(si_result, dirs["images"] / "SI_model_result.png", dpi)
    lines.append(f"SI: final S = {si_result['S'][-1]:.2f}, final I = {si_result['I'][-1]:.2f}")

    sir_model = SIRModel(cfg["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_model(sir_result, sir_model.basic_reproduction_number, dirs["images"] / "SIR_model_result.png", dpi)
    lines.append(
        f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number:.3f}, "
        f"peak I = {np.max(sir_result['I']):.2f}, final R = {sir_result['R'][-1]:.2f}"
    )

    seir_model = SEIRModel(cfg["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_model(seir_result, dirs["images"] / "SEIR_model_result.png", dpi)
    summary = [
        "SEIR model summary",
        f"R0_basic = {seir_result['R0_basic']:.4f}",
        f"peak E = {np.max(seir_result['E']):.2f}",
        f"peak I = {np.max(seir_result['I']):.2f}",
        f"peak day (I) = {int(np.argmax(seir_result['I']))}",
        f"final S = {seir_result['S'][-1]:.2f}",
        f"final R = {seir_result['R'][-1]:.2f}",
    ]
    (dirs["data"] / "seir_summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    lines.extend(summary)
    report.add("Classic model simulations", lines)
    report.conclude(
        f"SIR basic reproduction number is {sir_model.basic_reproduction_number:.3f}; "
        "values below 1 imply the outbreak dies out under the PRD parameters."
    )


def run_real_data_analysis(cfg: dict, dirs: Dict[str, Path], report: ReportBuilder, data_path: Path) -> None:
    """Preprocess Hubei data, estimate parameters and compare predictions."""
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        message = f"data file {data_path} could not be loaded; real-data steps skipped"
        report.add("Real-data analysis", [message])
        report.conclude("Model fit to real data could not be assessed because the input file is unavailable.")
        return

    real_cfg = cfg["real_data"]
    population = float(real_cfg["population"])
    validator = DataValidator()
    validator.check_integrity(processor.raw_data, DataProcessor.REQUIRED_FIELDS, real_cfg["expected_rows"])
    compartments = processor.compute_compartments(population, int(real_cfg["incubation_days"]))
    validator.check_consistency(compartments, population, processor.raw_data)
    validator.check_parameters(
        {"population": population, "incubation_days": real_cfg["incubation_days"]},
        positive=("population", "incubation_days"),
    )
    processor.save_processed(dirs["data"])

    estimator = ParameterEstimator(
        real_cfg["estimation_algorithm"],
        real_cfg["convergence_tolerance"],
        real_cfg["max_iterations"],
    )
    i_obs = compartments["I"].to_numpy(dtype=float)
    r_obs = compartments["R"].to_numpy(dtype=float)
    e_obs = compartments["E"].to_numpy(dtype=float)
    sir_result, sir_fit = estimate_sir(i_obs, r_obs, population, estimator)
    seir_result, seir_fit = estimate_seir(i_obs, r_obs, e_obs, population, estimator)
    write_estimation_report(
        dirs["results"] / "parameter_estimation.txt",
        [sir_result, seir_result],
        notes=validator.messages,
    )

    rows = evaluate_predictions({"I": i_obs, "R": r_obs}, {"SIR": sir_fit, "SEIR": seir_fit})
    write_model_comparison(dirs["results"] / "model_comparison.txt", rows, len(i_obs))

    lines = [
        f"Integrity check passed: {validator.integrity_check_passed}",
        f"Consistency check passed: {validator.consistency_check_passed}",
    ]
    lines.extend(validator.messages)
    for result in (sir_result, seir_result):
        for est in result.estimates:
            lines.append(f"{result.model_name} {est.parameter_name} = {est.fitted_value:.6f} +/- {est.error:.6f}")
    for row in rows:
        lines.append(
            f"{row['model']} {row['variable']}: MSE = {row['mse']:.4e}, MAE = {row['mae']:.4e}"
        )
    report.add("Real-data modelling and verification", lines)
    best = best_model(rows)
    report.conclude(f"Best prediction accuracy against Hubei data (lowest mean MAE): {best}.")


def run_isolation_analysis(cfg: dict, dirs: Dict[str, Path], report: ReportBuilder, dpi: int) -> None:
    """Seven-state isolation model compared with the model without isolation."""
    iso_cfg = cfg["isolation"]
    population = float(iso_cfg["N"])
    isolated_result = IsolationSEIRModel(iso_cfg).run_simulation()
    baseline_cfg = dict(iso_cfg)
    baseline_cfg.update({"q": 0.0, "lambda_val": 0.0, "deltaI": 0.0, "deltaH": 0.0,
                         "alpha": 0.0, "gammaI": 0.0})
    baseline_result = IsolationSEIRModel(baseline_cfg).run_simulation()
    plot_isolation_comparison(
        baseline_result, isolated_result, population, dirs["images"] / "isolation_comparison.png", dpi
    )
    peak_base = float(np.max(baseline_result["I"]))
    peak_iso = float(np.max(isolated_result["I"]))
    reduction = 100.0 * (peak_base - peak_iso) / peak_base if peak_base > 0 else 0.0
    cum_base = population - baseline_result["S"][-1]
    cum_iso = population - isolated_result["S"][-1]
    lines = [
        f"Peak infectious without isolation: {peak_base:.2f}",
        f"Peak infectious with isolation: {peak_iso:.2f}",
        f"Peak reduction: {reduction:.2f}%",
        f"Cumulative infections without isolation: {cum_base:.2f}",
        f"Cumulative infections with isolation: {cum_iso:.2f}",
        f"Final hospitalised with isolation: {isolated_result['H'][-1]:.2f}",
    ]
    report.add("Isolation mechanism analysis", lines)
    report.conclude(
        f"Isolation measures reduce the peak infectious count by {reduction:.2f}%."
    )


def run_spatial_analysis(cfg: dict, dirs: Dict[str, Path], report: ReportBuilder, dpi: int, frame_interval: int) -> None:
    """Brownian motion model with four isolation strategies; frames for the combined strategy."""
    spatial_cfg = cfg["spatial"]
    strategies = {
        "no_isolation": (0.0, 0.0),
        "exposed_isolation_only": (float(spatial_cfg["v1"]), 0.0),
        "infectious_isolation_only": (0.0, float(spatial_cfg["v2"])),
        "combined_isolation": (float(spatial_cfg["v1"]), float(spatial_cfg["v2"])),
    }
    num = int(spatial_cfg["num_individuals"])
    outcomes: Dict[str, dict] = {}
    main_result = None
    main_model = None
    for name, (v1, v2) in strategies.items():
        model = SpatialBrownianModel({**spatial_cfg, "v1": v1, "v2": v2})
        result = model.run_simulation()
        peak_index = int(np.argmax(result["I"]))
        outcomes[name] = {
            "peak_infectious": float(result["I"][peak_index]),
            "peak_day": peak_index,
            "total_infected": float(num - result["S"][-1]),
        }
        if name == "combined_isolation":
            main_result = result
            main_model = model

    if main_result is None or main_model is None:
        raise RuntimeError("combined isolation strategy did not run")
    plot_spatial_timeseries(main_result, dirs["images"] / "spatial_brownian_timeseries.png", dpi)
    frame_interval = max(1, int(frame_interval))
    for snapshot in main_model.snapshots:
        if snapshot["day"] % frame_interval == 0:
            save_spatial_frame(
                snapshot,
                main_model.grid_size,
                dirs["frames"] / f"frame_{snapshot['day']}.png",
                dpi=100,
            )

    lines = []
    for name, values in outcomes.items():
        lines.append(
            f"{name}: peak I = {values['peak_infectious']:.1f} (day {values['peak_day']}), "
            f"total infected = {values['total_infected']:.1f}"
        )
    base_peak = outcomes["no_isolation"]["peak_infectious"]
    comb_peak = outcomes["combined_isolation"]["peak_infectious"]
    inhibition = 100.0 * (base_peak - comb_peak) / base_peak if base_peak > 0 else 0.0
    lines.append(f"Inhibition of peak by combined isolation: {inhibition:.2f}%")
    report.add("Brownian motion spatial transmission", lines)
    report.conclude(
        f"Isolation strategies lower the spatial peak by up to {inhibition:.2f}% relative to no isolation."
    )


def run_sensitivity(cfg: dict, dirs: Dict[str, Path], report: ReportBuilder) -> None:
    """Parameter sensitivity analysis of the SEIR model."""
    sens = cfg["sensitivity"]
    frame = run_sensitivity_analysis(
        cfg["seir"],
        sens["variation_percents"],
        sens["parameters"],
        dirs["results"] / "sensitivity_analysis.csv",
    )
    write_sensitivity_summary(dirs["results"] / "sensitivity_analysis_summary.txt", frame)
    report.add("Sensitivity analysis", [f"Rows written: {len(frame)}"] + [
        str(item) for item in
        open(dirs["results"] / "sensitivity_analysis_summary.txt", encoding="utf-8").read().splitlines()[2:]
    ])


def run_latent_comparison(cfg: dict, dirs: Dict[str, Path], report: ReportBuilder) -> None:
    """Compare SEIR models with and without infectiousness during incubation."""
    comparison = compare_latent_infectiousness(cfg["seir"], latent_factor=1.0)
    write_latent_comparison(dirs["results"] / "latent_period_comparison.txt", comparison)
    without = comparison["without_latent_infectiousness"]
    with_latent = comparison["with_latent_infectiousness"]
    lines = [
        f"R0 without latent infectiousness: {without['R0_basic']:.4f}",
        f"R0 with latent infectiousness: {with_latent['R0_basic']:.4f}",
        f"Total infected without: {without['total_infected']:.2f}, with: {with_latent['total_infected']:.2f}",
    ]
    report.add("Latent-period infectiousness", lines)
    report.conclude(
        "Infectiousness during the incubation period increases the basic reproduction number "
        "and the total number of infections."
    )


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Markov chain epidemic models and Brownian motion analysis")
    parser.add_argument("--config", default=str(PROJECT_ROOT / "config" / "model_parameters.json"))
    parser.add_argument("--data", default=str(PROJECT_ROOT / "data" / "epidemic_data.xlsx"))
    parser.add_argument("--output", default=str(PROJECT_ROOT / "output"))
    parser.add_argument("--frame-interval", type=int, default=None)
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the complete pipeline. Returns 0 on success and 1 if any stage failed."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = parse_args(argv)

    try:
        cfg = load_config(args.config)
    except ValueError as exc:
        logger.error("%s; falling back to defaults", exc)
        cfg = get_default_config()

    default_config_path = PROJECT_ROOT / "config" / "model_parameters.json"
    if not default_config_path.exists():
        try:
            save_config(get_default_config(), default_config_path)
        except OSError as exc:
            logger.warning("%s", exc)

    dirs = build_output_dirs(Path(args.output))
    dpi = int(cfg["visualization"]["dpi"])
    frame_interval = args.frame_interval or int(cfg["visualization"]["frame_interval"])
    report = ReportBuilder()

    stages = [
        ("Classic models", lambda: run_classic_models(cfg, dirs, report, dpi)),
        ("Real-data analysis", lambda: run_real_data_analysis(cfg, dirs, report, Path(args.data))),
        ("Isolation analysis", lambda: run_isolation_analysis(cfg, dirs, report, dpi)),
        ("Spatial analysis", lambda: run_spatial_analysis(cfg, dirs, report, dpi, frame_interval)),
        ("Sensitivity analysis", lambda: run_sensitivity(cfg, dirs, report)),
        ("Latent-period comparison", lambda: run_latent_comparison(cfg, dirs, report)),
    ]
    for stage_name, stage in stages:
        try:
            stage()
        except Exception as exc:  # keep running other stages; errors are reported
            report.fail(stage_name, exc)

    conclusion = " ".join(report.conclusions) if report.conclusions else "No conclusions available."
    if report.errors:
        conclusion += f" {len(report.errors)} stage(s) reported errors; see the sections above."
    write_analysis_summary(dirs["reports"] / "analysis_summary.txt", report.sections, conclusion)
    logger.info("outputs written to %s", dirs["root"])
    return 0 if not report.errors else 1


if __name__ == "__main__":
    sys.exit(main())
