"""Main entry point: runs all models, the data pipeline, evaluation and
reporting, writing results under the output directory.

Usage:
    python src/main.py [--config FILE] [--data FILE] [--output DIR]
                       [--frame-interval N] [--skip-spatial]
"""

import argparse
import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import PROJECT_ROOT, load_parameters, save_parameters  # noqa: E402
from data_processing import DataProcessor  # noqa: E402
from file_utils import ensure_dir, write_lines  # noqa: E402
from latent_period_comparison import run_latent_period_comparison  # noqa: E402
from model_comparison import compare_models  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import (fit_seir, fit_si, fit_sir,  # noqa: E402
                                  write_estimation_report)
from reporting import write_analysis_summary, write_key_values  # noqa: E402
from sensitivity_analysis import run_sensitivity_analysis  # noqa: E402
from validation import check_data_integrity, check_result_consistency  # noqa: E402
from visualization import (plot_isolation_comparison,  # noqa: E402
                           plot_seir_result, plot_si_result,
                           plot_sir_result, plot_spatial_timeseries,
                           save_spatial_frame)

logger = logging.getLogger("main")


class OutputPaths:
    """Directory layout of the output folder."""

    def __init__(self, root):
        self.root = root
        self.images = os.path.join(root, "images")
        self.frames = os.path.join(self.images, "spatial_spread_frames")
        self.data = os.path.join(root, "data")
        self.results = os.path.join(root, "results")
        self.reports = os.path.join(root, "reports")

    def create(self):
        for folder in (self.images, self.frames, self.data, self.results,
                       self.reports):
            ensure_dir(folder)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Markov chain / Brownian motion infectious disease models")
    parser.add_argument("--config", default=None,
                        help="JSON file with model parameters")
    parser.add_argument("--data", default=None,
                        help="Excel file with Hubei COVID-19 data")
    parser.add_argument("--output", default=None, help="output directory")
    parser.add_argument("--frame-interval", type=int, default=1,
                        help="save a spatial frame every N days")
    parser.add_argument("--skip-spatial", action="store_true",
                        help="skip the spatial Brownian simulation")
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args(argv)


def _resolve_path(path):
    if os.path.isabs(path):
        return path
    return os.path.join(PROJECT_ROOT, path)


def _log_issues(issues):
    for issue in issues:
        logger.warning("consistency issue: %s", issue)


# ---------------------------------------------------------------- classic models

def run_si_model(params, paths, summary):
    model = SIModel(params["si"])
    result = model.run_simulation()
    _log_issues(check_result_consistency(result, ("S", "I"), model.N))
    plot_si_result(result, os.path.join(paths.images, "SI_model_result.png"))
    summary["SI model"] = [
        f"Days simulated: {model.days}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final infected: {result['I'][-1]:.2f}",
    ]


def check_unusual_sir_parameters():
    """Exercise unusual SIR parameters; invalid ones must raise ValueError."""
    lines = []
    cases = [
        ("gamma = 0 (no recovery)", {"gamma": 0.0}),
        ("beta < 0 (invalid)", {"beta": -0.05}),
        ("gamma < 0 (invalid)", {"gamma": -0.1}),
    ]
    for label, override in cases:
        cfg = dict(params_cache["sir"], **override)
        try:
            SIRModel(cfg).run_simulation()
            lines.append(f"{label}: accepted without crashing")
        except ValueError as exc:
            lines.append(f"{label}: rejected ({exc})")
    return lines


params_cache = {}


def run_sir_model(params, paths, summary):
    model = SIRModel(params["sir"])
    result = model.run_simulation()
    _log_issues(check_result_consistency(result, ("S", "I", "R"), model.N))
    plot_sir_result(result, os.path.join(paths.images, "SIR_model_result.png"))
    summary["SIR model"] = [
        f"Basic reproduction number R0 = beta/gamma = "
        f"{model.basic_reproduction_number:.4f}",
        f"Peak infected: {result['I'].max():.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
    ] + check_unusual_sir_parameters()


def run_seir_model(params, paths, summary):
    model = SEIRModel(params["seir"])
    result = model.run_simulation()
    _log_issues(check_result_consistency(result, ("S", "E", "I", "R"),
                                         model.N))
    plot_seir_result(result, os.path.join(paths.images, "SEIR_model_result.png"))
    peak = int(result["I"].argmax())
    write_key_values(
        os.path.join(paths.data, "seir_summary.txt"),
        "SEIR model summary",
        [
            ("Population N", model.N),
            ("Days simulated", model.days),
            ("Basic reproduction number", f"{result['R0_basic']:.4f}"),
            ("Peak infected", f"{result['I'][peak]:.2f}"),
            ("Peak day", f"{result['time'][peak]:.0f}"),
            ("Final epidemic size", f"{model.N - result['S'][-1]:.2f}"),
        ],
    )
    summary["SEIR model"] = [
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infected: {result['I'][peak]:.2f} on day {peak}",
        f"Final epidemic size: {model.N - result['S'][-1]:.2f}",
    ]


# --------------------------------------------------------------- data pipeline

def run_data_pipeline(params, paths, summary, context):
    data_cfg = params["data"]
    path = _resolve_path(data_cfg["path"])
    processor = DataProcessor()
    if not processor.load_raw_data(path):
        raise RuntimeError(f"unable to load data file {path}")
    write_lines(os.path.join(paths.data, "field_matching_log.txt"),
                processor.match_log)
    comp = processor.build_compartments(
        population=data_cfg["population"],
        incubation_days=data_cfg["incubation_days"])
    if comp is None:
        raise RuntimeError("could not compute S, E, I, R series")
    processor.save_processed_series(paths.data)
    _log_issues(check_data_integrity(processor.raw_data))
    context["arrays"] = {key: comp[key].to_numpy(dtype=float)
                         for key in ("S", "E", "I", "R")}
    summary["Data processing"] = [
        f"Source: {path}",
        f"Days loaded: {len(comp)}",
        f"Mean I(t) = {comp['I'].mean():.2f}, max I(t) = {comp['I'].max():.2f}",
        "Processed series written to output/data (s.txt, i.txt, r.txt, e.txt).",
    ]


def run_parameter_estimation(params, paths, summary, context):
    arrays = context.get("arrays")
    if arrays is None:
        raise RuntimeError("no observed data available")
    n_pop = float(params["data"]["population"])
    estimates = []
    for fit in (fit_si, fit_sir, fit_seir):
        try:
            estimates.append(fit(arrays, n_pop))
        except Exception as exc:
            logger.error("parameter fit %s failed: %s", fit.__name__, exc)
    context["estimates"] = estimates
    write_estimation_report(estimates,
                            os.path.join(paths.results,
                                         "parameter_estimation.txt"),
                            len(arrays["I"]), n_pop)
    body = []
    for est in estimates:
        body.append(f"{est['model']}: " + ", ".join(
            f"{k}={v:.4g}" for k, v in est["params"].items()))
        if "I" in est["metrics"]:
            body.append(f"  fit quality on I(t): R2 = "
                        f"{est['metrics']['I']['r2']:.4f}")
    summary["Parameter estimation"] = body


def run_model_comparison(params, paths, summary, context):
    arrays = context.get("arrays")
    estimates = context.get("estimates")
    if arrays is None or not estimates:
        raise RuntimeError("parameter estimates are required first")
    _, best = compare_models(arrays, estimates,
                             os.path.join(paths.results, "model_comparison.txt"))
    summary["Prediction accuracy and model comparison"] = [
        "Metrics (MSE, MAE, RMSE) are in results/model_comparison.txt.",
        f"Best model by MSE on I(t): {best}",
    ]


def run_sensitivity(params, paths, summary):
    lines = run_sensitivity_analysis(
        params["seir"],
        os.path.join(paths.results, "sensitivity_analysis.csv"),
        os.path.join(paths.results, "sensitivity_analysis_summary.txt"))
    summary["Sensitivity analysis"] = lines[3:]


def run_latent(params, paths, summary):
    rows = run_latent_period_comparison(
        params["seir"], os.path.join(paths.results,
                                     "latent_period_comparison.txt"))
    summary["Latent period infectiousness"] = [
        f"latent_infectivity={r['latent_infectivity']:.2f}: "
        f"final size {r['final_size']:.2f}, peak I {r['peak_infected']:.2f}"
        for r in rows]


# ------------------------------------------------------------ isolation model

def run_isolation(params, paths, summary):
    base = params["isolation_seir"]
    scenarios = {
        "Without isolation (q=0)": dict(base, q=0.0),
        f"Configured isolation (q={base['q']:g})": dict(base),
        "Enhanced isolation (q=1e-3)": dict(base, q=1e-3),
    }
    curves = {}
    body = []
    for label, cfg in scenarios.items():
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        curves[label] = {name: getattr(model, name)
                         for name in ("time", "S", "E", "I", "Sq", "Eq",
                                      "H", "R")}
        _log_issues(check_result_consistency(
            curves[label], ("S", "E", "I", "Sq", "Eq", "H", "R"), model.N))
        peak = int(np.argmax(model.I))
        body.append(f"{label}: peak I = {model.I[peak]:.2f} on day {peak}, "
                    f"final hospitalised-or-recovered = "
                    f"{model.R[-1]:.2f}, isolated at end = "
                    f"{model.Sq[-1] + model.Eq[-1]:.2f}")
    plot_isolation_comparison(curves,
                              os.path.join(paths.images,
                                           "isolation_comparison.png"))
    summary["Isolation mechanism"] = body


# ------------------------------------------------------------ spatial model

def run_spatial(params, paths, summary, frame_interval):
    cfg = params["spatial"]
    model = SpatialBrownianModel(cfg)
    grid = model.grid_size

    def on_step(day, current):
        if day % max(1, frame_interval) == 0:
            save_spatial_frame(current, day, paths.frames, grid)

    result = model.run_simulation(on_step=on_step)
    _log_issues(check_result_consistency(
        result, ("S", "E", "I", "R"), model.num_individuals))
    plot_spatial_timeseries(result,
                            os.path.join(paths.images,
                                         "spatial_brownian_timeseries.png"))
    control = SpatialBrownianModel(dict(cfg, isolation_enabled=False))
    control_result = control.run_simulation()
    summary["Spatial Brownian simulation"] = [
        f"Individuals: {model.num_individuals}, days: {model.days}",
        f"With isolation: peak I = {result['I'].max():.0f}, "
        f"final size = {model.num_individuals - result['S'][-1]:.0f}",
        f"Without isolation: peak I = {control_result['I'].max():.0f}, "
        f"final size = {control.num_individuals - control_result['S'][-1]:.0f}",
        "Frames saved to output/images/spatial_spread_frames/.",
    ]


# ------------------------------------------------------------------- driver

def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    params = load_parameters(args.config)
    params_cache.update(params)
    if args.data:
        params["data"]["path"] = args.data
    output_root = args.output or os.path.join(PROJECT_ROOT, "output")
    paths = OutputPaths(output_root)
    paths.create()
    save_parameters(params, os.path.join(output_root, "config_used.json"))

    summary = {}
    context = {}
    failures = []
    steps = [
        ("SI model", lambda: run_si_model(params, paths, summary)),
        ("SIR model", lambda: run_sir_model(params, paths, summary)),
        ("SEIR model", lambda: run_seir_model(params, paths, summary)),
        ("Data pipeline",
         lambda: run_data_pipeline(params, paths, summary, context)),
        ("Parameter estimation",
         lambda: run_parameter_estimation(params, paths, summary, context)),
        ("Model comparison",
         lambda: run_model_comparison(params, paths, summary, context)),
        ("Sensitivity analysis", lambda: run_sensitivity(params, paths, summary)),
        ("Latent period comparison", lambda: run_latent(params, paths, summary)),
        ("Isolation SEIR", lambda: run_isolation(params, paths, summary)),
    ]
    if not args.skip_spatial:
        steps.append(("Spatial simulation",
                      lambda: run_spatial(params, paths, summary,
                                          args.frame_interval)))

    for name, step in steps:
        try:
            step()
            logger.info("step finished: %s", name)
        except Exception as exc:  # keep the pipeline running on failures
            logger.error("step failed: %s: %s", name, exc)
            failures.append(name)

    sections = [(title, body) for title, body in summary.items()]
    if failures:
        sections.append(("Failed steps", failures))
    write_analysis_summary(os.path.join(paths.reports, "analysis_summary.txt"),
                           sections)
    logger.info("analysis summary written; failures: %d", len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
