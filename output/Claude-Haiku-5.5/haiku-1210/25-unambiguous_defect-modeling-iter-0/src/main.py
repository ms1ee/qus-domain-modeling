"""Main entry point: runs all models, the data pipeline, evaluation and reporting.

Usage:  python src/main.py
Outputs are written under output/ (images, data, results, reports) and the
parameter configuration is stored in config/model_parameters.json.
"""

import logging
import os
import sys
import time
import traceback

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import (CONFIG_FILE, FRAMES_DIR, IMAGES_DIR, PROCESSED_DIR,  # noqa: E402
                    RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR, ensure_output_dirs,
                    load_parameters, write_text)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (run_sensitivity_analysis,  # noqa: E402
                              write_latent_period_comparison, write_model_comparison)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import (SpatialBrownianModel,  # noqa: E402
                                           default_isolation_strategies)
from parameter_estimation import (ParameterEstimator,  # noqa: E402
                                  write_estimation_report)
from report import write_analysis_summary  # noqa: E402
from validation import (all_passed, check_data_integrity,  # noqa: E402
                        check_result_consistency, format_results)
from visualization import (plot_isolation_comparison, plot_seir,  # noqa: E402
                           plot_si, plot_sir, plot_spatial_frames,
                           plot_spatial_timeseries)

logger = logging.getLogger("epidemic")


def run_stage(name, func, ctx):
    """Run one pipeline stage; failures are logged and recorded without stopping the run."""
    logger.info("Stage started: %s", name)
    try:
        lines = func(ctx) or []
    except Exception as exc:  # keep the remaining stages running
        logger.error("Stage '%s' failed: %s", name, exc)
        logger.debug(traceback.format_exc())
        lines = [f"FAILED: {exc}"]
    ctx["summary"][name] = lines
    return lines


def stage_si(ctx):
    """SI model simulation and figure."""
    model = SIModel(ctx["params"]["si"])
    start = time.perf_counter()
    result = model.run_simulation()
    runtime = time.perf_counter() - start
    path = plot_si(result, os.path.join(IMAGES_DIR, "SI_model_result.png"))
    return [f"N={model.N}, beta={model.beta}, r={model.r}, days={model.days}",
            f"final S={result['S'][-1]:.1f}, final I={result['I'][-1]:.1f}",
            f"runtime={runtime:.3f} s", f"figure: {path}"]


def stage_sir(ctx):
    """SIR model simulation, figure and handling of unusual parameter values."""
    model = SIRModel(ctx["params"]["sir"])
    start = time.perf_counter()
    result = model.run_simulation()
    runtime = time.perf_counter() - start
    path = plot_sir(result, os.path.join(IMAGES_DIR, "SIR_model_result.png"))
    consistency = check_result_consistency(result, model.N, keys=("S", "I", "R"))
    lines = [f"beta={model.beta}, gamma={model.gamma}, R0 (beta/gamma)={model.R0:.3f}",
             f"peak I={max(result['I']):.1f}, final R={result['R'][-1]:.1f}",
             f"runtime={runtime:.3f} s", f"figure: {path}"]
    lines += format_results(consistency)
    lines.append("Unusual parameter handling:")
    for label, override in (("zero recovery rate", {"gamma": 0.0}),
                            ("negative transmission rate", {"beta": -0.05})):
        try:
            SIRModel({**ctx["params"]["sir"], **override}).run_simulation()
            lines.append(f"  {label}: accepted")
        except ValueError as exc:
            lines.append(f"  {label}: rejected ({exc})")
    return lines


def stage_seir(ctx):
    """SEIR model simulation, multi-state figure and summary file."""
    model = SEIRModel(ctx["params"]["seir"])
    start = time.perf_counter()
    result = model.run_simulation()
    runtime = time.perf_counter() - start
    path = plot_seir(result, os.path.join(IMAGES_DIR, "SEIR_model_result.png"))
    peak_index = int(max(range(len(result["I"])), key=lambda k: result["I"][k]))
    lines = [f"N={model.N}, beta={model.beta}, sigma={model.sigma}, gamma={model.gamma}, "
             f"r={model.r}, days={model.days} ({model.simulation_months} months)",
             f"R0_basic={result['R0_basic']:.4f}",
             f"peak I={result['I'][peak_index]:.1f} on day {peak_index}",
             f"final R={result['R'][-1]:.1f}", f"runtime={runtime:.3f} s",
             f"figure: {path}"]
    lines += format_results(check_result_consistency(result, model.N))
    write_text(os.path.join(PROCESSED_DIR, "seir_summary.txt"), lines)
    return lines


