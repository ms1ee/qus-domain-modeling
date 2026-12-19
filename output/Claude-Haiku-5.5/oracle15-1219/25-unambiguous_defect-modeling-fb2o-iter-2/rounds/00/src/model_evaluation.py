"""Model evaluation: model comparison, parameter sensitivity and latent-period comparison."""

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import write_text_lines
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)


@dataclass
class SensitivityResult:
    """Epidemic metrics obtained for one perturbed parameter value."""
    parameter_name: str
    parameter_value: float
    relative_change: float
    peak_infected: float
    peak_day: float
    final_size: float
    basic_reproduction_number: float


def epidemic_metrics(result, population):
    """Peak infectious count, peak day, final epidemic size and R0 from a SEIR run."""
    infected = np.asarray(result["I"], dtype=float)
    idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[idx]),
        "peak_day": float(result["time"][idx]),
        "final_size": float(1.0 - result["S"][-1] / population),
        "R0_basic": float(result["R0_basic"]),
    }


def sensitivity_analysis(seir_config, variations=(-0.2, -0.1, 0.1, 0.2),
                         parameters=("beta", "sigma", "gamma", "r")):
    """Vary each parameter by the relative amounts in ``variations``.

    Returns (rows, indices): ``rows`` is a list of SensitivityResult; ``indices`` maps
    parameter name to normalised sensitivity indices of the final size and peak infected,
    computed from the symmetric pair +/-d: S = ((Y+ - Y-)/Y0) / (2d).
    """
    base_model = SEIRModel(seir_config)
    base = epidemic_metrics(base_model.run_simulation(), base_model.N)
    rows, indices = [], {}
    for name in parameters:
        base_value = float(seir_config[name])
        responses = {}
        for var in variations:
            cfg = dict(seir_config)
            cfg[name] = base_value * (1.0 + var)
            try:
                model = SEIRModel(cfg)
                metrics = epidemic_metrics(model.run_simulation(), model.N)
            except ValueError as exc:
                logger.warning("Sensitivity case skipped (%s, %+.0f%%): %s", name, var * 100, exc)
                continue
            responses[var] = metrics
            rows.append(SensitivityResult(name, cfg[name], var, metrics["peak_infected"],
                                          metrics["peak_day"], metrics["final_size"],
                                          metrics["R0_basic"]))
        symmetric = [v for v in variations if v > 0 and v in responses and -v in responses]
        if symmetric:
            d = max(symmetric)
            up, down = responses[d], responses[-d]
            indices[name] = {
                "final_size": _index(up["final_size"], down["final_size"],
                                     base["final_size"], d),
                "peak_infected": _index(up["peak_infected"], down["peak_infected"],
                                        base["peak_infected"], d),
            }
        else:
            indices[name] = {"final_size": float("nan"), "peak_infected": float("nan")}
    return rows, indices, base


def _index(y_up, y_down, y0, d):
    """Normalised sensitivity index ((Y+ - Y-) / Y0) / (2d)."""
    if y0 == 0 or d == 0:
        return float("nan")
    return float(((y_up - y_down) / y0) / (2.0 * d))


def write_sensitivity_outputs(csv_path, summary_path, rows, indices, base):
    """Write sensitivity_analysis.csv and the sensitivity summary text file."""
    frame = pd.DataFrame([{
        "parameter": r.parameter_name,
        "parameter_value": r.parameter_value,
        "relative_change": r.relative_change,
        "peak_infected": r.peak_infected,
        "peak_day": r.peak_day,
        "final_size": r.final_size,
        "basic_reproduction_number": r.basic_reproduction_number,
    } for r in rows])
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(csv_path, index=False)

    lines = [
        "Sensitivity analysis of the SEIR model",
        f"Baseline: peak infected = {base['peak_infected']:.2f}, peak day = {base['peak_day']:.1f}, "
        f"final size = {base['final_size']:.4f}, R0 = {base['R0_basic']:.4f}",
        "Normalised sensitivity index S = ((Y(+d) - Y(-d)) / Y0) / (2d); |S| large => sensitive",
        "",
    ]
    for name, idx in indices.items():
        lines.append(f"{name}: S(final size) = {idx['final_size']:.4f}, "
                     f"S(peak infected) = {idx['peak_infected']:.4f}")
    ranked = sorted(indices.items(),
                    key=lambda kv: -abs(kv[1]["final_size"]) if np.isfinite(kv[1]["final_size"]) else 0)
    if ranked:
        lines.append("")
        lines.append("Ranking by influence on final size: " + " > ".join(k for k, _ in ranked))
    write_text_lines(summary_path, lines)
    return csv_path


