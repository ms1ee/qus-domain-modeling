"""Main entry point: runs every module of the project and writes all outputs.

Usage (from the project root):
    python src/main.py [--skip-frames] [--frame-interval N]

Each stage is wrapped so that a failure in one stage (for example a missing
data file) is logged and does not stop the remaining stages.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List

import numpy as np

# Make sibling modules importable whether this file is run directly or as a
# module from elsewhere.
_SRC_DIR = Path(__file__).resolve().parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from config import (CONFIG_FILE, DATA_OUT_DIR, FRAME_DIR,  # noqa: E402
                    FRAME_INTERVAL, HUBEI_POPULATION, IMAGE_DIR,
                    INCUBATION_DAYS, ISOLATION_CONFIG, RAW_DATA_FILE, REPORT_DIR,
                    RESULT_DIR, SEIR_CONFIG, SI_CONFIG, SIR_CONFIG,
                    SPATIAL_CONFIG, TRAIN_FRACTION, ensure_output_dirs,
                    save_json)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (check_consistency,  # noqa: E402
                              evaluate_predictions, run_isolation_comparison,
                              run_latent_period_comparison, run_spatial_study,
                              run_sensitivity_analysis)
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from parameter_estimation import (estimate_seir, estimate_sir,  # noqa: E402
                                  predict_seir, predict_sir,
                                  write_estimation_report)
from visualization import (plot_isolation_comparison,  # noqa: E402
                           plot_real_data_fit, plot_seir_result,
                           plot_si_result, plot_sir_result,
                           plot_spatial_timeseries, save_spatial_frames)

logger = logging.getLogger("main")


def _peak(series: np.ndarray) -> Dict[str, float]:
    idx = int(np.argmax(series))
    return {"value": float(series[idx]), "day": idx}


def _write_text(path: Path, lines: List[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def demonstrate_parameter_validation() -> List[str]:
    """Run SIR with deliberately invalid parameters and record the messages."""
    cases = [
        ("negative transmission rate", {"beta": -0.05}),
        ("negative recovery rate", {"gamma": -0.1}),
        ("out-of-range recovery rate", {"gamma": 1.5}),
        ("abnormal initial conditions", {"S0": 9000}),
        ("abnormal population", {"N": -10000}),
        ("incorrect time step", {"dt": 0.3}),
        ("incorrect duration", {"days": 0}),
        ("gamma = 0 (valid, SI limit)", {"gamma": 0.0}),
    ]
    messages = []
    for label, override in cases:
        cfg = dict(SIR_CONFIG, **override)
        try:
            model = SIRModel(cfg)
            model.run_simulation()
            messages.append(f"{label}: accepted, R0 = "
                            f"{model.basic_reproduction_number()}")
        except ValueError as exc:
            messages.append(f"{label}: rejected -> {exc}")
    return messages


def run_classic_models(results: Dict[str, Any]) -> None:
    """SI, SIR and SEIR simulations with their figures."""
    si = SIModel(SI_CONFIG).run_simulation()
    plot_si_result(si, SI_CONFIG["days"], IMAGE_DIR / "SI_model_result.png")
    results["si_peak"] = _peak(si["I"])
    results["si_final_S"] = float(si["S"][-1])

    sir_model = SIRModel(SIR_CONFIG)
    sir = sir_model.run_simulation()
    plot_sir_result(sir, SIR_CONFIG["N"], IMAGE_DIR / "SIR_model_result.png")
    results["sir_r0"] = sir_model.basic_reproduction_number()
    results["sir_peak"] = _peak(sir["I"])
    ok, dev = check_consistency(sir, ("S", "I", "R"), SIR_CONFIG["N"])
    results["sir_consistency"] = (ok, dev)

    seir_model = SEIRModel(SEIR_CONFIG)
    seir = seir_model.run_simulation()
    plot_seir_result(seir, IMAGE_DIR / "SEIR_model_result.png")
    ok, dev = check_consistency(seir, ("S", "E", "I", "R"), SEIR_CONFIG["N"])
    results["seir_consistency"] = (ok, dev)
    results["seir_peak"] = _peak(seir["I"])
    results["seir_r0"] = seir["R0_basic"]
    summary = [
        "SEIR model summary (PRD parameters)",
        f"N = {SEIR_CONFIG['N']}, beta = {SEIR_CONFIG['beta']}, "
        f"sigma = {SEIR_CONFIG['sigma']}, gamma = {SEIR_CONFIG['gamma']}, "
        f"r = {SEIR_CONFIG['r']}",
        f"Basic reproduction number R0 = {seir['R0_basic']:.4f}",
        f"Peak infectious I = {results['seir_peak']['value']:.2f} at day "
        f"{results['seir_peak']['day']}",
        f"Final S = {seir['S'][-1]:.2f}, E = {seir['E'][-1]:.2f}, "
        f"I = {seir['I'][-1]:.2f}, R = {seir['R'][-1]:.2f}",
        f"Consistency S+E+I+R = N: {ok} (max deviation {dev:.2e})",
    ]
    _write_text(DATA_OUT_DIR / "seir_summary.txt", summary)
    results["validation_messages"] = demonstrate_parameter_validation()


def run_real_data_stage(results: Dict[str, Any]) -> None:
    """Load Hubei data, derive compartments, estimate parameters, compare models."""
    processor = DataProcessor()
    loaded = processor.load_raw_data(RAW_DATA_FILE)
    results["data_loaded"] = loaded
    results["mapping_accuracy"] = processor.mapping_accuracy
    results["integrity_issues"] = processor.check_integrity()
    results["match_log"] = list(processor.match_log)
    if not loaded:
        logger.warning("Real-data stages skipped: could not load %s",
                       RAW_DATA_FILE)
        return

    processor.save_raw_csv(DATA_OUT_DIR / "raw_epidemic_data.csv")
    comp = processor.compute_compartments(HUBEI_POPULATION, INCUBATION_DAYS)
    processor.save_compartment_files(DATA_OUT_DIR, comp)

    N = float(HUBEI_POPULATION)
    obs = {k: comp[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")}
    total = len(comp)
    split = max(3, int(total * TRAIN_FRACTION))
    split = min(split, total - 2)

    sir_fit = estimate_sir(obs["I"][:split], obs["R"][:split], N)
    seir_fit = estimate_seir(obs["E"][:split], obs["I"][:split],
                             obs["R"][:split], N)
    write_estimation_report(RESULT_DIR / "parameter_estimation.txt",
                            sir_fit, seir_fit, split, total)
    results["sir_fit"] = sir_fit
    results["seir_fit"] = seir_fit
    results["split"] = split
    results["total_obs"] = total

    if sir_fit.get("success") is not None and "beta" in sir_fit and \
            "beta" in seir_fit:
        comparison = evaluate_predictions(obs, split, N, sir_fit, seir_fit,
                                          RESULT_DIR / "model_comparison.txt")
        results["comparison"] = comparison

        sir_curve = predict_sir(sir_fit, obs["I"][0], obs["R"][0], N,
                                total - 1)
        seir_curve = predict_seir(seir_fit, obs["E"][0], obs["I"][0],
                                  obs["R"][0], N, total - 1)
        plot_real_data_fit(np.arange(total), obs, sir_curve, seir_curve,
                           IMAGE_DIR / "real_data_fit.png")
    else:
        logger.warning("Parameter estimation failed; comparison skipped")


def run_evaluation_stage(results: Dict[str, Any]) -> None:
    """Sensitivity analysis and latent-period comparison."""
    sens = run_sensitivity_analysis(
        RESULT_DIR / "sensitivity_analysis.csv",
        RESULT_DIR / "sensitivity_analysis_summary.txt")
    results["sensitivity"] = sens
    rows = run_latent_period_comparison(RESULT_DIR / "latent_period_comparison.txt")
    results["latent"] = rows


def run_isolation_stage(results: Dict[str, Any]) -> None:
    """Seven-state isolation model with and without isolation measures."""
    runs, summary = run_isolation_comparison(ISOLATION_CONFIG)
    plot_isolation_comparison(runs, IMAGE_DIR / "isolation_comparison.png")
    results["isolation"] = summary
    iso = runs["isolation"]
    total = iso["S"] + iso["E"] + iso["I"] + iso["Sq"] + iso["Eq"] + iso["H"] \
        + iso["R"]
    results["isolation_consistency"] = bool(
        np.max(np.abs(total - ISOLATION_CONFIG["N"])) < 1e-4 *
        ISOLATION_CONFIG["N"])


def run_spatial_stage(results: Dict[str, Any], frame_interval: int,
                      skip_frames: bool) -> None:
    """Brownian-motion spatial model: frames, time series and isolation study."""
    study = run_spatial_study(SPATIAL_CONFIG)
    iso_model = study["isolation"]["model"]
    iso_history = study["isolation"]["history"]
    baseline = study["no_isolation"]["history"]
    if not skip_frames:
        count = save_spatial_frames(iso_model.snapshots,
                                    SPATIAL_CONFIG["grid_size"], FRAME_DIR,
                                    interval=frame_interval)
        results["frames_saved"] = count
    plot_spatial_timeseries(iso_history,
                            IMAGE_DIR / "spatial_brownian_timeseries.png",
                            baseline=baseline)
    results["spatial"] = study["summary"]
    ok, dev = check_consistency(iso_history, ("S", "E", "I", "R"),
                                SPATIAL_CONFIG["num_individuals"])
    results["spatial_consistency"] = (ok, dev)


def build_analysis_summary(results: Dict[str, Any]) -> List[str]:
    """Assemble the analysis report text from the collected results."""
    lines: List[str] = ["Analysis summary", "=" * 60, ""]

    lines += ["1. Model fit assessment",
              f"  SI: peak infectious {results['si_peak']['value']:.1f} "
              f"at day {results['si_peak']['day']}",
              f"  SIR: R0 = {results['sir_r0']}, peak I = "
              f"{results['sir_peak']['value']:.1f} at day "
              f"{results['sir_peak']['day']}; S+I+R=N check: "
              f"{results['sir_consistency'][0]}",
              f"  SEIR: R0 = {results['seir_r0']:.3f}, peak I = "
              f"{results['seir_peak']['value']:.1f} at day "
              f"{results['seir_peak']['day']}; consistency: "
              f"{results['seir_consistency'][0]}",
              ""]

    lines += ["2. Real data", f"  Loaded: {results['data_loaded']}",
              f"  Column mapping accuracy: {results['mapping_accuracy']:.0%}"]
    for issue in results.get("integrity_issues", []):
        lines.append(f"  Integrity note: {issue}")
    lines.append("")

    lines.append("3. Parameter estimation")
    if results.get("data_loaded"):
        for fit in (results["sir_fit"], results["seir_fit"]):
            if "beta" in fit:
                lines.append(f"  {fit['model']}: beta={fit['beta']:.6g}"
                             f" (se {fit['beta_se']:.3g}), gamma={fit['gamma']:.6g}"
                             f" (se {fit['gamma_se']:.3g}), R0={fit['R0']:.4g}")
            else:
                lines.append(f"  {fit['model']}: fit failed ({fit.get('message')})")
    else:
        lines.append("  Skipped: no data loaded.")
    lines.append("")

    lines.append("4. Prediction accuracy (out-of-sample)")
    if "comparison" in results:
        comp = results["comparison"]
        for model, score in comp["score"].items():
            lines.append(f"  {model}: mean MAE(I,R) = {score:.4g}")
        lines.append(f"  Best model: {comp['best_model']}")
    else:
        lines.append("  Skipped.")
    lines.append("")

    lines.append("5. Sensitivity analysis")
    sens = results["sensitivity"]
    lines.append(f"  Most sensitive parameter: {sens['most_sensitive']}")
    lines.append("")

    lines.append("6. Model comparison conclusions")
    lines.append("  Latent-period infectiousness raises the infection burden;"
                 " see latent_period_comparison.txt.")
    iso = results["isolation"]
    lines.append(f"  Isolation (7-state model): peak reduction "
                 f"{iso['peak_reduction']:.1%}, cumulative infection reduction "
                 f"{iso['cumulative_reduction']:.1%}")
    spatial = results["spatial"]
    lines.append(f"  Spatial model: peak reduction "
                 f"{spatial['peak_reduction']:.1%}, attack rate "
                 f"{spatial['attack_rate_isolation']:.1%} with isolation vs "
                 f"{spatial['attack_rate_no_isolation']:.1%} without")
    lines.append("")

    lines.append("7. Parameter validation examples")
    lines += [f"  {msg}" for msg in results.get("validation_messages", [])]
    lines.append("")

    if results.get("errors"):
        lines.append("8. Stage errors")
        lines += [f"  {msg}" for msg in results["errors"]]
    return lines


def _run_stage(name: str, func: Callable[..., None], results: Dict[str, Any],
               *args: Any) -> None:
    """Run one pipeline stage, logging and recording any exception."""
    start = time.perf_counter()
    try:
        func(results, *args)
        logger.info("Stage '%s' finished in %.2f s", name,
                    time.perf_counter() - start)
    except Exception as exc:  # keep the pipeline alive; report the failure
        logger.error("Stage '%s' failed: %s", name, exc)
        logger.debug(traceback.format_exc())
        results.setdefault("errors", []).append(f"{name}: {exc}")


def parse_args(argv: List[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-frames", action="store_true",
                        help="do not write spatial animation frames")
    parser.add_argument("--frame-interval", type=int, default=FRAME_INTERVAL,
                        help="save one spatial frame every N days")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    ensure_output_dirs()
    save_json(CONFIG_FILE, {
        "SI": SI_CONFIG, "SIR": SIR_CONFIG, "SEIR": SEIR_CONFIG,
        "ISOLATION": ISOLATION_CONFIG, "SPATIAL": SPATIAL_CONFIG,
        "HUBEI_POPULATION": HUBEI_POPULATION,
        "INCUBATION_DAYS": INCUBATION_DAYS, "TRAIN_FRACTION": TRAIN_FRACTION,
    })

    results: Dict[str, Any] = {}
    _run_stage("classic models", run_classic_models, results)
    _run_stage("real data", run_real_data_stage, results)
    _run_stage("evaluation", run_evaluation_stage, results)
    _run_stage("isolation", run_isolation_stage, results)
    _run_stage("spatial", run_spatial_stage, results, args.frame_interval,
               args.skip_frames)

    try:
        _write_text(REPORT_DIR / "analysis_summary.txt",
                    build_analysis_summary(results))
        logger.info("Analysis summary written to %s",
                    REPORT_DIR / "analysis_summary.txt")
    except Exception as exc:
        logger.error("Could not write analysis summary: %s", exc)
        return 1
    if results.get("errors"):
        logger.warning("Completed with %d stage error(s)", len(results["errors"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
