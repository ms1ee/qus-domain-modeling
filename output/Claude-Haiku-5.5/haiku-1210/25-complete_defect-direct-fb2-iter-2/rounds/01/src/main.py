"""Main entry point: runs all models, real-data analysis, evaluation and reporting.

Usage (from the project root):
    python src/main.py [--config config/model_parameters.json] [--skip-spatial]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import (  # noqa: E402
    CONFIG_FILE,
    FRAMES_DIR,
    IMAGES_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_output_dirs,
    load_all_configs,
)
from data_processing import DataProcessor  # noqa: E402
from latent_period import compare_latent_infectiousness  # noqa: E402
from model_comparison import compare_models  # noqa: E402
from models.isolation_seir_model import IsolationSEIRModel  # noqa: E402
from models.seir_model import SEIRModel  # noqa: E402
from models.si_model import SIModel  # noqa: E402
from models.sir_model import SIRModel  # noqa: E402
from parameter_estimation import estimate_all_models  # noqa: E402
from reporting import summarize_epidemic, write_analysis_summary, write_seir_summary  # noqa: E402
from sensitivity_analysis import (  # noqa: E402
    run_sensitivity_analysis,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from spatial_experiments import (  # noqa: E402
    run_isolation_scenarios,
    run_primary_spatial,
    summarize_spatial_series,
)
from visualization import (  # noqa: E402
    plot_isolation_comparison,
    plot_seir_result,
    plot_si_result,
    plot_sir_result,
    plot_spatial_timeseries,
    save_spatial_frames,
)

LOGGER = logging.getLogger("epidemic")


def run_classic_models(params: dict) -> dict:
    """Run SI, SIR and SEIR with PRD parameters and create their figures."""
    summaries = {}

    si_model = SIModel(params["si"])
    si_result = si_model.run_simulation()
    plot_si_result(si_result, IMAGES_DIR / "SI_model_result.png")
    summaries["SI"] = summarize_epidemic(si_result)

    sir_model = SIRModel(params["sir"])
    sir_result = sir_model.run_simulation()
    plot_sir_result(sir_result, IMAGES_DIR / "SIR_model_result.png")
    summaries["SIR"] = dict(summarize_epidemic(sir_result), R0=sir_model.basic_reproduction_number)

    seir_model = SEIRModel(params["seir"])
    seir_result = seir_model.run_simulation()
    plot_seir_result(seir_result, IMAGES_DIR / "SEIR_model_result.png")
    write_seir_summary(seir_result, seir_model.N, PROCESSED_DATA_DIR / "seir_summary.txt")
    summaries["SEIR"] = dict(summarize_epidemic(seir_result), R0=seir_result["R0_basic"])
    LOGGER.info("classic models completed")
    return summaries


def run_real_data_stage(params: dict, data_path: Path) -> dict | None:
    """Load Hubei data, derive compartments, estimate parameters and compare models."""
    estimation = params["estimation"]
    processor = DataProcessor()
    if not processor.load_raw_data(data_path):
        LOGGER.error("could not load %s; real-data stages skipped", data_path)
        return None
    population = float(estimation["population"])
    processor.compute_daily_compartments(population, int(estimation["incubation_days"]))
    processor.save_processed_data(PROCESSED_DATA_DIR)
    series = processor.get_series()
    fits = estimate_all_models(series, population, RESULTS_DIR / "parameter_estimation.txt")
    comparison = compare_models(
        series,
        population,
        int(estimation["test_days"]),
        RESULTS_DIR / "model_comparison.txt",
    )
    LOGGER.info("real-data analysis completed")
    return {
        "dates": processor.get_dates(),
        "warnings": list(processor.warnings),
        "fits": fits,
        "comparison": comparison,
    }


def run_isolation_stage(params: dict) -> dict:
    """Run the seven-state isolation model with and without isolation measures."""
    baseline_cfg = dict(params["isolation_seir"])
    baseline_cfg.update(q=0.0, alpha=0.0, deltaI=0.0, deltaH=0.0, lambda_val=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    treated = IsolationSEIRModel(params["isolation_seir"])
    treated.solve_ode()
    plot_isolation_comparison(
        baseline.as_dict(), treated.as_dict(), IMAGES_DIR / "isolation_comparison.png"
    )
    return {
        "baseline": summarize_epidemic(baseline.as_dict()),
        "with_isolation": summarize_epidemic(treated.as_dict()),
    }


def run_spatial_stage(params: dict) -> dict:
    """Run the spatial Brownian model, save animation frames and scenario plots."""
    spatial_cfg = params["spatial"]
    model, primary_series = run_primary_spatial(spatial_cfg)
    save_spatial_frames(
        model.history,
        model.grid_size,
        FRAMES_DIR,
        int(spatial_cfg["frame_interval"]),
    )
    scenarios = run_isolation_scenarios(spatial_cfg)
    plot_spatial_timeseries(
        primary_series,
        {name: data["series"]["I"] for name, data in scenarios.items()},
        IMAGES_DIR / "spatial_brownian_timeseries.png",
    )
    return {
        "primary": summarize_spatial_series(primary_series),
        "scenarios": {name: data["summary"] for name, data in scenarios.items()},
    }


def run_sensitivity_stage(params: dict) -> list:
    """Run the sensitivity analysis and write its CSV and summary."""
    perturbation = float(params["sensitivity"]["perturbation"])
    rows = run_sensitivity_analysis(perturbation=perturbation)
    write_sensitivity_csv(rows, RESULTS_DIR / "sensitivity_analysis.csv")
    write_sensitivity_summary(rows, RESULTS_DIR / "sensitivity_analysis_summary.txt")
    return rows


def run_latent_stage(params: dict) -> dict:
    """Compare SEIR variants with and without infectiousness during incubation."""
    factors = params["latent"]["factors"]
    return compare_latent_infectiousness(
        params["seir"],
        factors=factors,
        output_path=RESULTS_DIR / "latent_period_comparison.txt",
    )


def main(argv=None) -> int:
    """Run the full analysis pipeline. Returns a process exit code."""
    parser = argparse.ArgumentParser(description="Epidemic models with Markov chains and Brownian motion")
    parser.add_argument("--config", default=str(CONFIG_FILE), help="JSON parameter file")
    parser.add_argument("--data", default=str(RAW_DATA_FILE), help="Hubei COVID-19 Excel file")
    parser.add_argument("--skip-spatial", action="store_true", help="skip the spatial Brownian model")
    parser.add_argument("--log-level", default="INFO", help="logging level")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, str(args.log_level).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    start = time.perf_counter()
    try:
        params = load_all_configs(args.config)
        ensure_output_dirs()
    except (ValueError, OSError) as exc:
        LOGGER.error("initialisation failed: %s", exc)
        return 1

    results = {}
    try:
        results["classic"] = run_classic_models(params)
        try:
            results["data"] = run_real_data_stage(params, Path(args.data))
        except (ValueError, RuntimeError, OSError) as exc:
            LOGGER.error("real-data stage failed: %s", exc)
            results["data"] = None
        results["isolation"] = run_isolation_stage(params)
        if args.skip_spatial:
            results["spatial"] = None
        else:
            results["spatial"] = run_spatial_stage(params)
        results["sensitivity"] = run_sensitivity_stage(params)
        results["latent"] = run_latent_stage(params)
        write_analysis_summary(results, REPORTS_DIR / "analysis_summary.txt")
    except (ValueError, RuntimeError, OSError) as exc:
        LOGGER.error("analysis failed: %s", exc)
        return 1

    LOGGER.info("completed in %.1f seconds", time.perf_counter() - start)
    return 0


if __name__ == "__main__":
    sys.exit(main())