def latent_period_comparison(seir_config):
    """Compare SEIR without and with infectiousness during the latent period."""
    off_cfg = dict(seir_config, infectious_during_latent=False)
    on_cfg = dict(seir_config, infectious_during_latent=True)
    off_model = SEIRModel(off_cfg)
    on_model = SEIRModel(on_cfg)
    off = epidemic_metrics(off_model.run_simulation(), off_model.N)
    on = epidemic_metrics(on_model.run_simulation(), on_model.N)
    return {
        "without_latent_infectiousness": off,
        "with_latent_infectiousness": on,
        "latent_infectiousness_factor": float(on_model.latent_infectiousness),
        "peak_infected_difference": on["peak_infected"] - off["peak_infected"],
        "peak_day_difference": on["peak_day"] - off["peak_day"],
        "final_size_difference": on["final_size"] - off["final_size"],
        "R0_difference": on["R0_basic"] - off["R0_basic"],
    }


def write_latent_period_comparison(path, comparison):
    """Write the latent-period (incubation-infectiousness) comparison file."""
    off = comparison["without_latent_infectiousness"]
    on = comparison["with_latent_infectiousness"]
    lines = [
        "Latent period comparison: infectiousness during the incubation (exposed) period",
        f"Latent infectiousness factor k (used in the 'with' case) = "
        f"{comparison['latent_infectiousness_factor']:.3f}",
        "",
        f"{'metric':<20}{'without':>16}{'with':>16}{'difference':>16}",
        f"{'peak infected':<20}{off['peak_infected']:>16.2f}{on['peak_infected']:>16.2f}"
        f"{comparison['peak_infected_difference']:>16.2f}",
        f"{'peak day':<20}{off['peak_day']:>16.1f}{on['peak_day']:>16.1f}"
        f"{comparison['peak_day_difference']:>16.1f}",
        f"{'final size':<20}{off['final_size']:>16.4f}{on['final_size']:>16.4f}"
        f"{comparison['final_size_difference']:>16.4f}",
        f"{'R0 (basic)':<20}{off['R0_basic']:>16.4f}{on['R0_basic']:>16.4f}"
        f"{comparison['R0_difference']:>16.4f}",
        "",
        "Conclusion: " + (
            "infectiousness during the latent period increases the epidemic peak and final size."
            if comparison["peak_infected_difference"] > 0 else
            "infectiousness during the latent period does not increase the peak."),
    ]
    return write_text_lines(path, lines)


def write_model_comparison(path, fits):
    """Write the prediction-accuracy comparison of fitted models and return ranked fits.

    Models are ranked by hold-out MAE (or training MAE when there is no test period).
    """
    def key(fit):
        value = fit.test_errors.mae if np.isfinite(fit.test_errors.mae) else fit.train_errors.mae
        return value if np.isfinite(value) else float("inf")

    ranked = sorted(fits.values(), key=key)
    lines = [
        "Model comparison: prediction accuracy on cumulative confirmed cases",
        "Train = fitted period; test = hold-out period (remaining days)",
        "",
        f"{'model':<8}{'train MSE':>16}{'train MAE':>16}{'test MSE':>16}{'test MAE':>16}",
    ]
    for fit in ranked:
        lines.append(f"{fit.model_name:<8}{fit.train_errors.mse:>16.4f}{fit.train_errors.mae:>16.4f}"
                     f"{fit.test_errors.mse:>16.4f}{fit.test_errors.mae:>16.4f}")
    if ranked:
        lines.append("")
        lines.append(f"Best predictive accuracy: {ranked[0].model_name}")
    write_text_lines(path, lines)
    return ranked
