"""Command line entry point for the infectious disease modelling project.

Usage:
    python src/main.py [--config config/model_config.json] [--log-level INFO]

The program runs every module in turn: classic SI/SIR/SEIR models, the
isolation SEIR model, real-data processing and parameter estimation,
model evaluation, and the Brownian spatial model. Each step is isolated so
that a failure is logged and the remaining steps still run.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List

_SRC_DIR = Path(__file__).resolve().parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from config import (  # noqa: E402
    CONFIG_FILE,
    DEFAULT_CONFIG,
    FRAMES_DIR,
    IMAGES_DIR,
    OUTPUT_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_output_dirs,
    load_config,
    save_config,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    compare_latent_infectiousness,
    evaluate_models,
    run_sensitivity_analysis,
    summarize_sensitivity,
)
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from models.spatial_brownian_model import SpatialBrownianModel  # noqa: E402
from parameter_estimation import estimate_seir_parameters, estimate_sir_parameters  # noqa: E402
from report import (  # noqa: E402
    check_result_consistency,
    write_analysis_summary,
    write_latent_comparison,
    write_model_comparison,
    write_parameter_estimation,
    write_seir_summary,
    write_sensitivity_summary,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir,
    plot_si,
    plot_sir,
    plot_spatial_timeseries,
    save_spatial_frames,
)

logger = logging.getLogger("main")

Sections = Dict[str, List[str]]


def configure_logging(level: str) -> None:
    """Configure root logging."""
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(level=numeric, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


def step_classic_models(config: Dict[str, Any], sections: Sections) -> None:
    """Run SI, SIR and SEIR models and save their figures."""
    lines = sections.setdefault("Classic models", [])

    si_model = SIModel(config["si"])
    si_result = si_model.run_simulation()
    plot_si(si_result, IMAGES_DIR / "SI_model_result.png")
    check_result_consistency(si_result, total=si_model.N)
    lines.append(f"SI: final infectious {si_result['I'][-1]:.1f} of N={si_model.N:.0f}")

    sir_model = SIRModel(config["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir(sir_result, IMAGES_DIR / "SIR_model_result.png")
    check_result_consistency(sir_result, total=sir_model.N)
    peak = float(max(sir_result["I"]))
    lines.append(
        f"SIR: R0 = beta/gamma = {sir_model.R0_basic:.3f}, peak infectious {peak:.1f}, "
        f"final recovered {sir_result['R'][-1]:.1f}"
    )

    seir_model = SEIRModel(config["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_result, seir_model.N, PROCESSED_DATA_DIR / "seir_summary.txt")
    check_result_consistency(seir_result, total=seir_model.N)
    lines.append(
        f"SEIR: R0 = {seir_result['R0_basic']:.3f}, peak infectious "
        f"{max(seir_result['I']):.1f}, final recovered {seir_result['R'][-1]:.1f}"
    )


def step_sir_edge_cases(config: Dict[str, Any], sections: Sections) -> None:
    """Show that unusual SIR parameter values are rejected without crashing."""
    lines = sections.setdefault("Classic models", [])
    cases = {
        "zero recovery rate": {"gamma": 0.0},
        "negative transmission rate": {"beta": -0.05},
    }
    for label, override in cases.items():
        cfg = dict(config["sir"])
        cfg.update(override)
        try:
            SIRModel(cfg).run_simulation()
            lines.append(f"Edge case ({label}): accepted")
        except ValueError as exc:
            lines.append(f"Edge case ({label}): rejected - {exc}")
            logger.warning("SIR edge case %s rejected: %s", label, exc)


def step_isolation(config: Dict[str, Any], sections: Sections) -> None:
    """Compare isolation scenarios with the seven-state SEIR model."""
    lines = sections.setdefault("Isolation mechanism", [])
    base = dict(config["isolation_seir"])
    scenarios = [
        ("No isolation (q=0)", 0.0),
        (f"Isolation (q={base['q']:g})", float(base["q"])),
        ("Strong isolation (q=5e-6)", 5e-6),
    ]
    curves: Dict[str, Dict[str, Any]] = {}
    for label, q in scenarios:
        cfg = dict(base)
        cfg["q"] = q
        model = IsolationSEIRModel(cfg)
        model.solve_ode()
        curves[label] = {
            "time": model.time,
            "S": model.S,
            "I": model.I,
            "Sq": model.Sq,
            "H": model.H,
            "R": model.R,
            "N": model.N,
        }
        final_cumulative = model.N - model.S[-1] - model.Sq[-1]
        lines.append(
            f"{label}: peak infectious {model.I.max():.1f} at day {int(model.time[int(np.argmax(model.I))])}, "
            f"cumulative infections {final_cumulative:.1f}"
        )
    plot_isolation_comparison(curves, IMAGES_DIR / "isolation_comparison.png")
    no_iso = curves[scenarios[0][0]]
    iso = curves[scenarios[1][0]]
    peak_no = float(no_iso["I"].max())
    peak_iso = float(iso["I"].max())
    if peak_no > 0:
        lines.append(f"Peak reduction with isolation q={base['q']:g}: {100 * (1 - peak_iso / peak_no):.2f}%")


def step_real_data(config: Dict[str, Any], sections: Sections) -> None:
    """Load real data, derive daily states, estimate parameters and evaluate models."""
    lines = sections.setdefault("Real data modelling", [])
    estimation_lines = sections.setdefault("Parameter estimation", [])
    accuracy_lines = sections.setdefault("Prediction accuracy", [])

    processor = DataProcessor()
    if not processor.load_raw_data(RAW_DATA_FILE):
        lines.append(f"Skipped: could not load {RAW_DATA_FILE}")
        return
    issues = processor.check_integrity()
    lines.append(f"Integrity issues found: {len(issues)}")
    processor.preprocess()
    data_cfg = config["data"]
    daily = processor.compute_daily_states(
        float(data_cfg["population"]), int(data_cfg["incubation_shift_days"])
    )
    processor.save_processed_series(daily, PROCESSED_DATA_DIR)
    lines.append(f"Daily series generated for {len(daily)} days (s/e/i/r.txt in output/data)")

    data = {key: daily[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
    est_cfg = config["estimation"]
    sir_fit = estimate_sir_parameters(data, n_starts=int(est_cfg["n_starts"]), seed=int(est_cfg["seed"]))
    seir_fit = estimate_seir_parameters(data, n_starts=int(est_cfg["n_starts"]), seed=int(est_cfg["seed"]))
    write_parameter_estimation(sir_fit, seir_fit, RESULTS_DIR / "parameter_estimation.txt")
    for fit in (sir_fit, seir_fit):
        estimation_lines.append(
            f"{fit['model']}: " + ", ".join(
                f"{k}={v:.5g}" for k, v in fit["parameters"].items()
            ) + f", R0={fit['derived']['R0_basic']:.3f}"
        )

    comparison = evaluate_models(data, sir_fit, seir_fit)
    write_model_comparison(comparison, RESULTS_DIR / "model_comparison.txt")
    for model_name, series in comparison.items():
        accuracy_lines.append(
            f"{model_name}: RMSE(I)={series['I']['RMSE']:.2f}, MAE(I)={series['I']['MAE']:.2f}, "
            f"RMSE(R)={series['R']['RMSE']:.2f}, MAE(R)={series['R']['MAE']:.2f}"
        )
    best = min(comparison, key=lambda k: comparison[k]["I"]["MSE"])
    accuracy_lines.append(f"Best model for active cases (lowest MSE): {best}")


def step_sensitivity(config: Dict[str, Any], sections: Sections) -> None:
    """Run the SEIR parameter sensitivity analysis."""
    lines = sections.setdefault("Sensitivity analysis", [])
    rel = float(config["sensitivity"]["relative_change"])
    df = run_sensitivity_analysis(config["seir"], rel)
    df.to_csv(RESULTS_DIR / "sensitivity_analysis.csv", index=False)
    indices = summarize_sensitivity(df, rel)
    write_sensitivity_summary(indices, rel, RESULTS_DIR / "sensitivity_analysis_summary.txt")
    for param, values in indices.items():
        lines.append(
            f"{param}: S(peak I)={values['S_peak_I']:+.3f}, S(final size)={values['S_final_size']:+.3f}, "
            f"S(R0)={values['S_R0_basic']:+.3f}"
        )


def step_latent(config: Dict[str, Any], sections: Sections) -> None:
    """Compare SEIR models with and without infectiousness during incubation."""
    lines = sections.setdefault("Latent period comparison", [])
    latent_cfg = config["latent"]
    latent = compare_latent_infectiousness(
        config["seir"],
        with_value=float(latent_cfg["with_latent_infectiousness"]),
        without_value=float(latent_cfg["without_latent_infectiousness"]),
    )
    write_latent_comparison(latent, RESULTS_DIR / "latent_period_comparison.txt")
    lines.append(
        f"Peak infectious without latent transmission {latent['without']['peak_I']:.1f}, "
        f"with {latent['with']['peak_I']:.1f}"
    )
    lines.append(f"Final size without {latent['without']['final_size']:.4f}, with {latent['with']['final_size']:.4f}")


def step_spatial(config: Dict[str, Any], sections: Sections) -> None:
    """Run the Brownian spatial model with and without isolation."""
    lines = sections.setdefault("Spatial Brownian model", [])
    base = dict(config["spatial"])
    curves: Dict[str, Dict[str, Any]] = {}
    for label, enabled in (("With isolation", True), ("No isolation", False)):
        cfg = dict(base)
        cfg["isolation_enabled"] = enabled
        model = SpatialBrownianModel(cfg)
        curves[label] = model.run_simulation()
        check_result_consistency(curves[label], total=curves[label]["N"])

    plot_spatial_timeseries(curves, IMAGES_DIR / "spatial_brownian_timeseries.png")
    frames = save_spatial_frames(
        curves["With isolation"]["snapshots"], FRAMES_DIR, curves["With isolation"]["grid_size"]
    )
    lines.append(f"Animation frames written: {frames} in {FRAMES_DIR}")
    totals = {}
    for label, res in curves.items():
        totals[label] = float(res["N"] - res["S"][-1])
        lines.append(
            f"{label}: peak infectious {res['I'].max():.0f}, total ever infected {totals[label]:.0f}, "
            f"peak isolated {res['isolated'].max():.0f}"
        )
    if totals["No isolation"] > 0:
        reduction = 1.0 - totals["With isolation"] / totals["No isolation"]
        lines.append(f"Isolation reduces total infections by {100 * reduction:.1f}%")


def main(argv: List[str] | None = None) -> int:
    """Run the full project pipeline. Returns 0 when every step succeeded."""
    parser = argparse.ArgumentParser(description="Markov chain / Brownian epidemic models")
    parser.add_argument("--config", type=Path, default=CONFIG_FILE, help="JSON configuration file")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    args = parser.parse_args(argv)
    configure_logging(args.log_level)

    ensure_output_dirs()
    if not Path(args.config).exists():
        save_config(DEFAULT_CONFIG, args.config)
    config = load_config(args.config)
    save_config(config, OUTPUT_DIR / "config_used.json")

    sections: Sections = {}
    steps: List[tuple] = [
        ("classic models", step_classic_models),
        ("SIR edge cases", step_sir_edge_cases),
        ("isolation model", step_isolation),
        ("real data", step_real_data),
        ("sensitivity", step_sensitivity),
        ("latent period", step_latent),
        ("spatial model", step_spatial),
    ]
    failures = 0
    for name, step in steps:
        try:
            step(config, sections)
            logger.info("Step finished: %s", name)
        except Exception as exc:  # keep running remaining steps
            failures += 1
            logger.exception("Step failed: %s", name)
            sections.setdefault("Errors", []).append(f"{name} failed: {exc}")

    write_analysis_summary(REPORTS_DIR / "analysis_summary.txt", sections)
    logger.info("Analysis summary written; failed steps: %d", failures)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    import numpy as np  # noqa: E402  (used in step_isolation)

    sys.exit(main())
