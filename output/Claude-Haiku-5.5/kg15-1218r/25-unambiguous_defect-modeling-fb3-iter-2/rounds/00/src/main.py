"""Command-line entry point: runs all models, analyses and writes all outputs.

Usage (from the project root):
    python src/main.py [--data data/epidemic_data.xlsx] [--output output]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import DATA_FILE, CONFIG_FILE, OUTPUT_DIR, load_config, save_config  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (compare_predictions, isolation_effect_summary,  # noqa: E402
                              latent_period_comparison, run_isolation_scenarios,
                              sensitivity_analysis, spatial_isolation_comparison,
                              write_latent_period_comparison, write_model_comparison,
                              write_sensitivity_results, epidemic_metrics)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (fit_seir, fit_sir, simulate_seir,  # noqa: E402
                                  simulate_sir, write_parameter_estimation)
from visualization import (plot_isolation_comparison, plot_real_data_fit,  # noqa: E402
                           plot_seir_result, plot_si_result, plot_sir_result,
                           plot_spatial_frame, plot_spatial_timeseries)

LOGGER = logging.getLogger("main")


class OutputLayout:
    """Creates and exposes the output directory structure."""

    def __init__(self, root):
        self.root = Path(root)
        self.images = self.root / "images"
        self.frames = self.images / "spatial_spread_frames"
        self.data = self.root / "data"
        self.results = self.root / "results"
        self.reports = self.root / "reports"
        for directory in (self.images, self.frames, self.data,
                          self.results, self.reports):
            directory.mkdir(parents=True, exist_ok=True)


def run_step(name: str, status: dict, func, *args, **kwargs):
    """Run one pipeline step; record its status and never let it crash the run."""
    start = time.perf_counter()
    try:
        result = func(*args, **kwargs)
        status[name] = f"OK ({time.perf_counter() - start:.2f} s)"
        return result
    except Exception as exc:  # keep the pipeline going on any failure
        LOGGER.exception("Step '%s' failed", name)
        status[name] = f"FAILED: {exc}"
        return None


# --------------------------------------------------------------- classic models
def _run_si(cfg, layout):
    result = SIModel(cfg["SI"]).run_simulation()
    plot_si_result(result, layout.images / "SI_model_result.png")
    return result


def _run_sir(cfg, layout):
    edge_notes = []
    edge_cases = [("zero recovery rate", {"gamma": 0.0}),
                  ("negative transmission rate", {"beta": -0.05})]
    for label, override in edge_cases:
        try:
            SIRModel({**cfg["SIR"], **override}).run_simulation()
            edge_notes.append(f"{label}: accepted")
        except ValueError as exc:
            LOGGER.warning("Edge case '%s' rejected safely: %s", label, exc)
            edge_notes.append(f"{label}: rejected ({exc})")
    model = SIRModel(cfg["SIR"])
    result = model.run_simulation()
    plot_sir_result(result, layout.images / "SIR_model_result.png")
    return {"result": result, "R0": model.basic_reproduction_number,
            "edge_notes": edge_notes}


def _run_seir(cfg, layout):
    model = SEIRModel(cfg["SEIR"])
    result = model.run_simulation()
    plot_seir_result(result, layout.images / "SEIR_model_result.png")
    metrics = epidemic_metrics(result["time"], result["I"], result["R"], model.N)
    lines = ["SEIR model summary", "=" * 30,
             f"N={model.N}, beta={model.beta}, sigma={model.sigma}, "
             f"gamma={model.gamma}, r={model.contact_rate}",
             f"R0_basic={result['R0_basic']:.4f}",
             f"Peak infectious={metrics['peak_infectious']:.2f} "
             f"at day {metrics['peak_day']:.0f}",
             f"Final size={metrics['final_size'] * 100:.2f}%",
             f"Final S={result['S'][-1]:.2f}, E={result['E'][-1]:.2f}, "
             f"I={result['I'][-1]:.2f}, R={result['R'][-1]:.2f}"]
    (layout.data / "seir_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"result": result, "metrics": metrics, "R0": result["R0_basic"],
            "N": model.N}


# ------------------------------------------------------------------ real data
def _load_real_data(processor: DataProcessor, data_path: Path):
    if not processor.load_raw_data(data_path):
        raise RuntimeError(f"could not load {data_path}")
    return True


def _preprocess(processor: DataProcessor, cfg, layout):
    real = cfg["real_data"]
    processed = processor.preprocess(population=real["population"],
                                     latent_days=int(real["latent_days"]))
    processor.write_compartment_files(processed, layout.data)
    return processed


def _estimate(processed, cfg, layout, source_info):
    population = cfg["real_data"]["population"]
    dt = cfg["real_data"]["fit_dt"]
    sir_fit = fit_sir(processed, population, dt)
    seir_fit = fit_seir(processed, population, dt)
    write_parameter_estimation([sir_fit, seir_fit],
                               layout.results / "parameter_estimation.txt", source_info)
    return sir_fit, seir_fit


def _compare(processed, sir_fit, seir_fit, cfg, layout):
    population = cfg["real_data"]["population"]
    dt = cfg["real_data"]["fit_dt"]
    sir_pred = simulate_sir({"beta": sir_fit.value_of("beta"),
                             "gamma": sir_fit.value_of("gamma")}, processed, population, dt)
    seir_pred = simulate_seir({"beta_eff": seir_fit.value_of("beta_eff"),
                               "sigma": seir_fit.value_of("sigma"),
                               "gamma": seir_fit.value_of("gamma")},
                              processed, population, dt)
    rows = compare_predictions(processed, sir_pred, seir_pred,
                               processed["I"].to_numpy(float),
                               processed["R"].to_numpy(float))
    notes = ["Observed series: active confirmed cases (I) and cumulative removed (R)."]
    write_model_comparison(rows, layout.results / "model_comparison.txt", notes)
    plot_real_data_fit(processed["date"], processed["I"].to_numpy(float),
                       sir_pred["I"], seir_pred["I"],
                       layout.images / "real_data_fit.png")
    return rows


# --------------------------------------------------------------- analysis steps
def _sensitivity(cfg, layout):
    perturbation = float(cfg["Sensitivity"]["perturbation"])
    df = sensitivity_analysis(cfg["SEIR"], perturbation)
    return write_sensitivity_results(df, layout.results / "sensitivity_analysis.csv",
                                     layout.results / "sensitivity_analysis_summary.txt",
                                     perturbation)


def _latent(cfg, layout):
    rows = latent_period_comparison(cfg["SEIR"], cfg["Latent"]["latent_infectiousness"])
    write_latent_period_comparison(rows, layout.results / "latent_period_comparison.txt")
    return rows


def _isolation(cfg, layout):
    curves = run_isolation_scenarios(cfg["IsolationSEIR"], cfg["IsolationSEIR"]["enhanced_q"])
    plot_isolation_comparison(curves, layout.images / "isolation_comparison.png")
    return isolation_effect_summary(curves)


def _spatial(cfg, layout):
    spatial_cfg = cfg["SpatialBrownian"]
    seeds = [int(s) for s in cfg["Seeds"]]
    effect = spatial_isolation_comparison(spatial_cfg, seeds)
    run = SpatialBrownianModel(spatial_cfg).run_simulation(record_positions=True)
    plot_spatial_timeseries(run, layout.images / "spatial_brownian_timeseries.png")
    interval = max(1, int(spatial_cfg.get("frame_interval", 10)))
    grid = spatial_cfg["grid_size"]
    for step, time_value in enumerate(run["time"]):
        if step % interval == 0 or step == len(run["time"]) - 1:
            plot_spatial_frame(run["positions"][step], run["states"][step],
                               run["isolation_flags"][step], grid, time_value,
                               layout.frames / f"frame_{int(round(time_value))}.png")
    return effect


# ------------------------------------------------------------------ reporting
def build_report(summary: dict, status: dict) -> str:
    """Assemble the analysis summary text."""
    lines = ["Analysis summary", "=" * 40,
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]

    lines.append("1. Model fit assessment")
    if summary.get("si"):
        lines.append(f"  SI final infectious count: {summary['si']['I'][-1]:.1f}")
    if summary.get("sir"):
        lines.append(f"  SIR basic reproduction number: {summary['sir']['R0']:.3f}")
        for note in summary["sir"]["edge_notes"]:
            lines.append(f"  Edge case - {note}")
    if summary.get("seir"):
        lines.append(f"  SEIR R0 (beta*r/gamma): {summary['seir']['R0']:.3f}")
        lines.append(f"  SEIR peak infectious: {summary['seir']['metrics']['peak_infectious']:.1f}")
    lines.append("")

    lines.append("2. Parameter estimation (real data)")
    if summary.get("fits"):
        sir_fit, seir_fit = summary["fits"]
        for fit in (sir_fit, seir_fit):
            params = ", ".join(f"{p.name}={p.value:.4f}+/-{p.error:.4f}"
                               for p in fit.parameters)
            lines.append(f"  {fit.model}: {params} (converged={fit.convergence_status})")
    else:
        lines.append("  not available")
    lines.append("")

    lines.append("3. Prediction accuracy")
    for row in summary.get("comparison", []):
        lines.append(f"  {row['model']} [{row['series']}]: MSE={row['mse']:.2f}, "
                     f"MAE={row['mae']:.2f}")
    if not summary.get("comparison"):
        lines.append("  not available")
    lines.append("")

    lines.append("4. Sensitivity analysis")
    for name, entry in (summary.get("sensitivity") or {}).items():
        lines.append(f"  {name}: peak index={entry['peak_infectious']:.3f}, "
                     f"final size index={entry['final_size']:.3f}")
    lines.append("")

    lines.append("5. Model comparison conclusions")
    for row in summary.get("latent", []):
        lines.append(f"  {row['label']}: final size={row['final_size'] * 100:.2f}%")
    for line in summary.get("isolation", []):
        lines.append(f"  Isolation: {line}")
    for label, values in (summary.get("spatial") or {}).items():
        lines.append(f"  Spatial {label}: peak={values['peak_infectious']:.1f}, "
                     f"final attack rate={values['final_attack_rate'] * 100:.2f}%")
    lines.append("")

    lines.append("6. Data integrity")
    issues = summary.get("issues") or []
    lines += [f"  - {issue}" for issue in issues] or ["  no issues detected"]
    lines.append("")

    lines.append("7. Pipeline status")
    for name, state in status.items():
        lines.append(f"  {name}: {state}")
    return "\n".join(lines) + "\n"


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Infectious disease model pipeline")
    parser.add_argument("--data", default=str(DATA_FILE), help="Excel data file")
    parser.add_argument("--output", default=str(OUTPUT_DIR), help="output directory")
    parser.add_argument("--config", default=str(CONFIG_FILE), help="JSON config file")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    """Run the whole pipeline. Returns 0 when every step succeeded, 1 otherwise."""
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config_path = Path(args.config)
    cfg = load_config(config_path)
    save_config(cfg, config_path)
    layout = OutputLayout(args.output)
    status: dict = {}
    summary: dict = {}

    summary["si"] = run_step("SI model", status, _run_si, cfg, layout)
    summary["sir"] = run_step("SIR model", status, _run_sir, cfg, layout)
    summary["seir"] = run_step("SEIR model", status, _run_seir, cfg, layout)

    processor = DataProcessor()
    data_path = Path(args.data)
    loaded = run_step("Load real data", status, _load_real_data, processor, data_path)
    if loaded:
        summary["issues"] = processor.validate_integrity()
        processed = run_step("Preprocess real data", status, _preprocess,
                             processor, cfg, layout)
        if processed is not None:
            fits = run_step("Parameter estimation", status, _estimate, processed, cfg,
                            layout, {"Data source": data_path,
                                     "Population N": cfg["real_data"]["population"],
                                     "Observations (days)": len(processed)})
            summary["fits"] = fits
            if fits is not None:
                summary["comparison"] = run_step("Model comparison", status, _compare,
                                                 processed, fits[0], fits[1], cfg, layout)
    else:
        summary["issues"] = ["real data could not be loaded"]

    summary["latent"] = run_step("Latent period comparison", status, _latent, cfg, layout)
    summary["sensitivity"] = run_step("Sensitivity analysis", status, _sensitivity,
                                      cfg, layout)
    summary["isolation"] = run_step("Isolation model", status, _isolation, cfg, layout)
    summary["spatial"] = run_step("Spatial Brownian model", status, _spatial, cfg, layout)

    report = build_report(summary, status)
    (layout.reports / "analysis_summary.txt").write_text(report, encoding="utf-8")
    LOGGER.info("Pipeline finished; report written to %s",
                layout.reports / "analysis_summary.txt")
    return 0 if all(state.startswith("OK") for state in status.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
