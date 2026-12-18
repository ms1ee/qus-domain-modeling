"""Main entry point.

Runs the full project pipeline:
    1. classic SI, SIR and SEIR models (figures and SIR parameter validation),
    2. Hubei COVID-19 data processing, parameter estimation and model comparison,
    3. the seven-state isolation SEIR model with comparison figure,
    4. the spatial Brownian-motion model with animation frames,
    5. sensitivity analysis, latent-period comparison and the analysis report.

Usage:  python src/main.py [--data PATH] [--config PATH] [--frame-interval N]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from data_processing import DataProcessor  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
import model_evaluation as evaluation  # noqa: E402
import parameter_estimation as estimation  # noqa: E402
import project_config  # noqa: E402
import reporting  # noqa: E402
import visualization as viz  # noqa: E402

logger = logging.getLogger("epidemic")

ROOT_DIR = SRC_DIR.parent
DEFAULT_DATA_FILE = ROOT_DIR / "data" / "epidemic_data.xlsx"
DEFAULT_CONFIG_FILE = ROOT_DIR / "config" / "model_parameters.json"


def build_output_paths(root: Path) -> Dict[str, Path]:
    """Create the output directory structure of the PRD (section 5.5)."""
    out = root / "output"
    paths = {
        "output": out,
        "images": out / "images",
        "frames": out / "images" / "spatial_spread_frames",
        "data": out / "data",
        "results": out / "results",
        "reports": out / "reports",
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return paths


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Infectious disease Markov chain models")
    parser.add_argument("--data", default=str(DEFAULT_DATA_FILE), help="Excel data file (.xlsx)")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_FILE), help="JSON parameter file")
    parser.add_argument("--frame-interval", type=int, default=5,
                        help="days between spatial animation frames")
    return parser.parse_args(argv)


# ----------------------------------------------------------------- step 1
def step_si(params: dict, paths: Dict[str, Path]) -> List[str]:
    model = SIModel(params["si"])
    result = model.run_simulation()
    viz.plot_si_result(result, paths["images"] / "SI_model_result.png")
    return [
        f"N={model.N}, beta={model.transmission_rate}, r={model.contact_rate}",
        f"{model.days} days simulated; final I={result['I'][-1]:.1f}, final S={result['S'][-1]:.1f}",
        "Figure: images/SI_model_result.png",
    ]


def step_sir(params: dict, paths: Dict[str, Path]) -> List[str]:
    model = SIRModel(params["sir"])
    result = model.run_simulation()
    viz.plot_sir_result(result, model.basic_reproduction_number, paths["images"] / "SIR_model_result.png")
    peak = int(np.argmax(result["I"]))
    lines = [
        f"beta={model.beta}, gamma={model.gamma}, R0=beta/gamma={model.basic_reproduction_number:.3f}",
        f"Peak infectious {result['I'][peak]:.1f} on day {peak}; final R={result['R'][-1]:.1f}",
        "Figure: images/SIR_model_result.png",
        "Parameter validation checks (anomalous inputs are rejected with messages):",
    ]
    anomalies = (
        ("gamma = 0 (division by zero)", {"gamma": 0.0}),
        ("negative beta", {"beta": -0.05}),
        ("out-of-range gamma", {"gamma": 3.0}),
        ("abnormal initial conditions", {"S0": 5000}),
        ("incorrect time parameter", {"days": 0}),
        ("abnormal population", {"N": -10}),
    )
    for label, override in anomalies:
        try:
            SIRModel(override)
            lines.append(f"  {label}: NOT detected")
        except ValueError as exc:
            lines.append(f"  {label}: rejected -> {exc}")
    return lines


def step_seir(params: dict, paths: Dict[str, Path]) -> List[str]:
    model = SEIRModel(params["seir"])
    result = model.run_simulation()
    viz.plot_seir_result(result, paths["images"] / "SEIR_model_result.png")
    reporting.write_seir_summary(paths["data"] / "seir_summary.txt", result, model.config)
    return [
        f"R0 = beta*r/gamma = {result['R0_basic']:.3f}",
        f"Final recovered R={result['R'][-1]:.1f} of N={model.N}",
        "Figure: images/SEIR_model_result.png; summary: data/seir_summary.txt",
    ]


# ----------------------------------------------------------------- step 2
def step_real_data(state: dict, params: dict, paths: Dict[str, Path], data_file: Path) -> List[str]:
    processor = DataProcessor()
    if not processor.load_raw_data(data_file):
        state["processed"] = None
        return [f"Data file could not be loaded: {data_file}. Real-data modelling skipped."]
    lines = [f"Loaded {processor.row_count} rows x {processor.column_count} columns"]
    lines.append(f"Column mapping accuracy: {processor.mapping_accuracy * 100:.1f}%")
    lines.extend(processor.match_log)
    failures = [item for item in processor.validate_data() if not item["passed"]]
    lines.append(f"Validation checks failed: {len(failures)}")
    for item in failures:
        lines.append(f"  {item['checkType']}: {item['errorMessage']}")
    population = float(params["data"]["population"])
    processed = processor.preprocess(population)
    processor.save_processed(paths["data"])
    state["processed"] = processed
    state["population"] = population
    state["contact_rate"] = float(params["data"]["contact_rate"])
    lines.append(f"Processed {len(processed)} days; series written to data/s.txt, e.txt, i.txt, r.txt")
    return lines


def step_estimation(state: dict, paths: Dict[str, Path]) -> List[str]:
    processed = state.get("processed")
    if processed is None:
        return ["Skipped: no processed data."]
    fits = {}
    results = []
    fits["SIR"] = estimation.fit_sir(processed, state["population"])
    results.append(fits["SIR"])
    fits["SEIR"] = estimation.fit_seir(processed, state["population"], state["contact_rate"])
    results.append(fits["SEIR"])
    estimation.write_parameter_estimation(results, paths["results"] / "parameter_estimation.txt")
    state["fits"] = fits
    lines = []
    for res in results:
        params_text = ", ".join(f"{k}={v:.5g}" for k, v in res["parameters"].items())
        lines.append(f"{res['model']} ({res['method']}): {params_text}; RMSE(I)={res['rmse_I']:.1f}, RMSE(R)={res['rmse_R']:.1f}")
    return lines


def step_model_comparison(state: dict, paths: Dict[str, Path]) -> List[str]:
    processed = state.get("processed")
    fits = state.get("fits")
    if processed is None or not fits:
        return ["Skipped: parameter estimation unavailable."]
    rows = evaluation.compare_models(processed, state["population"], fits)
    evaluation.write_model_comparison(rows, paths["results"] / "model_comparison.txt")
    state["comparison_rows"] = rows
    return [
        f"{r['model']}: MSE(I)={r['mse_I']:.1f}, MAE(I)={r['mae_I']:.1f}, "
        f"MSE(R)={r['mse_R']:.1f}, MAE(R)={r['mae_R']:.1f}"
        for r in rows
    ]


# ----------------------------------------------------------------- step 3
def step_isolation(params: dict, paths: Dict[str, Path], state: dict) -> List[str]:
    iso_params = dict(params["isolation_seir"])
    model = IsolationSEIRModel(iso_params)
    model.solve_ode()
    baseline_params = dict(iso_params)
    baseline_params["q"] = 0.0
    baseline_params["lambda_val"] = 0.0
    baseline = IsolationSEIRModel(baseline_params)
    baseline.solve_ode()
    with_iso = {k: getattr(model, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    without_iso = {k: getattr(baseline, k) for k in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    viz.plot_isolation_comparison(model.time, with_iso, without_iso, model.N,
                                  paths["images"] / "isolation_comparison.png")
    peak_with = float(np.max(model.I))
    peak_without = float(np.max(baseline.I))
    reduction = (peak_without - peak_with) / peak_without * 100 if peak_without > 0 else 0.0
    final_with = model.N - model.S[-1]
    final_without = baseline.N - baseline.S[-1]
    state["isolation_metrics"] = {"peak_with": peak_with, "peak_without": peak_without}
    return [
        f"Peak infectious with isolation {peak_with:.1f} vs without {peak_without:.1f} "
        f"(reduction {reduction:.1f}%)",
        f"Cumulative infections with isolation {final_with:.1f} vs without {final_without:.1f}",
        f"Hospitalised at end (with isolation): {model.H[-1]:.1f}",
        "Figure: images/isolation_comparison.png",
    ]


# ----------------------------------------------------------------- step 4
def step_spatial(params: dict, paths: Dict[str, Path], frame_interval: int) -> List[str]:
    spatial_params = dict(params["spatial"])
    interval = max(1, int(frame_interval))

    def frame_callback(time_value: float, model: SpatialBrownianModel) -> None:
        day = int(round(time_value))
        if day % interval == 0:
            viz.save_spatial_frame(model.individuals, model.grid_size, day,
                                   paths["frames"] / f"frame_{day}.png")

    model = SpatialBrownianModel(spatial_params)
    with_iso = model.run_simulation(frame_callback=frame_callback)
    no_iso_params = dict(spatial_params)
    no_iso_params["v1"] = 0.0
    no_iso_params["v2"] = 0.0
    baseline = SpatialBrownianModel(no_iso_params)
    without_iso = baseline.run_simulation()
    viz.plot_spatial_timeseries(with_iso, without_iso, paths["images"] / "spatial_brownian_timeseries.png")
    peak_with = float(np.max(with_iso["I"]))
    peak_without = float(np.max(without_iso["I"]))
    return [
        f"{model.num_individuals} individuals on a {model.grid_size}x{model.grid_size} grid, "
        f"sigma={model.sigma}, threshold={model.transmission_distance_threshold}, beta={model.beta}",
        f"Final recovered with isolation {with_iso['R'][-1]:.0f}, without {without_iso['R'][-1]:.0f}",
        f"Peak infectious with isolation {peak_with:.0f}, without {peak_without:.0f}",
        f"Total isolated at end: {int(with_iso['isolated'][-1])}",
        f"Animation frames: images/spatial_spread_frames/ (every {interval} days)",
        "Figure: images/spatial_brownian_timeseries.png",
    ]


# ----------------------------------------------------------------- step 5
def step_evaluation(params: dict, paths: Dict[str, Path]) -> List[str]:
    seir_base = params["seir"]
    df, base_metrics = evaluation.sensitivity_analysis(seir_base)
    evaluation.write_sensitivity_csv(df, paths["results"] / "sensitivity_analysis.csv")
    evaluation.write_sensitivity_summary(df, base_metrics, paths["results"] / "sensitivity_analysis_summary.txt")
    rows = evaluation.latent_period_comparison(seir_base)
    evaluation.write_latent_period_comparison(rows, paths["results"] / "latent_period_comparison.txt")
    lines = [
        f"Sensitivity runs: {len(df)}; baseline peak {base_metrics['peak_infectious']:.1f}",
        "Latent-period comparison (peak infectious):",
    ]
    lines.extend(f"  {row['label']}: {row['peak_infectious']:.1f}" for row in rows)
    return lines


def write_report(paths: Dict[str, Path], sections: List) -> None:
    """Write output/reports/analysis_summary.txt."""
    reporting.write_analysis_summary(paths["reports"] / "analysis_summary.txt", sections)


def _run_section(sections: List, title: str, func, *args) -> object:
    """Run one pipeline step; record its report lines and keep going on failure."""
    try:
        result = func(*args)
        lines = result if isinstance(result, list) else []
    except Exception as exc:  # the pipeline must continue after a failing step
        logger.exception("Step '%s' failed", title)
        lines = [f"FAILED: {exc}"]
    sections.append((title, lines))
    return None


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    paths = build_output_paths(ROOT_DIR)
    config_path = Path(args.config)
    if not config_path.exists():
        project_config.write_parameters(config_path)
        logger.info("Default parameter file written to %s", config_path)
    try:
        params = project_config.load_parameters(config_path)
    except ValueError as exc:
        logger.error("%s; using built-in defaults", exc)
        params = project_config.default_parameters()

    sections: List = []
    state: dict = {}

    _run_section(sections, "1. SI model", step_si, params, paths)
    _run_section(sections, "2. SIR model", step_sir, params, paths)
    _run_section(sections, "3. SEIR model", step_seir, params, paths)
    _run_section(sections, "4. Real data processing (Hubei COVID-19)",
                 step_real_data, state, params, paths, Path(args.data))
    _run_section(sections, "5. Parameter estimation", step_estimation, state, paths)
    _run_section(sections, "6. Prediction accuracy comparison", step_model_comparison, state, paths)
    _run_section(sections, "7. Improved isolation SEIR model", step_isolation, params, paths, state)
    _run_section(sections, "8. Brownian motion spatial model", step_spatial, params, paths, args.frame_interval)
    _run_section(sections, "9. Sensitivity and latent-period analysis", step_evaluation, params, paths)

    fit_lines: List[str] = []
    if state.get("fits"):
        for name, res in state["fits"].items():
            fit_lines.append(f"{name}: converged={res['converged']}, method={res['method']}, "
                             f"RMSE(I)={res['rmse_I']:.1f}, RMSE(R)={res['rmse_R']:.1f}")
    rows = state.get("comparison_rows", [])
    if rows:
        best = min(rows, key=lambda r: r["mse_total"])
        conclusion = [f"Most accurate model on the real data: {best['model']} (average MSE {best['mse_total']:.1f})"]
    else:
        conclusion = ["Model comparison unavailable (real data not processed)."]
    iso = state.get("isolation_metrics")
    extra = []
    if iso:
        extra.append(f"Isolation reduces the infectious peak from {iso['peak_without']:.1f} to {iso['peak_with']:.1f}")
    sections.append(("10. Model fit and conclusions", fit_lines + conclusion + extra))

    write_report(paths, sections)
    logger.info("Analysis summary written to %s", paths["reports"] / "analysis_summary.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