def stage_data(ctx):
    """Load Hubei data, match fields, derive S/E/I/R and save processed series."""
    processor = DataProcessor()
    loaded = processor.load_raw_data(RAW_DATA_FILE)
    processor.save_match_log(os.path.join(RESULTS_DIR, "data_field_matching_log.txt"))
    if not loaded:
        raise RuntimeError(f"could not load {RAW_DATA_FILE}; see data_field_matching_log.txt")
    data_cfg = ctx["params"]["data"]
    compartments = processor.compute_compartments(data_cfg["population"],
                                                  data_cfg["incubation_days"])
    processor.save_processed(PROCESSED_DIR)
    ctx["processor"] = processor
    ctx["compartments"] = compartments
    lines = [f"rows: {len(processor.raw_data)}, columns: {processor.raw_data.shape[1]}",
             f"field mappings: {len(processor.mappings)}"]
    lines += [f"  {mapping.match_log}" for mapping in processor.mappings]
    lines += format_results(check_data_integrity(processor.raw_data))
    lines.append("Processed series written to output/data (s.txt, i.txt, r.txt, e.txt)")
    return lines


def stage_estimation(ctx):
    """Fit SI, SIR and SEIR models to the processed Hubei data."""
    if "compartments" not in ctx:
        raise RuntimeError("processed data are not available")
    comp = ctx["compartments"]
    est_cfg = ctx["params"]["estimation"]
    estimator = ParameterEstimator(est_cfg["method"], est_cfg["max_iterations"],
                                   est_cfg["tolerance"])
    outcomes = estimator.fit_all(comp["I"], comp["R"], comp["E"],
                                 ctx["params"]["data"]["population"])
    ctx["fits"] = outcomes
    path = write_estimation_report(os.path.join(RESULTS_DIR, "parameter_estimation.txt"),
                                   outcomes, est_cfg["method"])
    lines = []
    for name, outcome in outcomes.items():
        values = ", ".join(f"{e.parameter_name}={e.fitted_value:.4g}" for e in outcome.estimates)
        lines.append(f"{name}: {values}; RMSE(I)={outcome.rmse:.2f}")
    lines.append(f"file: {path}")
    return lines


def stage_model_comparison(ctx):
    """Prediction accuracy (MSE, MAE) of the fitted models on active cases."""
    if "fits" not in ctx:
        raise RuntimeError("parameter estimation results are not available")
    observed = ctx["compartments"]["I"]
    predictions = {name: outcome.predictions["I"] for name, outcome in ctx["fits"].items()}
    metrics, conclusion = write_model_comparison(
        os.path.join(RESULTS_DIR, "model_comparison.txt"), "active cases (I)",
        observed, predictions)
    ctx["metrics"] = metrics
    ctx["conclusion"] = conclusion
    lines = [f"{m.model_name}: MSE={m.mse:.4g}, MAE={m.mae:.4g}" for m in metrics]
    lines.append(conclusion)
    return lines


def stage_isolation(ctx):
    """Seven-state isolation SEIR with and without isolation measures."""
    params = ctx["params"]["isolation_seir"]
    with_isolation = IsolationSEIRModel(params).to_dict()
    no_isolation_cfg = dict(params, q=0.0, lambda_val=0.0, alpha=0.0, deltaH=0.0)
    without_isolation = IsolationSEIRModel(no_isolation_cfg).to_dict()
    path = plot_isolation_comparison(without_isolation, with_isolation,
                                     os.path.join(IMAGES_DIR, "isolation_comparison.png"))
    population = params["N"]

    def summary(res):
        peak = float(max(res["I"]))
        total = population - float(res["S"][-1] + res["Sq"][-1])
        return peak, total

    peak_no, total_no = summary(without_isolation)
    peak_yes, total_yes = summary(with_isolation)
    reduction = 100.0 * (1.0 - total_yes / total_no) if total_no > 0 else 0.0
    return [f"without isolation: peak I={peak_no:.1f}, cumulative infected={total_no:.1f}",
            f"with isolation: peak I={peak_yes:.1f}, cumulative infected={total_yes:.1f}",
            f"reduction in cumulative infections: {reduction:.2f}%",
            f"figure: {path}"]


