"""Program entry point: runs every model, the data pipeline, evaluation and reporting.

Usage:
    python src/main.py

All outputs are written under the project's ``output`` directory.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

import config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_model_predictions,
    predict_fitted_models,
    run_latent_period_comparison,
    run_sensitivity_analysis,
    run_spatial_isolation_analysis,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import estimate_all, write_parameter_estimation  # noqa: E402
from reporting import write_analysis_summary  # noqa: E402
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frame,
)

LOGGER = logging.getLogger("epidemic")
FRAME_INTERVAL = 5


def setup_logging() -> None:
    """Configure console logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _stage(name, func, *args, **kwargs):
    """Run one pipeline stage; log failures so the other stages still run."""
    LOGGER.info("==== %s ====", name)
    try:
        return func(*args, **kwargs)
    except Exception:  # keep the program running; the error is logged with traceback
        LOGGER.exception("stage '%s' failed", name)
        return None


# ------------------------------------------------------------------ classic
def demonstrate_sir_edge_cases() -> None:
    """Show that invalid SIR inputs are rejected with clear messages."""
    cases = {
        "gamma = 0": {"gamma": 0.0},
        "negative beta": {"beta": -0.05},
        "negative population": {"N": -10},
        "inconsistent initial conditions": {"S0": 9000},
        "zero simulation days": {"days": 0},
        "time step above one day": {"dt": 2.0},
    }
    for label, override in cases.items():
        try:
            SIRModel({**config.DEFAULT_CONFIG["sir"], **override}).run_simulation()
        except ValueError as exc:
            LOGGER.info("edge case '%s' rejected: %s", label, exc)
        else:
            LOGGER.warning("edge case '%s' was not rejected", label)


