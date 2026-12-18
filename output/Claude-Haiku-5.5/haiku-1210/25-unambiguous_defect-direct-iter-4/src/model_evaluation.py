"""Sensitivity analysis, prediction-accuracy comparison and latent-period study."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from config import RESULTS_DIR, get_parameters
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from parameter_estimation import error_metrics

logger = logging.getLogger(__name__)

SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
MODEL_CLASSES = {"SI": SIModel, "SIR": SIRModel, "SEIR": SEIRModel}


def _basic_r0(model):
    """Basic reproduction number of a model instance (NaN if unavailable)."""
    if hasattr(model, "basic_reproduction_number"):
        return float(model.basic_reproduction_number)
    return float("nan")


def _summary_metrics(sim):
    """Peak infection size, peak day and final recovered count of a simulation."""
    infected = sim["I"]
    peak = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak]),
        "peak_day": float(sim["time"][peak]),
        "final_R": float(sim["R"][-1]),
    }


def _elasticity(cls, base, name, base_final):
    """Elasticity of the final epidemic size with respect to parameter ``name``.

    Computed with a central difference of +/-10% around the base value.
    """
    finals = []
    for factor in (0.9, 1.1):
        cfg = dict(base)
        cfg[name] = base[name] * factor
        try:
            finals.append(float(cls(cfg).run_simulation()["R"][-1]))
        except ValueError:
            return float("nan")
    if base_final == 0:
        return float("nan")
    return (finals[1] - finals[0]) / base_final / 0.2


def run_sensitivity_analysis(output_dir=RESULTS_DIR, factors=SENSITIVITY_FACTORS):
    """Vary each parameter by the given factors and record outcome changes.

    Writes results/sensitivity_analysis.csv and results/sensitivity_analysis_summary.txt.
    Returns the list of summary lines.
    """
    specs = (
        ("SIR", SIRModel, "sir", ("beta", "gamma")),
        ("SEIR", SEIRModel, "seir", ("beta", "sigma", "gamma")),
    )
    rows = []
    elasticities = []
    for label, cls, section, names in specs:
        base = get_parameters(section)
        base_final = float(cls(base).run_simulation()["R"][-1])
        for name in names:
            elasticity = _elasticity(cls, base, name, base_final)
            elasticities.append((label, name, elasticity))
            for factor in factors:
                cfg = dict(base)
                cfg[name] = base[name] * factor
                try:
                    model = cls(cfg)
                    sim = model.run_simulation()
                except ValueError as exc:
                    logger.warning("skipping %s %s x%.2f: %s", label, name, factor, exc)
                    continue
                metrics = _summary_metrics(sim)
                rows.append({
                    "model": label,
                    "parameter": name,
                    "factor": factor,
                    "value": cfg[name],
                    "basic_reproduction_number": _basic_r0(model),
                    "peak_I": metrics["peak_I"],
                    "peak_day": metrics["peak_day"],
                    "final_R": metrics["final_R"],
                    "elasticity": elasticity,
                })

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(output_dir / "sensitivity_analysis.csv", index=False)

    lines = [
        "Sensitivity analysis (perturbation factors: "
        + ", ".join(f"{f:.1f}" for f in factors) + ")",
        "Elasticity = relative change of final epidemic size per relative change of the parameter.",
        "",
    ]
    for label in ("SIR", "SEIR"):
        entries = [(name, el) for lab, name, el in elasticities if lab == label]
        lines.append(f"[{label}] elasticities of final epidemic size:")
        for name, el in entries:
            lines.append(f"  {name}: {el:.4f}")
        valid = [(name, el) for name, el in entries if np.isfinite(el)]
        if valid:
            most = max(valid, key=lambda item: abs(item[1]))
            lines.append(f"  most sensitive parameter: {most[0]}")
        lines.append("")
    (output_dir / "sensitivity_analysis_summary.txt").write_text(
        "\n".join(lines), encoding="utf-8"
    )
    return lines


def compare_models(observed, fits, output_path=RESULTS_DIR / "model_comparison.txt"):
    """Compare fitted SI, SIR and SEIR predictions of active infections against data.

    Writes results/model_comparison.txt and returns a dict of metrics per model.
    """
    obs_infected = observed["I"].to_numpy(dtype=float)
    results = {}
    for name, fit in fits.items():
        cls = MODEL_CLASSES[name]
        try:
            sim = cls(fit["config"]).run_simulation()
        except ValueError as exc:
            logger.error("cannot simulate fitted %s model: %s", name, exc)
            continue
        results[name] = error_metrics(obs_infected[1:], sim["I"][1:])

    best = min(results, key=lambda key: results[key]["MSE"]) if results else None
    lines = [
        "Model prediction accuracy (predicted vs observed active infections I)",
        "Metrics computed over days 1..T using parameters fitted to the same data.",
        "",
    ]
    for name, metrics in results.items():
        lines.append(
            f"{name}: MSE={metrics['MSE']:.4f}, RMSE={metrics['RMSE']:.4f}, "
            f"MAE={metrics['MAE']:.4f}"
        )
    lines.append("")
    lines.append(f"Best model by MSE: {best}" if best else "No model could be evaluated.")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return results


def run_latent_period_comparison(output_path=RESULTS_DIR / "latent_period_comparison.txt"):
    """Compare SEIR outcomes with and without infectiousness during incubation.

    Writes results/latent_period_comparison.txt and returns summary lines.
    """
    scenarios = (
        ("no infectiousness during incubation", 0.0),
        ("reduced infectiousness (epsilon=0.5)", 0.5),
        ("full infectiousness (epsilon=1.0)", 1.0),
    )
    base = get_parameters("seir")
    rows = []
    for label, epsilon in scenarios:
        model = SEIRModel(dict(base, epsilon=epsilon))
        sim = model.run_simulation()
        effective_r0 = model.beta * model.r * (epsilon / model.sigma + 1.0 / model.gamma)
        peak = int(np.argmax(sim["I"]))
        rows.append({
            "scenario": label,
            "epsilon": epsilon,
            "R0_basic": model.R0_basic,
            "effective_R0": effective_r0,
            "peak_I": float(sim["I"][peak]),
            "peak_day": float(sim["time"][peak]),
            "peak_E": float(np.max(sim["E"])),
            "final_R": float(sim["R"][-1]),
            "total_infected": float(model.N - sim["S"][-1]),
        })

    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        "R0_basic = beta*r/gamma ignores latent infectiousness; effective_R0 = beta*r*(eps/sigma + 1/gamma).",
        "",
    ]
    for row in rows:
        lines.append(
            f"{row['scenario']}: epsilon={row['epsilon']:.2f}, R0_basic={row['R0_basic']:.3f}, "
            f"effective_R0={row['effective_R0']:.3f}, peak_I={row['peak_I']:.1f} "
            f"(day {row['peak_day']:.0f}), peak_E={row['peak_E']:.1f}, "
            f"final_R={row['final_R']:.1f}, total_infected={row['total_infected']:.1f}"
        )
    no_latent = rows[0]
    full_latent = rows[-1]
    lines.append("")
    lines.append(
        "Conclusion: latent infectiousness changes the total infected by "
        f"{full_latent['total_infected'] - no_latent['total_infected']:+.1f} individuals "
        f"and the peak infectious count by {full_latent['peak_I'] - no_latent['peak_I']:+.1f}."
    )
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines
