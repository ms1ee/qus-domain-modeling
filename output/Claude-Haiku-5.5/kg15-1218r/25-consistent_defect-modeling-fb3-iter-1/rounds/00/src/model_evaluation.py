"""Model evaluation: prediction errors, sensitivity analysis, latent-period comparison
and result consistency checks."""

import logging
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


@dataclass
class PredictionError:
    """Prediction accuracy of one model."""
    modelName: str
    MSE: float
    MAE: float


@dataclass
class SensitivityResult:
    """Impact of one parameter on one output metric."""
    parameterName: str
    outputMetric: str
    impactValue: float


def compute_prediction_error(model_name, observed, predicted):
    """MSE and MAE between observed and predicted series (non-finite pairs are ignored)."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch for {model_name}: {obs.shape} vs {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError(f"no finite values to compare for {model_name}")
    diff = obs[mask] - pred[mask]
    return PredictionError(model_name, float(np.mean(diff ** 2)), float(np.mean(np.abs(diff))))


def compare_models(observed, predictions, output_path):
    """Compare several predictions against observations and write a ranked table.

    predictions: dict model_name -> predicted array (None or invalid entries get NaN errors).
    Returns the list of PredictionError objects.
    """
    errors = []
    for name, predicted in predictions.items():
        try:
            errors.append(compute_prediction_error(name, observed, predicted))
        except ValueError as exc:
            logger.warning("Prediction error for %s not computed: %s", name, exc)
            errors.append(PredictionError(name, float("nan"), float("nan")))

    ranked = sorted(errors, key=lambda e: (np.isnan(e.MSE), e.MSE))
    lines = [
        "Model comparison: prediction error against observed active infections",
        f"observations: {len(observed)}",
        "",
        f"{'model':<24}{'MSE':>22}{'MAE':>18}",
    ]
    for err in ranked:
        lines.append(f"{err.modelName:<24}{err.MSE:>22.4f}{err.MAE:>18.4f}")
    valid = [e for e in ranked if not np.isnan(e.MSE)]
    lines.append("")
    if valid:
        lines.append(f"conclusion: {valid[0].modelName} has the smallest MSE ({valid[0].MSE:.4f}) "
                     f"and MAE ({valid[0].MAE:.4f}) among the compared models")
    else:
        lines.append("conclusion: no model could be evaluated")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return errors


def check_result_consistency(name, result, population, tolerance=1e-6):
    """Verify that compartments are non-negative and sum to the population.

    result: dict of compartment arrays (the "time" entry is ignored).
    Returns a list of issue strings (empty when consistent).
    """
    issues = []
    compartments = [k for k in result if k not in ("time", "R0_basic")]
    if not compartments:
        return [f"{name}: no compartments to check"]
    total = np.zeros(len(np.asarray(result[compartments[0]])))
    for key in compartments:
        values = np.asarray(result[key], dtype=float)
        total = total + values
        if np.any(values < -1e-9):
            issues.append(f"{name}: negative values in compartment {key}")
    deviation = float(np.max(np.abs(total - population))) / float(population)
    if deviation > tolerance:
        issues.append(f"{name}: compartments deviate from N by relative {deviation:.2e}")
    if not issues:
        issues.append(f"{name}: compartments are non-negative and sum to N (max relative deviation {deviation:.1e})")
    return issues


class SensitivityAnalyzer:
    """One-at-a-time sensitivity analysis with central differences (elasticities)."""

    SIR_PARAMETERS = ("beta", "gamma")
    SEIR_PARAMETERS = ("beta", "sigma", "gamma", "r")

    def __init__(self, perturbationRatio=0.1):
        if not 0.0 < perturbationRatio < 1.0:
            raise ValueError("perturbationRatio must lie in (0, 1)")
        self.perturbationRatio = float(perturbationRatio)

    @staticmethod
    def _sir_outputs(config):
        res = SIRModel(config).run_simulation()
        return {"peak_infected": float(np.max(res["I"])),
                "final_recovered": float(res["R"][-1])}

    @staticmethod
    def _seir_outputs(config):
        res = SEIRModel(config).run_simulation()
        return {"peak_infected": float(np.max(res["I"])),
                "final_recovered": float(res["R"][-1])}

    def analyze(self, sir_config, seir_config):
        """Perturb each parameter by +/- perturbationRatio.

        Returns (results, rows): SensitivityResult list and the detailed rows for the CSV file.
        The impact value is the elasticity d(ln y)/d(ln p) estimated by central differences.
        """
        ratio = self.perturbationRatio
        rows = []
        specs = (
            ("SIR", sir_config, self.SIR_PARAMETERS, self._sir_outputs),
            ("SEIR", seir_config, self.SEIR_PARAMETERS, self._seir_outputs),
        )
        for model_name, base_cfg, parameters, runner in specs:
            base_out = runner(base_cfg)
            for param in parameters:
                base_val = float(base_cfg[param])
                if base_val == 0.0:
                    logger.warning("Skipping sensitivity of %s.%s: base value is zero", model_name, param)
                    continue
                low_cfg = dict(base_cfg)
                high_cfg = dict(base_cfg)
                low_cfg[param] = base_val * (1.0 - ratio)
                high_cfg[param] = base_val * (1.0 + ratio)
                out_low = runner(low_cfg)
                out_high = runner(high_cfg)
                for metric, y0 in base_out.items():
                    yl, yh = out_low[metric], out_high[metric]
                    slope = (yh - yl) / (2.0 * ratio)
                    elasticity = slope * base_val / y0 if abs(y0) > 1e-12 else 0.0
                    rows.append({
                        "model": model_name,
                        "parameter": param,
                        "output_metric": metric,
                        "base_value": base_val,
                        "value_low": base_val * (1.0 - ratio),
                        "value_high": base_val * (1.0 + ratio),
                        "output_base": y0,
                        "output_low": yl,
                        "output_high": yh,
                        "elasticity": elasticity,
                    })
        results = [SensitivityResult(r["parameter"], f"{r['model']}:{r['output_metric']}",
                                     r["elasticity"]) for r in rows]
        return results, rows

    @staticmethod
    def write_csv(rows, path):
        """Write the detailed sensitivity table as CSV."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        pd.DataFrame(rows).to_csv(path, index=False, float_format="%.6g")
        return path

    @staticmethod
    def write_summary(results, path, perturbation_ratio):
        """Write a text summary ranking parameters by absolute impact."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        lines = [
            "Sensitivity analysis summary",
            f"perturbation ratio: +/-{perturbation_ratio:.0%}",
            "impact = elasticity (relative change of output per relative change of parameter)",
            "",
        ]
        metrics = sorted({r.outputMetric for r in results})
        for metric in metrics:
            subset = sorted((r for r in results if r.outputMetric == metric),
                            key=lambda r: abs(r.impactValue), reverse=True)
            lines.append(f"{metric}")
            for r in subset:
                lines.append(f"  {r.parameterName:<8s} impact = {r.impactValue:+.4f}")
            if subset:
                lines.append(f"  most influential parameter: {subset[0].parameterName}")
            lines.append("")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return path


class LatentPeriodComparison:
    """Compare SEIR runs with and without infectiousness during the incubation period."""

    def __init__(self, baseConfig=None, outputPath=None,
                 withInfectiousLatent=True, withoutInfectiousLatent=True):
        self.baseConfig = dict(baseConfig or {})
        self.outputPath = outputPath
        self.withInfectiousLatent = withInfectiousLatent
        self.withoutInfectiousLatent = withoutInfectiousLatent

    def run(self):
        """Run the requested scenarios, write the comparison file and return the metrics."""
        scenarios = {}
        if self.withInfectiousLatent:
            scenarios["with infectiousness in latent period"] = dict(self.baseConfig, latent_infectiousness=1.0)
        if self.withoutInfectiousLatent:
            scenarios["without infectiousness in latent period"] = dict(self.baseConfig, latent_infectiousness=0.0)

        summaries = {}
        for label, cfg in scenarios.items():
            res = SEIRModel(cfg).run_simulation()
            population = float(res["S"][0] + res["E"][0] + res["I"][0] + res["R"][0])
            peak_idx = int(np.argmax(res["I"]))
            summaries[label] = {
                "peak_infected": float(res["I"][peak_idx]),
                "peak_day": peak_idx,
                "final_size": population - float(res["S"][-1]),
                "final_recovered": float(res["R"][-1]),
            }

        lines = ["Latent period comparison (SEIR model)", ""]
        for label, metrics in summaries.items():
            lines.append(label)
            lines.append(f"  peak infected     = {metrics['peak_infected']:.1f}")
            lines.append(f"  peak day          = {metrics['peak_day']}")
            lines.append(f"  final epidemic size (ever infected) = {metrics['final_size']:.1f}")
            lines.append(f"  final recovered   = {metrics['final_recovered']:.1f}")
            lines.append("")
        if len(summaries) == 2:
            values = list(summaries.values())
            lines.append("difference (with - without)")
            lines.append(f"  peak infected     = {values[0]['peak_infected'] - values[1]['peak_infected']:+.1f}")
            lines.append(f"  final epidemic size = {values[0]['final_size'] - values[1]['final_size']:+.1f}")
            lines.append("conclusion: infectiousness during the latent period increases "
                         "the peak and the total epidemic size"
                         if values[0]["final_size"] > values[1]["final_size"]
                         else "conclusion: latent infectiousness did not increase the epidemic size")
        if self.outputPath:
            os.makedirs(os.path.dirname(os.path.abspath(self.outputPath)), exist_ok=True)
            with open(self.outputPath, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        return summaries
