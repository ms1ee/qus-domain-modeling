"""Model comparison, sensitivity analysis, latent-period and isolation studies."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def prediction_errors(observed: Sequence[float], predicted: Sequence[float]):
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    diff = obs - pred
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def epidemic_metrics(time, infectious, removed, population: float) -> Dict[str, float]:
    """Peak infectious count, peak day and final epidemic size."""
    infectious = np.asarray(infectious, dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": float(np.asarray(time)[peak_index]),
        "final_size": float(np.asarray(removed)[-1] / population),
    }


def compare_predictions(processed: pd.DataFrame, sir_pred: dict, seir_pred: dict,
                        observed_i: np.ndarray, observed_r: np.ndarray) -> List[dict]:
    """Compare SIR, SEIR and a mean-value baseline against observed I and R."""
    baseline_i = np.full_like(observed_i, np.mean(observed_i), dtype=float)
    baseline_r = np.full_like(observed_r, np.mean(observed_r), dtype=float)
    predictions = {
        "SIR (fitted)": (sir_pred["I"], sir_pred["R"]),
        "SEIR (fitted)": (seir_pred["I"], seir_pred["R"]),
        "Mean baseline": (baseline_i, baseline_r),
    }
    rows = []
    for model_name, (pred_i, pred_r) in predictions.items():
        for series, obs, pred in (("I", observed_i, pred_i), ("R", observed_r, pred_r)):
            mse, mae = prediction_errors(obs, pred)
            rows.append({"model": model_name, "series": series, "mse": mse, "mae": mae})
    return rows


def write_model_comparison(rows: List[dict], path, notes: List[str]) -> Path:
    """Write the prediction accuracy table to a text file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Model prediction accuracy comparison", "=" * 40,
             f"{'Model':<16}{'Series':<8}{'MSE':>18}{'MAE':>18}"]
    for row in rows:
        lines.append(f"{row['model']:<16}{row['series']:<8}"
                     f"{row['mse']:>18.4f}{row['mae']:>18.4f}")
    best = min((r for r in rows if r["series"] == "I"), key=lambda r: r["mse"],
               default=None)
    if best is not None:
        lines.append("")
        lines.append(f"Best model for infectious series (lowest MSE): {best['model']}")
    lines += [""] + notes
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def _seir_metrics(config: dict) -> Dict[str, float]:
    """Run the SEIR model and return epidemic metrics plus R0."""
    model = SEIRModel(config)
    result = model.run_simulation()
    metrics = epidemic_metrics(result["time"], result["I"], result["R"], model.N)
    metrics["R0_basic"] = result["R0_basic"]
    return metrics


def sensitivity_analysis(base_config: dict, perturbation: float = 0.1) -> pd.DataFrame:
    """Perturb each SEIR parameter by +/- ``perturbation`` and record outputs."""
    if not 0.0 < perturbation < 1.0:
        raise ValueError("perturbation must lie in (0, 1)")
    rows = [{"parameter": "baseline", "perturbation": 0.0,
             "value": np.nan, **_seir_metrics(base_config)}]
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(base_config[name])
        for sign in (-1.0, 1.0):
            value = base_value * (1.0 + sign * perturbation)
            metrics = _seir_metrics({**base_config, name: value})
            rows.append({"parameter": name, "perturbation": sign * perturbation,
                         "value": value, **metrics})
    return pd.DataFrame(rows)


def sensitivity_indices(df: pd.DataFrame, perturbation: float) -> Dict[str, Dict[str, float]]:
    """Normalized sensitivity indices (relative output change per relative input change)."""
    indices: Dict[str, Dict[str, float]] = {}
    for name in SENSITIVITY_PARAMETERS:
        minus = df[(df["parameter"] == name) & (df["perturbation"] < 0)].iloc[0]
        plus = df[(df["parameter"] == name) & (df["perturbation"] > 0)].iloc[0]
        entry = {}
        for metric in ("peak_infectious", "final_size"):
            base = df[df["parameter"] == "baseline"][metric].iloc[0]
            if base == 0:
                entry[metric] = float("nan")
            else:
                entry[metric] = float(((plus[metric] - minus[metric]) / base)
                                      / (2.0 * perturbation))
        indices[name] = entry
    return indices


def write_sensitivity_results(df: pd.DataFrame, csv_path, summary_path,
                              perturbation: float) -> Dict[str, Dict[str, float]]:
    """Write the sensitivity CSV and a text summary; returns the indices."""
    csv_file = Path(csv_path)
    summary_file = Path(summary_path)
    csv_file.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_file, index=False)
    indices = sensitivity_indices(df, perturbation)
    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 40,
             f"Perturbation: +/-{perturbation * 100:.0f}%",
             "Index = relative output change / relative parameter change",
             f"{'Parameter':<10}{'Peak infectious index':>24}{'Final size index':>20}"]
    for name, entry in indices.items():
        lines.append(f"{name:<10}{entry['peak_infectious']:>24.4f}"
                     f"{entry['final_size']:>20.4f}")
    ranked = sorted(indices, key=lambda n: abs(indices[n]["peak_infectious"]),
                    reverse=True)
    if ranked:
        lines.append("")
        lines.append(f"Most influential parameter on peak infections: {ranked[0]}")
    summary_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return indices