def write_seir_summary(result: dict, model: SEIRModel, path) -> None:
    """Write key SEIR results to output/data/seir_summary.txt."""
    infected = result["I"]
    peak = int(np.argmax(infected))
    lines = [
        "SEIR model summary",
        "==================",
        f"N = {model.N:.0f}",
        f"beta = {model.beta}",
        f"sigma = {model.sigma}",
        f"gamma = {model.gamma}",
        f"contact rate r = {model.r}",
        f"latent infectiousness = {model.latent_infectiousness}",
        f"basic reproduction number R0 = {model.R0_basic:.4f}",
        f"peak infectious = {infected[peak]:.2f} on day {peak}",
        f"final susceptible = {result['S'][-1]:.2f}",
        f"final recovered = {result['R'][-1]:.2f}",
    ]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_classic_models(defaults: dict) -> dict:
    """SI, SIR and SEIR simulations with their figures."""
    si_result = SIModel(defaults["si"]).run_simulation()
    plot_si(si_result, config.IMAGES_DIR / "SI_model_result.png")

    demonstrate_sir_edge_cases()
    sir_model = SIRModel(defaults["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, config.IMAGES_DIR / "SIR_model_result.png")

    seir_model = SEIRModel(defaults["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, config.IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_result, seir_model, config.PROCESSED_DIR / "seir_summary.txt")
    return {
        "si": si_result,
        "sir": sir_result,
        "sir_R0": sir_model.basic_reproduction_number,
        "seir": seir_result,
        "seir_R0": seir_model.R0_basic,
    }


# --------------------------------------------------------------- real data
def run_data_pipeline(defaults: dict) -> dict | None:
    """Load the workbook, derive compartments, estimate parameters and compare models."""
    data_cfg = defaults["data"]
    processor = DataProcessor()
    if not processor.load_raw_data(config.EPIDEMIC_XLSX):
        LOGGER.error("real-data pipeline skipped: could not load %s", config.EPIDEMIC_XLSX)
        return None
    LOGGER.info("column mapping accuracy: %.0f%%", 100 * processor.mapping_accuracy)
    issues = processor.validate_data()
    population = float(data_cfg["population"])
    table = processor.compute_compartments(population, data_cfg["latent_days"])
    processor.save_compartments(table, config.PROCESSED_DIR)
    processor.save_csv(table, config.PROCESSED_DIR / "compartments.csv")

    t = np.arange(len(table), dtype=float)
    observed = {
        "E": table["E"].to_numpy(dtype=float),
        "I": table["I"].to_numpy(dtype=float),
        "R": table["R"].to_numpy(dtype=float),
    }
    fits = estimate_all(t, observed["E"], observed["I"], observed["R"], population,
                        method=data_cfg["estimation_method"])
    write_parameter_estimation(fits, config.RESULTS_DIR / "parameter_estimation.txt")
    predictions = predict_fitted_models(fits, observed, population)
    metrics = compare_model_predictions(t, observed["I"], predictions,
                                        config.RESULTS_DIR / "model_comparison.txt")
    return {
        "fits": fits,
        "metrics": metrics,
        "issues": issues,
        "mapping": processor.match_log,
        "mapping_accuracy": processor.mapping_accuracy,
        "table": table,
    }


# ---------------------------------------------------------------- isolation
def _state_arrays(model: IsolationSEIRModel) -> dict:
    keys = ("S", "E", "I", "R", "Sq", "Eq", "H")
    arrays = {key: getattr(model, key) for key in keys}
    arrays["time"] = model.time
    return arrays


def run_isolation_model(iso_cfg: dict) -> dict:
    """Compare the isolation SEIR model with and without isolation (q = 0)."""
    baseline = IsolationSEIRModel({**iso_cfg, "q": 0.0})
    baseline.solve_ode()
    isolated = IsolationSEIRModel(iso_cfg)
    isolated.solve_ode()
    base_arrays = _state_arrays(baseline)
    iso_arrays = _state_arrays(isolated)
    plot_isolation_comparison(base_arrays, iso_arrays,
                              config.IMAGES_DIR / "isolation_comparison.png")
    return {
        "baseline_peak": float(np.max(baseline.I)),
        "isolated_peak": float(np.max(isolated.I)),
        "baseline_final_R": float(baseline.R[-1]),
        "isolated_final_R": float(isolated.R[-1]),
        "isolated_max_Sq": float(np.max(isolated.Sq)),
    }


# ------------------------------------------------------------------ spatial
def run_spatial_model(spatial_cfg: dict) -> dict:
    """Spatial Brownian simulation with frames, time series and strategy analysis."""
    def save_frame(day, model):
        if day % FRAME_INTERVAL == 0:
            save_spatial_frame(model, day, config.FRAMES_DIR / f"frame_{day}.png")

    model = SpatialBrownianModel(spatial_cfg)
    result = model.run_simulation(callback=save_frame)
    plot_spatial_timeseries(result, config.IMAGES_DIR / "spatial_brownian_timeseries.png")

    no_iso_cfg = {**spatial_cfg, "v1": 0.0, "v2": 0.0}
    no_iso = SpatialBrownianModel(no_iso_cfg).run_simulation()
    strategies = run_spatial_isolation_analysis(
        spatial_cfg, config.RESULTS_DIR / "spatial_isolation_strategies.csv", repeats=2
    )
    return {"isolated": result, "no_isolation": no_iso, "strategies": strategies}


# --------------------------------------------------------------- evaluation
def run_evaluation(defaults: dict) -> dict:
    """Sensitivity analysis and the latent-period infectiousness comparison."""
    sensitivity = run_sensitivity_analysis(
        config.RESULTS_DIR / "sensitivity_analysis.csv",
        config.RESULTS_DIR / "sensitivity_analysis_summary.txt",
    )
    latent = run_latent_period_comparison(
        config.RESULTS_DIR / "latent_period_comparison.txt", defaults["seir"]
    )
    return {"sensitivity": sensitivity, "latent": latent}


# ------------------------------------------------------------------- report
def _classic_lines(classic: dict | None) -> list[str]:
    if not classic:
        return ["Classic model results unavailable (see log)."]
    sir = classic["sir"]
    seir = classic["seir"]
    return [
        f"SIR: R0 = beta/gamma = {classic['sir_R0']:.3f}; peak infectious "
        f"{float(np.max(sir['I'])):.1f} on day {int(np.argmax(sir['I']))}; "
        f"final recovered {sir['R'][-1]:.1f} of {sir['R'][0] + sir['S'][0] + sir['I'][0]:.0f}.",
        f"SEIR: R0 = {classic['seir_R0']:.3f}; peak infectious "
        f"{float(np.max(seir['I'])):.1f} on day {int(np.argmax(seir['I']))}.",
        "Both deterministic models conserve total population (see seir_summary.txt).",
    ]


def _estimation_lines(data_summary: dict | None) -> list[str]:
    if not data_summary:
        return ["Real-data estimation unavailable (data file missing or unreadable)."]
    lines = [f"Column mapping accuracy: {data_summary['mapping_accuracy']:.0%}"]
    for name, res in data_summary["fits"].items():
        params = ", ".join(f"{k}={v:.4g}" for k, v in res["parameters"].items())
        lines.append(f"{name}: {params}; RMSE={res['rmse']:.4g}; MAE={res['mae']:.4g}")
    for issue in data_summary["issues"]:
        lines.append(f"data check: {issue}")
    return lines


def _accuracy_lines(data_summary: dict | None) -> list[str]:
    if not data_summary or not data_summary["metrics"]:
        return ["Prediction accuracy unavailable."]
    return [f"{name}: MSE={m['MSE']:.4g}, MAE={m['MAE']:.4g}"
            for name, m in data_summary["metrics"].items()]


def _sensitivity_lines(evaluation: dict | None) -> list[str]:
    if not evaluation:
        return ["Sensitivity analysis unavailable."]
    df = evaluation["sensitivity"]
    perturbed = df[df["factor"] != 1.0]
    ranking = (perturbed.assign(a=perturbed["final_size_sensitivity"].abs())
               .groupby(["model", "parameter"])["a"].mean()
               .sort_values(ascending=False))
    return [f"{model} {param}: mean |final size sensitivity| = {value:.3f}"
            for (model, param), value in ranking.items()]


def _comparison_lines(data_summary: dict | None, classic: dict | None,
                      evaluation: dict | None, isolation: dict | None,
                      spatial: dict | None) -> list[str]:
    lines = []
    if data_summary and data_summary["metrics"]:
        best = min(data_summary["metrics"], key=lambda k: data_summary["metrics"][k]["MSE"])
        lines.append(f"Best model on real data (lowest MSE): {best}.")
    if evaluation and evaluation.get("latent"):
        rows = evaluation["latent"]
        lines.append(
            f"Incubation-period infectiousness raises R0 from {rows[0]['basic_R0']:.3f} "
            f"to {rows[-1]['basic_R0']:.3f}."
        )
    if isolation:
        lines.append(
            f"Isolation lowers the SEIR-with-isolation peak from "
            f"{isolation['baseline_peak']:.1f} to {isolation['isolated_peak']:.1f}."
        )
    if spatial:
        iso_total = float(spatial["isolated"]["I"].max())
        no_iso_total = float(spatial["no_isolation"]["I"].max())
        lines.append(
            f"Spatial model peak infectious: {no_iso_total:.0f} without isolation, "
            f"{iso_total:.0f} with isolation."
        )
    return lines or ["No comparison conclusions available."]


def write_report(classic, data_summary, evaluation, isolation, spatial) -> Path:
    """Write output/reports/analysis_summary.txt."""
    sections = [
        ("1. Model fit assessment", _classic_lines(classic)),
        ("2. Parameter estimation results", _estimation_lines(data_summary)),
        ("3. Prediction accuracy analysis", _accuracy_lines(data_summary)),
        ("4. Sensitivity analysis results", _sensitivity_lines(evaluation)),
        ("5. Model comparison conclusions",
         _comparison_lines(data_summary, classic, evaluation, isolation, spatial)),
    ]
    return write_analysis_summary(config.REPORTS_DIR / "analysis_summary.txt", sections)


# ------------------------------------------------------------------- main
def main(argv=None) -> int:
    """Run the whole program. Returns a process exit code."""
    setup_logging()
    config.ensure_output_dirs()
    if not config.MODEL_PARAMETERS_JSON.exists():
        config.save_json(config.DEFAULT_CONFIG, config.MODEL_PARAMETERS_JSON)
    defaults = config.load_config()

    classic = _stage("classic models", run_classic_models, defaults)
    data_summary = _stage("real data pipeline", run_data_pipeline, defaults)
    isolation = _stage("isolation SEIR", run_isolation_model, defaults["isolation_seir"])
    spatial = _stage("spatial Brownian model", run_spatial_model, defaults["spatial"])
    evaluation = _stage("evaluation", run_evaluation, defaults)
    _stage("analysis report", write_report, classic, data_summary, evaluation,
           isolation, spatial)
    LOGGER.info("done; outputs written to %s", config.OUTPUT_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