def stage_spatial(ctx):
    """Spatial Brownian model under each isolation strategy, with frames and time series."""
    base = ctx["params"]["spatial"]
    results = {}
    lines = []
    for strategy in default_isolation_strategies():
        config = dict(base)
        config.update(strategy.to_config())
        model = SpatialBrownianModel(config)
        start = time.perf_counter()
        result = model.run_simulation()
        runtime = time.perf_counter() - start
        results[strategy.name] = result
        if strategy.name == "combined":
            frames = plot_spatial_frames(model.snapshots, model.grid_size, FRAMES_DIR)
            lines.append(f"animation frames written: {len(frames)} in {FRAMES_DIR}")
        lines.append(f"{strategy.name}: peak I={result['peak_infected']:.0f} "
                     f"(day {result['peak_day']}), total infected="
                     f"{result['total_infected']:.0f}, runtime={runtime:.2f} s")
    path = plot_spatial_timeseries(results,
                                   os.path.join(IMAGES_DIR, "spatial_brownian_timeseries.png"))
    baseline_total = results["no_isolation"]["total_infected"]
    for name, result in results.items():
        if baseline_total > 0:
            reduction = 100.0 * (1.0 - result["total_infected"] / baseline_total)
        else:
            reduction = 0.0
        lines.append(f"inhibition vs no isolation, {name}: {reduction:.2f}% fewer infections")
    lines.append(f"figure: {path}")
    return lines


def stage_sensitivity(ctx):
    """SEIR parameter sensitivity analysis (CSV table and summary)."""
    sens_cfg = ctx["params"]["sensitivity"]
    rows, elasticities = run_sensitivity_analysis(
        ctx["params"]["seir"],
        os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"),
        os.path.join(RESULTS_DIR, "sensitivity_analysis_summary.txt"),
        variations=tuple(sens_cfg["variations"]))
    lines = [f"runs: {len(rows)}"]
    lines += [f"elasticity of peak infected, {name}: {value:+.4f}"
              for name, value in elasticities.items()]
    return lines


def stage_latent(ctx):
    """Comparison of SEIR models with and without latent-period infectiousness."""
    comparison = write_latent_period_comparison(
        ctx["params"]["seir"], os.path.join(RESULTS_DIR, "latent_period_comparison.txt"))
    return [f"peak difference (with - without latent infectiousness): "
            f"{comparison.peak_difference:+.2f}", f"file: {comparison.file_path}"]


def stage_report(ctx):
    """Consolidated analysis summary built from all stage outputs."""
    sections = dict(ctx["summary"])
    conclusion = ctx.get("conclusion")
    if conclusion:
        sections["Model comparison conclusions"] = [conclusion]
    path = write_analysis_summary(os.path.join(REPORTS_DIR, "analysis_summary.txt"), sections)
    return [f"report written to {path}"]


def main():
    """Run every stage in order and return a process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ensure_output_dirs()
    params = load_parameters(CONFIG_FILE)
    ctx = {"params": params, "summary": {}}
    stages = [
        ("SI model", stage_si),
        ("SIR model", stage_sir),
        ("SEIR model", stage_seir),
        ("Data processing", stage_data),
        ("Parameter estimation", stage_estimation),
        ("Model prediction accuracy", stage_model_comparison),
        ("Isolation SEIR model", stage_isolation),
        ("Spatial Brownian model", stage_spatial),
        ("Sensitivity analysis", stage_sensitivity),
        ("Latent period comparison", stage_latent),
    ]
    for name, func in stages:
        run_stage(name, func, ctx)
    run_stage("Analysis report", stage_report, ctx)

    failed = [name for name, lines in ctx["summary"].items()
              if lines and str(lines[0]).startswith("FAILED")]
    if failed:
        logger.warning("Completed with failed stages: %s", ", ".join(failed))
        return 1
    logger.info("All stages completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
