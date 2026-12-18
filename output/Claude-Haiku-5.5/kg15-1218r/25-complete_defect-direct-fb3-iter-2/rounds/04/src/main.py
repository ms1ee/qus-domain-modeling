"""Main entry point: runs every module of the PRD and writes all outputs.

Usage (from the project root)::

    python src/main.py [--config path/to/overrides.json] [--frame-interval 5]

The optional JSON file may contain the sections "si", "sir", "seir",
"isolation_seir" and "spatial"; each section overrides the default parameters
of the corresponding model.
"""

import argparse
import logging
import sys

import analysis
import config as app_config
import parameter_estimation as estimation
import model_evaluation as evaluation
import report
import validation
import visualization as viz
from config import HUBEI_POPULATION, INCUBATION_WINDOW_DAYS
from data_processing import DataProcessor, backup_raw_data
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULT
from models.seir_model import SEIRModel
from models.si_model import DEFAULT_CONFIG as SI_DEFAULT
from models.si_model import SIModel
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULT
from models.sir_model import SIRModel
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULT
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULT

LOGGER = logging.getLogger("epidemic")
SECTIONS = ("si", "sir", "seir", "isolation_seir", "spatial")
DEFAULTS = {
    "si": SI_DEFAULT,
    "sir": SIR_DEFAULT,
    "seir": SEIR_DEFAULT,
    "isolation_seir": ISOLATION_DEFAULT,
    "spatial": SPATIAL_DEFAULT,
}
SPATIAL_SEED = 42


def load_overrides(path):
    """Load and validate user parameter overrides (empty dict if no path given).

    Raises:
        ValueError: on unreadable JSON, unknown sections or invalid values.
    """
    if path is None:
        return {}
    data = app_config.load_json(path)
    unknown = sorted(set(data) - set(SECTIONS))
    if unknown:
        raise ValueError(f"Unknown configuration sections: {unknown}")
    for name, section in data.items():
        validation.check_parameter_values(name, section)
    return data


