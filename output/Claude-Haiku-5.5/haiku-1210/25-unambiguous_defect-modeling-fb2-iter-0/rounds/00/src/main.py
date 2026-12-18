"""Main entry point: runs all models, the real-data pipeline, evaluation and reporting.

Usage:  python src/main.py
"""

import logging
import sys
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from analysis import (  # noqa: E402
    run_latent_period_comparison,
    run_sensitivity,
    summarize_seir,
    write_analysis_report,
    write_model_comparison,
    write_spatial_comparison,
)
from config import (  # noqa: E402
    CONFIG_FILE,
    DATA_FILE,
    OUTPUT_ROOT,
    load_parameters,
    write_default_parameters,
)
from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    estimate_seir,
    estimate_sir,
    write_parameter_estimation,
)
from plotting import (  # noqa: E402
    plot_fit,
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)
from validation import check_result_consistency  # noqa: E402

logger = logging.getLogger("main")


def ensure_output_dirs():
    """Create the output directory tree from the PRD (section 5.5)."""
    root = OUTPUT_ROOT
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


def _write_lines(path, lines):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(str(x) for x in lines) + "\n", encoding="utf-8")


def run_classic_models(params, dirs, ctx):
    """SI, SIR and SEIR simulations with plots and the SEIR summary file."""
    si_result = SIModel(params["si"]).run_simulation()
    plot_si(si_result, dirs["images"] / "SI_model_result.png")

    sir_cfg = params["sir"]
    sir_model = SIRModel(sir_cfg)
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, sir_model.basic_reproduction_number,
             dirs["images"] / "SIR_model_result.png")
    notes = []
    for label, override in (("zero recovery rate", {"gamma": 0.0}),
                            ("negative transmission rate", {"beta": -0.05})):
        try:
            SIRModel({**sir_cfg, **override}).run_simulation()
            notes.append(f"  {label}: accepted")
        except ValueError as exc:
            logger.warning("Rejected SIR configuration (%s): %s", label, exc)
            notes.append(f"  {label}: rejected ({exc})")

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, dirs["images"] / "SEIR_model_result.png")
    ok, message = check_result_consistency(
        {k: seir_result[k] for k in ("S", "E", "I", "R")}, seir_model.N)
    logger.info("SEIR consistency: %s", message)
    peak = summarize_seir(seir_result, seir_model.N)
    _write_lines(dirs["data"] / "seir_summary.txt", [
        "SEIR model summary",
        f"N = {seir_model.N:g}, beta = {seir_model.beta}, sigma = {seir_model.sigma}, "
        f"gamma = {seir_model.gamma}, contact_rate = {seir_model.contact_rate}",
        f"Basic reproduction number R0 = {seir_result['R0_basic']:.4f}",
        f"Peak infected = {peak['peak_infected']:.2f} on day {peak['peak_day']:.0f}",
        f"Final epidemic size = {peak['final_size']:.2f} "
        f"({100 * peak['final_size_fraction']:.2f}% of population)",
        f"Consistency check: {message}",
    ])
    ctx["sections"].append(("Classic model fit assessment", [
        f"SI: final infectious = {si_result['I'][-1]:.2f} of N = {params['si']['N']}",
        f"SIR: R0 = {sir_model.basic_reproduction_number:.3f}, "
        f"peak infected = {sir_result['I'].max():.1f}",
        f"SEIR: R0 = {seir_result['R0_basic']:.3f}, peak infected = {peak['peak_infected']:.1f}",
        "Unusual SIR parameter handling:",
        *notes,
    ]))


def run_data_pipeline(params, dirs, ctx):
    """Load real data, validate, preprocess, write S/E/I/R files and fit SIR/SEIR."""
    processor = DataProcessor()
    if not processor.load_raw_data(DATA_FILE):
        raise RuntimeError(f"could not load raw data from {DATA_FILE}")
    _write_lines(dirs["data"] / "column_matching_log.txt", processor.match_log)
    rules = processor.run_validation()
    data_cfg = params["data"]
    series = processor.compute_compartments(data_cfg["population"], data_cfg["latent_days"])
    processor.save_processed(dirs["data"])

    estimates = []
    for estimator in (estimate_sir, estimate_seir):
        try:
            estimates.append(estimator(series, data_cfg["population"]))
        except (RuntimeError, ValueError) as exc:
            logger.error("Parameter estimation failed: %s", exc)
    if estimates:
        write_parameter_estimation(dirs["results"] / "parameter_estimation.txt", estimates)
        plot_fit(estimates[0], dirs["images"] / "real_data_fit.png")
    ctx.update({"series": series, "estimates": estimates})

    body = [f"Rows: {processor.row_count}, columns: {processor.column_count}"]
    body += [f"  {m}" for m in processor.match_log]
    body += [f"  [{'PASS' if r['passed'] else 'FAIL'}] {r['description']}" for r in rules]
    for est in estimates:
        body.append(f"{est['model']}: " + ", ".join(
            f"{p['parameterName']} = {p['value']:.4g} ± {p['error']:.2g}"
            for p in est["parameters"])
            + f"; R0 = {est['derived']['basicReproductionNumber']:.3f}")
    ctx["sections"].append(("Data validation and parameter estimation", body))