def latent_period_comparison(base_config: dict, infectiousness_values: Sequence[float]) -> List[dict]:
    """Compare SEIR outcomes when exposed individuals are infectious to varying degrees."""
    rows = []
    for eps in infectiousness_values:
        metrics = _seir_metrics({**base_config, "latent_infectiousness": float(eps)})
        label = ("not infectious during incubation" if eps == 0
                 else f"infectiousness factor {eps:g} during incubation")
        rows.append({"latent_infectiousness": float(eps), "label": label, **metrics})
    return rows


def write_latent_period_comparison(rows: List[dict], path) -> Path:
    """Write the latent-period comparison table and a short conclusion."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Infectiousness during the incubation period (SEIR)", "=" * 40,
             f"{'Scenario':<42}{'R0':>8}{'PeakI':>12}{'PeakDay':>10}{'FinalSize':>12}"]
    for row in rows:
        lines.append(f"{row['label']:<42}{row['R0_basic']:>8.3f}"
                     f"{row['peak_infectious']:>12.1f}{row['peak_day']:>10.1f}"
                     f"{row['final_size']:>12.4f}")
    if len(rows) >= 2:
        base, other = rows[0], rows[-1]
        lines.append("")
        lines.append(f"Final size change vs. non-infectious incubation: "
                     f"{(other['final_size'] - base['final_size']) * 100:+.2f} percentage points")
        lines.append(f"Peak infectious change: "
                     f"{other['peak_infectious'] - base['peak_infectious']:+.1f} individuals")
        lines.append("Conclusion: infectiousness during incubation "
                     + ("accelerates and enlarges the epidemic."
                        if other["final_size"] > base["final_size"]
                        else "does not enlarge the epidemic in this setting."))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def run_isolation_scenarios(base_config: dict, enhanced_q: float) -> Dict[str, dict]:
    """Solve the isolation model without isolation, with the PRD q, and with a strong q."""
    scenarios = {
        "No isolation (q=0)": 0.0,
        f"PRD isolation (q={base_config['q']:g})": float(base_config["q"]),
        f"Enhanced isolation (q={enhanced_q:g})": float(enhanced_q),
    }
    curves = {}
    for label, q_value in scenarios.items():
        model = IsolationSEIRModel({**base_config, "q": q_value})
        model.solve_ode()
        curves[label] = {"time": model.time, "S": model.S, "E": model.E,
                         "I": model.I, "R": model.R, "Sq": model.Sq,
                         "Eq": model.Eq, "H": model.H, "N": model.N}
    return curves


def isolation_effect_summary(curves: Dict[str, dict]) -> List[str]:
    """Text lines comparing peak infections and final attack rate between scenarios."""
    lines = []
    baseline = None
    for label, curve in curves.items():
        peak = float(np.max(curve["I"]))
        attack = 1.0 - float(curve["S"][-1] / curve["N"])
        if baseline is None:
            baseline = (peak, attack)
            lines.append(f"{label}: peak infectious={peak:.1f}, "
                         f"final attack rate={attack * 100:.2f}%")
        else:
            lines.append(f"{label}: peak infectious={peak:.1f} "
                         f"({(peak - baseline[0]) / max(baseline[0], 1e-12) * 100:+.2f}% vs none), "
                         f"final attack rate={attack * 100:.2f}% "
                         f"({(attack - baseline[1]) * 100:+.2f} pp vs none)")
    return lines


def spatial_isolation_comparison(spatial_config: dict, seeds: Sequence[int]) -> Dict[str, dict]:
    """Average spatial outcomes over seeds with and without isolation."""
    variants = {"with_isolation": {}, "without_isolation": {"v1": 0.0, "v2": 0.0}}
    summary: Dict[str, dict] = {}
    for label, overrides in variants.items():
        peaks, attacks = [], []
        for seed in seeds:
            model = SpatialBrownianModel({**spatial_config, **overrides, "seed": seed})
            result = model.run_simulation()
            total = float(model.num_individuals)
            peaks.append(float(np.max(result["I"])))
            attacks.append(1.0 - float(result["S"][-1]) / total)
        summary[label] = {"peak_infectious": float(np.mean(peaks)),
                          "final_attack_rate": float(np.mean(attacks)),
                          "seeds": len(seeds)}
    return summary
