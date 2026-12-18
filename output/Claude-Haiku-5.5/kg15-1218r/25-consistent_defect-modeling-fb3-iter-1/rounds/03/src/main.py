"""Main entry point of the infectious disease modelling project.

Run from the project root with:  python src/main.py
"""

import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import numpy as np  # noqa: E402

from config import (  # noqa: E402
    DATA_DIR, EPIDEMIC_DATA_PATH, FRAME_DIR, IMAGE_DIR, MODEL_CONFIG_PATH,
    PROCESSED_DIR, REPORT_DIR, RESULT_DIR, ensure_output_dirs, load_config, save_config,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    LatentPeriodComparison, SensitivityAnalyzer, check_result_consistency, compare_models,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (  # noqa: E402
    ParameterEstimator, write_estimation_report,
)
from report import ReportDocument  # noqa: E402
from visualization import Visualizer  # noqa: E402

logger = logging.getLogger("main")

FRAME_INTERVAL = 10
SPATIAL_REPEATS = 3


def run_stage(name, func, notes, *args, **kwargs):
    """Run one stage; failures are logged and recorded instead of stopping the program."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - keep the remaining stages running
        logger.exception("Stage '%s' failed", name)
        notes.append(f"stage '{name}' failed: {exc}")
        return None


def demonstrate_sir_edge_cases(base_config, lines):
    """Run invalid and edge-case SIR configurations and record the outcome of each."""
    cases = {
        "gamma = 0 (valid, SIR reduces to SI)": {"gamma": 0.0},
        "negative beta": {"beta": -0.05},
        "abnormal population N = 0": {"N": 0},
        "incorrect time parameter days = -5": {"days": -5},
        "abnormal initial conditions S0 = 5000": {"S0": 5000},
        "out-of-range time step dt = 2": {"dt": 2.0},
    }
    for label, overrides in cases.items():
        cfg = dict(base_config, **overrides)
        try:
            model = SIRModel(cfg)
            model.run_simulation()
            lines.append(f"edge case [{label}]: accepted, R0 = {model.R0}")
        except ValueError as exc:
            lines.append(f"edge case [{label}]: rejected -> {exc}")


def run_classic_models(viz, cfg, sections):
    """SI, SIR and SEIR simulations with their figures."""
    lines = []

    si_model = SIModel(cfg["si"])
    si_res = si_model.run_simulation()
    viz.plot_si(si_res, os.path.join(IMAGE_DIR, "SI_model_result.png"))
    lines.append(f"SI: final infected = {si_res['I'][-1]:.1f} of N = {si_model.N}")
    lines.extend(check_result_consistency("SI", si_res, si_model.N))

    sir_model = SIRModel(cfg["sir"])
    sir_res = sir_model.run_simulation()
    viz.plot_sir(sir_res, os.path.join(IMAGE_DIR, "SIR_model_result.png"))
    lines.append(f"SIR: R0 = beta/gamma = {sir_model.R0:.3f}; peak infected = {sir_res['I'].max():.1f}; "
                 f"final recovered = {sir_res['R'][-1]:.1f}")
    lines.extend(check_result_consistency("SIR", sir_res, sir_model.N))
    lines.append("SIR parameter validation and edge cases:")
    demonstrate_sir_edge_cases(cfg["sir"], lines)

    seir_model = SEIRModel(cfg["seir"])
    seir_res = seir_model.run_simulation()
    viz.plot_seir(seir_res, os.path.join(IMAGE_DIR, "SEIR_model_result.png"))
    lines.extend(check_result_consistency("SEIR", seir_res, seir_model.N))
    lines.append(f"SEIR: basic reproduction number R0 = {seir_res['R0_basic']:.3f}; "
                 f"peak infected = {seir_res['I'].max():.1f} on day {int(np.argmax(seir_res['I']))}")

    summary_path = os.path.join(PROCESSED_DIR, "seir_summary.txt")
    os.makedirs(PROCESSED_DIR, exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as fh:
        fh.write("SEIR model summary\n")
        fh.write(f"N = {seir_model.N}, beta = {seir_model.beta}, sigma = {seir_model.sigma}, "
                 f"gamma = {seir_model.gamma}, contact rate r = {seir_model.r}\n")
        fh.write(f"R0 = {seir_res['R0_basic']:.4f}\n")
        fh.write(f"peak infected = {seir_res['I'].max():.2f} (day {int(np.argmax(seir_res['I']))})\n")
        fh.write(f"final susceptible = {seir_res['S'][-1]:.2f}\n")
        fh.write(f"final recovered = {seir_res['R'][-1]:.2f}\n")
    sections.append(("Model fit assessment", lines))


def run_isolation(viz, cfg, sections):
    """Seven-state isolation model with and without isolation of susceptibles."""
    base = cfg["isolation_seir"]
    no_iso = IsolationSEIRModel(dict(base, q=0.0))
    no_iso.solve_ode()
    with_iso = IsolationSEIRModel(base)
    with_iso.solve_ode()

    def as_dict(model):
        return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
                "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R}

    viz.plot_isolation_comparison(as_dict(no_iso), as_dict(with_iso),
                                  os.path.join(IMAGE_DIR, "isolation_comparison.png"))
    n_pop = base["N"]
    lines = [
        f"peak infectious without isolation = {no_iso.I.max():.1f} (day {int(np.argmax(no_iso.I))})",
        f"peak infectious with isolation    = {with_iso.I.max():.1f} (day {int(np.argmax(with_iso.I))})",
        f"ever infected without isolation   = {n_pop - no_iso.S[-1] - no_iso.Sq[-1]:.1f}",
        f"ever infected with isolation      = {n_pop - with_iso.S[-1] - with_iso.Sq[-1]:.1f}",
        f"isolated susceptibles at end      = {with_iso.Sq[-1]:.1f}",
    ]
    lines.extend(check_result_consistency("Isolation SEIR (with isolation)",
                                          as_dict(with_iso), n_pop))
    sections.append(("Isolation mechanism analysis", lines))


def run_spatial(viz, cfg, sections):
    """Spatial Brownian simulation for several isolation strategies."""
    base = cfg["spatial"]
    strategies = {
        "no_isolation": {"v1": 0.0, "v2": 0.0},
        "isolation_default": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
        "strong_isolation": {"v1": 1.0, "v2": 1.0},
    }
    histories = {}
    stats = {}
    frame_snapshots = None
    for label, overrides in strategies.items():
        peaks, finals, peak_days = [], [], []
        for repeat in range(SPATIAL_REPEATS):
            record = (label == "isolation_default" and repeat == 0)
            model = SpatialBrownianModel(dict(base, seed=1000 + repeat, **overrides))
            res = model.run_simulation(record_snapshots=record)
            peaks.append(model.peak_infected)
            finals.append(model.final_size)
            peak_days.append(int(np.argmax(res["I"])))
            if repeat == 0:
                histories[label] = res
            if record:
                frame_snapshots = model.snapshots
        stats[label] = {"peak": float(np.mean(peaks)), "final": float(np.mean(finals)),
                        "peak_day": float(np.mean(peak_days))}

    viz.plot_spatial_timeseries(histories, os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png"),
                                base["num_individuals"])
    if frame_snapshots:
        grid = base["grid_size"]
        for snap in frame_snapshots[::FRAME_INTERVAL]:
            path = os.path.join(FRAME_DIR, f"frame_{snap['day']}.png")
            viz.plot_spatial_frame(snap, path, grid, f"Spatial spread, day {snap['day']}")

    lines = []
    for label, values in stats.items():
        lines.append(f"{label:<20} mean peak infectious = {values['peak']:.1f}; "
                     f"mean ever infected = {values['final']:.1f}; mean peak day = {values['peak_day']:.1f}")
    base_peak = stats["no_isolation"]["peak"]
    for label in ("isolation_default", "strong_isolation"):
        if base_peak > 0:
            reduction = 100.0 * (base_peak - stats[label]["peak"]) / base_peak
            lines.append(f"inhibition of peak by {label}: {reduction:.1f}%")
    sections.append(("Spatial Brownian transmission analysis", lines))


def run_real_data(viz, cfg, notes, sections):
    """Load Hubei data, estimate parameters and compare model predictions."""
    real = cfg["real_data"]
    estimation = cfg["estimation"]
    processor = DataProcessor(log_path=os.path.join(PROCESSED_DIR, "column_mapping.log"))
    if not processor.load_raw_data(EPIDEMIC_DATA_PATH):
        message = f"could not load {EPIDEMIC_DATA_PATH}; real-data stages were skipped"
        logger.warning(message)
        notes.append(message)
        sections.append(("Data validation and consistency checks", [message]))
        return None

    lines = [f"column mapping accuracy: {processor.column_mapper.mappingAccuracy:.0%}"]
    lines.extend(f"integrity issue: {issue}" for issue in processor.integrity_issues)
    if not processor.integrity_issues:
        lines.append("integrity check: no issues found")
    processor.save_raw_csv(os.path.join(DATA_DIR, "raw_epidemic_data.csv"))
    series = processor.preprocess(real["population"], real["incubation_days"])
    processor.save_processed(PROCESSED_DIR)
    sections.append(("Data validation and consistency checks", lines))

    estimator = ParameterEstimator(method=estimation["method"],
                                   convergenceTolerance=estimation["convergence_tolerance"])
    sir_fit = estimator.fit_sir(series, real["population"])
    seir_fit = estimator.fit_seir(series, real["population"])
    write_estimation_report([sir_fit, seir_fit],
                            os.path.join(RESULT_DIR, "parameter_estimation.txt"),
                            estimation["method"], estimation["convergence_tolerance"])

    observed = series["I"].to_numpy(dtype=float)
    n_days = len(observed)
    predictions = {
        "SIR (fitted)": _prediction(sir_fit, "I", n_days),
        "SEIR (fitted)": _prediction(seir_fit, "I", n_days),
        "persistence baseline": np.concatenate([[observed[0]], observed[:-1]]),
    }
    errors = compare_models(observed, predictions, os.path.join(RESULT_DIR, "model_comparison.txt"))
    viz.plot_fit(observed, predictions, os.path.join(IMAGE_DIR, "real_data_fit.png"))

    fit_lines = []
    for fit in (sir_fit, seir_fit):
        values = ", ".join(f"{r.parameterName}={r.fittedValue:.4g}" for r in fit["results"])
        fit_lines.append(f"{fit['model']}: {values}; RMSE = {fit['rmse']:.4g}; converged = {fit['success']}")
    sections.insert(1, ("Parameter estimation results", fit_lines))

    error_lines = [f"{e.modelName}: MSE = {e.MSE:.4f}, MAE = {e.MAE:.4f}" for e in errors]
    sections.append(("Prediction accuracy analysis", error_lines))
    return {"sir": sir_fit, "seir": seir_fit, "errors": errors}


def _prediction(fit, key, n_days):
    prediction = fit.get("prediction")
    if prediction is None or key not in prediction:
        return np.full(n_days, np.nan)
    return np.asarray(prediction[key], dtype=float)


def run_sensitivity(cfg, notes, sections):
    """One-at-a-time sensitivity analysis for SIR and SEIR outputs."""
    analyzer = SensitivityAnalyzer(perturbationRatio=0.1)
    results, rows = analyzer.analyze(cfg["sir"], cfg["seir"])
    SensitivityAnalyzer.write_csv(rows, os.path.join(RESULT_DIR, "sensitivity_analysis.csv"))
    SensitivityAnalyzer.write_summary(results, os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt"),
                                      analyzer.perturbationRatio)
    lines = []
    for metric in sorted({r.outputMetric for r in results}):
        subset = sorted((r for r in results if r.outputMetric == metric),
                        key=lambda r: abs(r.impactValue), reverse=True)
        if subset:
            lines.append(f"{metric}: most influential = {subset[0].parameterName} "
                         f"(elasticity {subset[0].impactValue:+.3f})")
    sections.append(("Sensitivity analysis results", lines))


def run_latent_comparison(cfg, sections):
    """Infectiousness during the latent period: with versus without."""
    comparison = LatentPeriodComparison(cfg["seir"],
                                        os.path.join(RESULT_DIR, "latent_period_comparison.txt"))
    summaries = comparison.run()
    lines = [f"{label}: peak infected = {m['peak_infected']:.1f}, final size = {m['final_size']:.1f}"
             for label, m in summaries.items()]
    sections.append(("Latent period comparison", lines))


def main(argv=None):
    """Run the complete project pipeline and return an exit status."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_output_dirs()
    cfg = load_config()
    save_config(cfg, MODEL_CONFIG_PATH)

    viz = Visualizer(dpi=150, outputFormat="png")
    notes = []
    sections = []

    run_stage("classic models", run_classic_models, notes, viz, cfg, sections)
    run_stage("isolation model", run_isolation, notes, viz, cfg, sections)
    run_stage("spatial model", run_spatial, notes, viz, cfg, sections)
    run_stage("real data", run_real_data, notes, viz, cfg, notes, sections)
    run_stage("sensitivity analysis", run_sensitivity, notes, cfg, notes, sections)
    run_stage("latent period comparison", run_latent_comparison, notes, cfg, sections)

    conclusions = []
    if any(name == "Prediction accuracy analysis" for name, _ in sections):
        conclusions.append("Model comparison conclusions: see results/model_comparison.txt for the ranking "
                           "of SIR, SEIR and the persistence baseline by MSE and MAE.")
    conclusions.append("Isolation strategies reduce the infectious peak; see sections above.")
    sections.append(("Model comparison conclusions", conclusions))
    sections.append(("Notes and failures", notes if notes else ["no failures"]))

    report = ReportDocument(os.path.join(REPORT_DIR, "analysis_summary.txt"),
                            "Analysis summary: Markov chains and Brownian motion in infectious disease models")
    report.write(sections)
    logger.info("Pipeline finished; outputs written to %s", os.path.dirname(IMAGE_DIR))
    return 0


if __name__ == "__main__":
    sys.exit(main())