def run_isolation(params, dirs, ctx):
    """Seven-state isolation SEIR model with and without isolation."""
    cfg = params["isolation"]
    no_iso = IsolationSEIRModel({**cfg, "q": 0.0})
    no_iso.solve_ode()
    with_iso = IsolationSEIRModel(cfg)
    with_iso.solve_ode()
    plot_isolation_comparison(no_iso, with_iso, dirs["images"] / "isolation_comparison.png")
    peak_no = int(np.argmax(no_iso.I))
    peak_iso = int(np.argmax(with_iso.I))
    ctx["sections"].append(("Isolation mechanism", [
        f"Peak infectious without isolation: {no_iso.I[peak_no]:.1f} on day {peak_no}",
        f"Peak infectious with isolation:    {with_iso.I[peak_iso]:.1f} on day {peak_iso}",
        f"Final recovered without isolation: {no_iso.R[-1]:.1f}",
        f"Final recovered with isolation:    {with_iso.R[-1]:.1f}",
        f"Individuals in isolation at end:   {with_iso.Sq[-1] + with_iso.Eq[-1]:.1f}",
    ]))


def run_spatial(params, dirs, ctx):
    """Brownian spatial model with isolation strategies, time series and frames."""
    base = params["spatial"]
    strategies = [
        ("no isolation", 0.0, 0.0),
        ("exposed isolation only", 0.2, 0.0),
        ("infectious isolation only", 0.0, 1.0 / 3.0),
        ("combined isolation", 0.2, 1.0 / 3.0),
    ]
    rows, last = [], None
    for label, v1, v2 in strategies:
        cfg = dict(base)
        cfg["v1"] = v1
        cfg["v2"] = v2
        np.random.seed(int(params["random_seed"]))
        model = SpatialBrownianModel(cfg)
        result = model.run_simulation()
        peak = int(np.argmax(result["I"]))
        rows.append({
            "strategy": label, "v1": v1, "v2": v2,
            "peak_infected": float(result["I"][peak]),
            "peak_day": int(result["time"][peak]),
            "total_infected": float(model.num_individuals - result["S"][-1]),
        })
        if label == "combined isolation":
            last = result
    write_spatial_comparison(dirs["results"] / "spatial_isolation_comparison.txt", rows)
    plot_spatial_timeseries(last, dirs["images"] / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(last["snapshots"], int(base["grid_size"]), dirs["frames"])
    ctx["sections"].append(("Spatial Brownian transmission", [
        f"{r['strategy']}: peak I = {r['peak_infected']:.0f} (day {r['peak_day']}), "
        f"total infected = {r['total_infected']:.0f}" for r in rows
    ] + [f"Animation frames written: {len(frames)}"]))


def run_evaluation(params, dirs, ctx):
    """Sensitivity analysis, prediction accuracy and latent-period comparison."""
    seir_cfg = params["seir"]
    sens = run_sensitivity(seir_cfg, params["sensitivity"]["perturbation"],
                           dirs["results"] / "sensitivity_analysis.csv",
                           dirs["results"] / "sensitivity_analysis_summary.txt")
    latent = run_latent_period_comparison(seir_cfg, dirs["results"] / "latent_period_comparison.txt")
    body = [f"{name}: peak-infected index = {sens['indices'][name]['peak_infected']:.3f}, "
            f"final-size index = {sens['indices'][name]['final_size']:.3f}"
            for name in sens["indices"]]
    body.append(f"Latent infectiousness raises peak infected by "
                f"{latent['with']['peak_infected'] - latent['without']['peak_infected']:.2f}")
    ctx["sections"].append(("Sensitivity and latent-period analysis", body))

    series = ctx.get("series")
    estimates = ctx.get("estimates") or []
    if series is not None and estimates:
        predictions = {f"{est['model']} (fitted)": est["fitted"] for est in estimates}
        rows = write_model_comparison(dirs["results"] / "model_comparison.txt",
                                      series["I"].to_numpy(float),
                                      series["R"].to_numpy(float), predictions)
        ctx["sections"].append(("Prediction accuracy and model comparison", [
            f"{r['model']}: MSE_comb = {r['mse_combined']:.4g}, MAE_comb = {r['mae_combined']:.4g}"
            for r in rows] + [f"Best model: {rows[0]['model']}"]))


def run_step(name, func, params, dirs, ctx):
    """Run one pipeline step; log and continue on failure."""
    start = time.perf_counter()
    try:
        func(params, dirs, ctx)
        logger.info("%s finished in %.2f s", name, time.perf_counter() - start)
        return True
    except Exception as exc:  # keep producing the remaining outputs
        logger.exception("%s failed: %s", name, exc)
        return False


def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    dirs = ensure_output_dirs()
    if not CONFIG_FILE.is_file():
        write_default_parameters(CONFIG_FILE)
    params = load_parameters(CONFIG_FILE)
    np.random.seed(int(params["random_seed"]))

    ctx = {"sections": []}
    steps = [
        ("classic models", run_classic_models),
        ("real data pipeline", run_data_pipeline),
        ("isolation model", run_isolation),
        ("spatial model", run_spatial),
        ("evaluation", run_evaluation),
    ]
    failures = [name for name, func in steps if not run_step(name, func, params, dirs, ctx)]
    try:
        write_analysis_report(dirs["reports"] / "analysis_summary.txt", ctx["sections"], failures)
    except OSError as exc:
        logger.error("Could not write analysis report: %s", exc)
        failures.append("analysis report")
    if failures:
        logger.warning("Completed with failures: %s", ", ".join(failures))
        return 1
    logger.info("All outputs written under %s", OUTPUT_ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
