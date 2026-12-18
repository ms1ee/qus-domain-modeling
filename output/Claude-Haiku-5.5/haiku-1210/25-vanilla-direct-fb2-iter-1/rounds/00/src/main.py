"""Command-line entry point: runs every module and writes all outputs.

Usage:
    python src/main.py [--config parameters.json] [--skip-spatial]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

_SRC_DIR = Path(__file__).resolve().parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import numpy as np  # noqa: E402

import config as project_config  # noqa: E402
from config import (  # noqa: E402
    FRAME_DIR,
    IMAGE_DIR,
    OUTPUT_DIR,
    PROCESSED_DIR,
    RAW_DATA_PATH,
    REPORT_DIR,
    RESULTS_DIR,
)
from data_processing import DataProcessor, check_consistency  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_latent_infectiousness,
    peak_of,
    run_sensitivity_analysis,
    write_model_comparison,
)
from models.isolation_seir_model import IsolationSEIRModel, without_isolation  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    estimate_seir,
    estimate_si,
    estimate_sir,
    write_estimation_report,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_real_data_fit,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_frames,
    plot_spatial_timeseries,
)

LOGGER = logging.getLogger("main")


def run_classic_models(params: Dict, results: Dict) -> None:
    """Run SI, SIR (with edge-case checks) and SEIR models and plot them."""
    LOGGER.info("== Classic infectious disease models ==")
    si_result = SIModel(params["si"]).run_simulation()
    plot_si(si_result, IMAGE_DIR / "SI_model_result.png")
    results["si"] = {"final_I": float(si_result["I"][-1])}

    for label, bad in (("gamma=0", {"gamma": 0}), ("negative beta", {"beta": -0.05})):
        try:
            SIRModel({**params["sir"], **bad})
        except ValueError as exc:
            LOGGER.warning("edge case (%s) rejected as expected: %s", label, exc)
        else:
            LOGGER.warning("edge case (%s) was unexpectedly accepted", label)

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, IMAGE_DIR / "SIR_model_result.png")
    results["sir"] = {
        "R0": sir_model.basic_reproduction_number(),
        "peak_I": float(np.max(sir_result["I"])),
        "final_R": float(sir_result["R"][-1]),
    }

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, IMAGE_DIR / "SEIR_model_result.png")
    peak_i, peak_day = peak_of(seir_result["I"], seir_result["time"])
    summary_lines = [
        "SEIR model summary",
        f"population N = {seir_model.N:g}",
        f"basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"peak infectious = {peak_i:.2f} on day {peak_day:.0f}",
        f"final susceptible = {seir_result['S'][-1]:.2f}",
        f"final recovered = {seir_result['R'][-1]:.2f}",
    ]
    (PROCESSED_DIR / "seir_summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    results["seir"] = {"R0": seir_result["R0_basic"], "peak_I": peak_i, "peak_day": peak_day,
                       "final_R": float(seir_result["R"][-1])}


def run_real_data(params: Dict, results: Dict) -> None:
    """Load the Hubei data, estimate parameters and compare model predictions."""
    LOGGER.info("== Real data modelling and verification ==")
    population = float(params["data"]["population"])
    processor = DataProcessor(**params["data"])
    if not processor.load_raw_data(RAW_DATA_PATH):
        LOGGER.error("real-data stage skipped: cannot load %s", RAW_DATA_PATH)
        results["real_data"] = None
        return
    states = processor.compute_daily_states()
    processor.write_state_files(PROCESSED_DIR)
    consistency = check_consistency(states, population)

    infected = states["I"].to_numpy(float)
    recovered = states["R"].to_numpy(float)
    exposed = states["E"].to_numpy(float)
    observed_cumulative = infected + recovered

    fits = [
        estimate_si(observed_cumulative, population),
        estimate_sir(infected, recovered, population),
        estimate_seir(infected, recovered, exposed, population),
    ]
    write_estimation_report(fits, observed_cumulative, RESULTS_DIR / "parameter_estimation.txt",
                            population)
    predictions = {fit.model: fit.predicted_cumulative for fit in fits}
    metrics = write_model_comparison(observed_cumulative, predictions,
                                     RESULTS_DIR / "model_comparison.txt")
    plot_real_data_fit(np.arange(observed_cumulative.size), observed_cumulative, predictions,
                       IMAGE_DIR / "real_data_fit.png")
    results["real_data"] = {
        "mapping_accuracy": processor.mapping_accuracy,
        "issues": processor.validation_issues + consistency,
        "fits": {fit.model: {"parameters": fit.parameters, "std_errors": fit.std_errors,
                             "success": fit.success} for fit in fits},
        "metrics": metrics,
    }


def run_isolation(params: Dict, results: Dict) -> None:
    """Compare the seven-compartment isolation model with and without isolation."""
    LOGGER.info("== Isolation SEIR model ==")
    iso_cfg = params["isolation_seir"]
    with_iso = IsolationSEIRModel(iso_cfg)
    with_iso.solve_ode()
    baseline = IsolationSEIRModel(without_isolation(iso_cfg))
    baseline.solve_ode()
    plot_isolation_comparison(with_iso, baseline, IMAGE_DIR / "isolation_comparison.png")
    peak_with, day_with = peak_of(with_iso.I, with_iso.time)
    peak_without, day_without = peak_of(baseline.I, baseline.time)
    results["isolation"] = {
        "peak_I_with": peak_with, "peak_day_with": day_with,
        "peak_I_without": peak_without, "peak_day_without": day_without,
        "final_R_with": float(with_iso.R[-1]), "final_R_without": float(baseline.R[-1]),
    }


def run_spatial(params: Dict, results: Dict) -> None:
    """Run the Brownian spatial model with and without isolation strategies."""
    LOGGER.info("== Spatial Brownian transmission model ==")
    spatial_cfg = params["spatial"]
    model = SpatialBrownianModel(spatial_cfg)
    outcome = model.run_simulation()
    plot_spatial_timeseries(outcome, IMAGE_DIR / "spatial_brownian_timeseries.png")
    plot_spatial_frames(outcome["snapshots"], model.grid_size, FRAME_DIR, every=5)

    no_isolation_cfg = dict(spatial_cfg, v1=0.0, v2=0.0)
    baseline = SpatialBrownianModel(no_isolation_cfg).run_simulation()
    total_with = float(model.num_individuals - outcome["S"][-1])
    total_without = float(model.num_individuals - baseline["S"][-1])
    inhibition = 1.0 - total_with / total_without if total_without > 0 else 0.0
    results["spatial"] = {
        "peak_I_with": float(np.max(outcome["I"])),
        "peak_I_without": float(np.max(baseline["I"])),
        "total_infected_with": total_with,
        "total_infected_without": total_without,
        "inhibition": inhibition,
    }
    LOGGER.info("isolation reduced total infections by %.1f%%", inhibition * 100)


def run_evaluation(params: Dict, results: Dict) -> None:
    """Run sensitivity analysis and the latent-period infectiousness comparison."""
    LOGGER.info("== Model evaluation and analysis ==")
    _, indices = run_sensitivity_analysis(
        params["sir"], params["seir"], params["sensitivity"]["relative_changes"],
        RESULTS_DIR / "sensitivity_analysis.csv",
        RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    latent = compare_latent_infectiousness(
        params["seir"], params["latent_period"]["epsilon"],
        RESULTS_DIR / "latent_period_comparison.txt",
    )
    results["sensitivity"] = indices
    results["latent"] = latent


def _format_parameters(values: Dict[str, float]) -> str:
    """Compact text representation of fitted parameters."""
    return ", ".join(f"{name}={value:.4g}" for name, value in values.items())


def write_analysis_summary(results: Dict, path: Path, failures: List[str]) -> None:
    """Write the analysis report (reports/analysis_summary.txt)."""
    lines = ["ANALYSIS SUMMARY", "Markov chains in infectious disease models and Brownian motion",
             "=" * 70, ""]

    lines.append("1. Classic model results")
    si = results.get("si")
    sir = results.get("sir")
    seir = results.get("seir")
    lines.append(f"   SI   : final infectious = {si['final_I']:.1f}" if si else "   SI   : not available")
    if sir:
        lines.append(f"   SIR  : R0 = {sir['R0']:.3f}, peak I = {sir['peak_I']:.1f}, "
                     f"final R = {sir['final_R']:.1f}")
    else:
        lines.append("   SIR  : not available")
    if seir:
        lines.append(f"   SEIR : R0 = {seir['R0']:.3f}, peak I = {seir['peak_I']:.1f} "
                     f"(day {seir['peak_day']:.0f}), final R = {seir['final_R']:.1f}")
    else:
        lines.append("   SEIR : not available")
    lines.append("")

    lines.append("2. Model fit assessment and parameter estimation")
    real = results.get("real_data")
    if real:
        lines.append(f"   column mapping accuracy: {real['mapping_accuracy'] * 100:.0f}%")
        lines.append(f"   data issues: {len(real['issues'])}")
        for name, info in real["fits"].items():
            lines.append(f"   {name}: {_format_parameters(info['parameters'])} "
                         f"(success={info['success']})")
        if real["metrics"]:
            best = min(real["metrics"], key=lambda n: real["metrics"][n]["MSE"])
            lines.append(f"   best fit by MSE: {best}")
            lines.append("3. Prediction accuracy analysis")
            for name, m in real["metrics"].items():
                lines.append(f"   {name:<6} MSE={m['MSE']:.2f} MAE={m['MAE']:.2f} RMSE={m['RMSE']:.2f}")
    else:
        lines.append("   real-data analysis not available")
        lines.append("3. Prediction accuracy analysis")
        lines.append("   not available")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    indices = results.get("sensitivity")
    if indices:
        ranked = sorted((e for e in indices if e["metric"] == "final_recovered"
                         and np.isfinite(e["sensitivity_index"])),
                        key=lambda e: abs(e["sensitivity_index"]), reverse=True)
        for entry in ranked[:4]:
            lines.append(f"   {entry['model']} {entry['parameter']}: index = "
                         f"{entry['sensitivity_index']:.4f}")
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("5. Isolation and spatial results")
    iso = results.get("isolation")
    if iso:
        lines.append(f"   isolation model peak I: with = {iso['peak_I_with']:.2f}, "
                     f"without = {iso['peak_I_without']:.2f}")
        lines.append(f"   isolation model final R: with = {iso['final_R_with']:.2f}, "
                     f"without = {iso['final_R_without']:.2f}")
    spatial = results.get("spatial")
    if spatial:
        lines.append(f"   spatial model total infected: with isolation = "
                     f"{spatial['total_infected_with']:.0f}, without = "
                     f"{spatial['total_infected_without']:.0f}")
        lines.append(f"   inhibition effect of isolation: {spatial['inhibition'] * 100:.1f}%")
    lines.append("")

    lines.append("6. Model comparison conclusions")
    latent = results.get("latent")
    if latent:
        base = latent["without_latent_infectiousness"]
        treated = latent["with_latent_infectiousness"]
        lines.append(f"   latent-period infectiousness raises total infections from "
                     f"{base['total_infected']:.0f} to {treated['total_infected']:.0f}")
    lines.append("   Lower MSE/MAE indicates better agreement with observed data.")
    lines.append("")

    if failures:
        lines.append("Stages that failed (see log for details): " + ", ".join(failures))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    """Run all stages and return a process exit code (0 on full success)."""
    parser = argparse.ArgumentParser(description="Markov chain and Brownian motion epidemic models")
    parser.add_argument("--config", type=Path, default=None,
                        help="optional JSON file overriding default parameters")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian model (faster)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    project_config.ensure_output_dirs()
    params = project_config.load_parameters(args.config)
    project_config.save_parameters(params, OUTPUT_DIR / "config_used.json")

    stages: List[Tuple[str, Callable[[Dict, Dict], None]]] = [
        ("classic models", run_classic_models),
        ("real data", run_real_data),
        ("isolation", run_isolation),
    ]
    if not args.skip_spatial:
        stages.append(("spatial", run_spatial))
    stages.append(("evaluation", run_evaluation))

    results: Dict = {}
    failures: List[str] = []
    for name, stage in stages:
        try:
            stage(params, results)
        except Exception:  # keep going so that other outputs are still produced
            LOGGER.exception("stage '%s' failed", name)
            failures.append(name)

    try:
        write_analysis_summary(results, REPORT_DIR / "analysis_summary.txt", failures)
    except Exception:
        LOGGER.exception("could not write analysis summary")
        failures.append("analysis summary")
    LOGGER.info("finished with %d failed stage(s)", len(failures))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