class Pipeline:
    """Runs all project stages and collects results for the report."""

    def __init__(self, overrides, frame_interval):
        self.overrides = overrides
        self.frame_interval = max(1, int(frame_interval))
        self.compartments = None
        self.estimation_results = None
        self.failures = []
        self.sections = []

    def section(self, name):
        """User overrides for one model section (a fresh dict)."""
        return dict(self.overrides.get(name, {}))

    def add_section(self, title, lines):
        self.sections.append((title, lines))

    def run_stage(self, title, func):
        """Run one stage; failures are recorded and do not stop later stages."""
        LOGGER.info("Running: %s", title)
        try:
            return func()
        except Exception as exc:
            LOGGER.error("%s failed: %s", title, exc)
            LOGGER.debug("Traceback for %s", title, exc_info=True)
            self.failures.append(f"{title}: {exc}")
            return None

    # ------------------------------------------------------------ stages
    def stage_basic_models(self):
        si = SIModel(self.section("si")).run_simulation()
        viz.plot_si_result(si, app_config.IMAGES_DIR / "SI_model_result.png")

        sir_model = SIRModel(self.section("sir"))
        sir = sir_model.run_simulation()
        viz.plot_sir_result(sir, app_config.IMAGES_DIR / "SIR_model_result.png")

        seir_model = SEIRModel(self.section("seir"))
        seir = seir_model.run_simulation()
        viz.plot_seir_result(seir, app_config.IMAGES_DIR / "SEIR_model_result.png")
        peak = int(seir["I"].argmax())
        summary = [
            f"SI: final S = {si['S'][-1]:.1f}, final I = {si['I'][-1]:.1f} "
            f"after {len(si['time']) - 1} days",
            f"SIR: R0 = beta/gamma = {sir_model.basic_reproduction_number():.3f}; "
            f"final R = {sir['R'][-1]:.1f}",
            f"SEIR: R0 = {seir['R0_basic']:.3f}; peak I = {seir['I'][peak]:.1f} on day {peak}; "
            f"final R = {seir['R'][-1]:.1f}",
        ]
        report.write_lines(
            ["SEIR simulation summary"] + summary
            + [f"Final S = {seir['S'][-1]:.1f}", f"Final E = {seir['E'][-1]:.1f}"],
            app_config.PROCESSED_DIR / "seir_summary.txt")
        self.add_section("Classic infectious disease models (SI, SIR, SEIR)", summary)

    def stage_real_data(self):
        processor = DataProcessor()
        if not processor.load_raw_data(app_config.RAW_DATA_FILE):
            raise RuntimeError(f"cannot load raw data from {app_config.RAW_DATA_FILE}")
        lines = []
        try:
            backup = backup_raw_data(app_config.RAW_DATA_FILE, app_config.RAW_BACKUP_DIR)
            lines.append(f"Raw data backup written to {backup.name}")
        except OSError as exc:
            lines.append(f"Raw data backup skipped: {exc}")

        compartments = processor.compute_compartments(HUBEI_POPULATION, INCUBATION_WINDOW_DAYS)
        paths = processor.save_processed(compartments, app_config.PROCESSED_DIR)
        self.compartments = compartments

        lines.append(f"Rows used: {len(processor.raw_data)}")
        lines += [f"{key}: {value}" for key, value in processor.load_report.items()]
        lines.append("Processed files: " + ", ".join(p.name for p in paths.values()))
        issues = (validation.check_table_integrity(processor.raw_data)
                  + validation.check_compartments(compartments, HUBEI_POPULATION))
        lines += issues
        self.add_section("Data loading and preprocessing", lines)

    def stage_estimation(self):
        if self.compartments is None:
            raise RuntimeError("processed data is not available")
        results = estimation.estimate_all(self.compartments, HUBEI_POPULATION)
        estimation.save_estimation_results(results,
                                           app_config.RESULTS_DIR / "parameter_estimation.txt")
        comparison = evaluation.compare_models(results)
        evaluation.save_comparison(comparison, app_config.RESULTS_DIR / "model_comparison.txt")
        self.estimation_results = results
        self.add_section("Model fit assessment and parameter estimation",
                         estimation.format_estimation(results))
        self.add_section("Prediction accuracy and model comparison",
                         evaluation.format_comparison(comparison))

    def stage_isolation(self):
        result = analysis.isolation_comparison(self.section("isolation_seir"))
        viz.plot_isolation_comparison(result["baseline"], result["isolated"],
                                      app_config.IMAGES_DIR / "isolation_comparison.png")
        self.add_section("Improved isolation SEIR model", analysis.format_isolation(result))

    def stage_spatial(self):
        def frame_callback(time, model):
            day = int(round(time))
            if day % self.frame_interval == 0:
                viz.save_spatial_frame(model, day,
                                       app_config.FRAMES_DIR / f"frame_{day}.png")

        results = analysis.run_spatial_strategies(self.section("spatial"), seed=SPATIAL_SEED,
                                                  frame_callback=frame_callback)
        viz.plot_spatial_timeseries(results,
                                    app_config.IMAGES_DIR / "spatial_brownian_timeseries.png")
        self.add_section("Brownian motion spatial transmission",
                         analysis.format_spatial(analysis.summarize_spatial(results)))

    def stage_sensitivity(self):
        rows = analysis.sensitivity_analysis(sir_config=self.section("sir"),
                                             seir_config=self.section("seir"))
        analysis.save_sensitivity_csv(rows, app_config.RESULTS_DIR / "sensitivity_analysis.csv")
        lines = analysis.summarize_sensitivity(rows)
        report.write_lines(lines, app_config.RESULTS_DIR / "sensitivity_analysis_summary.txt")
        self.add_section("Parameter sensitivity analysis", lines)

    def stage_latent_period(self):
        rows = analysis.latent_period_comparison(self.section("seir"))
        lines = analysis.format_latent_comparison(rows)
        report.write_lines(lines, app_config.RESULTS_DIR / "latent_period_comparison.txt")
        self.add_section("Infectiousness during the incubation period", lines)

    def stage_report(self):
        lines = report.build_report(self.sections, self.failures)
        report.write_lines(lines, app_config.REPORTS_DIR / "analysis_summary.txt")

    def execute(self):
        """Run every stage in order."""
        self.run_stage("Classic models", self.stage_basic_models)
        self.run_stage("Data preprocessing", self.stage_real_data)
        self.run_stage("Parameter estimation", self.stage_estimation)
        self.run_stage("Isolation SEIR model", self.stage_isolation)
        self.run_stage("Spatial Brownian model", self.stage_spatial)
        self.run_stage("Sensitivity analysis", self.stage_sensitivity)
        self.run_stage("Latent period comparison", self.stage_latent_period)
        self.run_stage("Analysis report", self.stage_report)
        return not self.failures


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Markov chain epidemic models with Brownian motion")
    parser.add_argument("--config", default=None,
                        help="JSON file with parameter overrides per model section")
    parser.add_argument("--frame-interval", type=int, default=5,
                        help="save a spatial animation frame every N days (default 5)")
    parser.add_argument("--log-level", default="INFO", help="logging level (default INFO)")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)
    logging.basicConfig(level=args.log_level.upper(),
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        overrides = load_overrides(args.config)
    except ValueError as exc:
        LOGGER.error("Invalid configuration: %s", exc)
        return 2

    app_config.ensure_directories()
    app_config.save_json(app_config.MODEL_PARAMETER_FILE, DEFAULTS)
    pipeline = Pipeline(overrides, args.frame_interval)
    success = pipeline.execute()
    if success:
        LOGGER.info("All stages completed. Outputs are in %s", app_config.OUTPUT_DIR)
        return 0
    LOGGER.warning("Completed with %d failed stage(s)", len(pipeline.failures))
    return 1


if __name__ == "__main__":
    sys.exit(main())
