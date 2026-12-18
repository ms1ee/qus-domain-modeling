"""Model evaluation: prediction errors, sensitivity and latent-period studies."""

import logging

import numpy as np
import pandas as pd

import io_utils
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


def mse(observed, predicted):
    """Mean squared error between two equal-shaped arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: {obs.shape} vs {pred.shape}")
    if obs.size == 0:
        raise ValueError("empty arrays")
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error between two equal-shaped arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: {obs.shape} vs {pred.shape}")
    if obs.size == 0:
        raise ValueError("empty arrays")
    return float(np.mean(np.abs(obs - pred)))


def compare_models(observed, predictions, path=None):
    """Compute MSE and MAE of each model for each observed variable.

    observed: {variable: array}; predictions: {model name: {variable: array}}.
    When path is given the comparison table and conclusion are written there.
    Returns a DataFrame with columns model, variable, MSE, MAE.
    """
    rows = []
    for name, pred in predictions.items():
        for variable, obs in observed.items():
            if variable not in pred:
                continue
            rows.append({"model": name, "variable": variable,
                         "MSE": mse(obs, pred[variable]),
                         "MAE": mae(obs, pred[variable])})
    if not rows:
        raise ValueError("no comparable predictions were supplied")
    table = pd.DataFrame(rows)
    ranking = table.groupby("model")["MSE"].mean().sort_values()
    best = ranking.index[0]
    if path is not None:
        lines = ["Model prediction accuracy comparison", "=" * 50,
                 table.to_string(index=False, float_format=lambda v: f"{v:.6g}"),
                 "", "Average MSE ranking (lower is better):"]
        for name, value in ranking.items():
            lines.append(f"  {name}: {value:.6g}")
        lines.append("")
        lines.append(f"Conclusion: {best} gives the smallest average MSE "
                     f"and is the most accurate of the compared models.")
        io_utils.write_text(path, "\n".join(lines) + "\n")
    return table


def epidemic_metrics(result):
    """Peak infectious count, peak day and final recovered count of a run."""
    infectious = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infected": float(infectious[peak_index]),
        "peak_day": peak_index,
        "final_recovered": float(np.asarray(result["R"], dtype=float)[-1]),
    }


def _elasticity(base_value, low_value, high_value, base_param, low_param, high_param):
    """Relative change of an output divided by relative change of a parameter."""
    if base_value == 0 or base_param == 0 or high_param == low_param:
        return float("nan")
    output_change = (high_value - low_value) / base_value
    param_change = (high_param - low_param) / base_param
    return output_change / param_change


def sensitivity_analysis(sir_base, seir_base, factors=SENSITIVITY_FACTORS):
    """One-at-a-time sensitivity analysis of SIR and SEIR parameters.

    Each parameter is multiplied by each factor while the other parameters are
    held at their base values. Returns (DataFrame of runs, list of summary lines).
    """
    rows = []
    summary = ["Sensitivity analysis (one-at-a-time parameter variation)", "=" * 60]
    specs = [("SIR", SIRModel, sir_base, ("beta", "gamma")),
             ("SEIR", SEIRModel, seir_base, ("beta", "sigma", "gamma"))]
    lowest, highest = min(factors), max(factors)
    for model_name, cls, base, params in specs:
        base_metrics = epidemic_metrics(cls(dict(base)).run_simulation())
        for param in params:
            base_value = float(base[param])
            low_metrics = high_metrics = None
            for factor in factors:
                cfg = dict(base)
                cfg[param] = base_value * factor
                metrics = epidemic_metrics(cls(cfg).run_simulation())
                rows.append({"model": model_name, "parameter": param,
                             "factor": factor, "value": cfg[param], **metrics})
                if factor == lowest:
                    low_metrics = metrics
                if factor == highest:
                    high_metrics = metrics
            elasticity = _elasticity(base_metrics["peak_infected"],
                                     low_metrics["peak_infected"],
                                     high_metrics["peak_infected"],
                                     base_value, base_value * lowest,
                                     base_value * highest)
            summary.append(f"{model_name} {param}: base={base_value:.6g}, "
                           f"peak infected elasticity={elasticity:.4f}, "
                           f"final recovered range="
                           f"[{min(r['final_recovered'] for r in rows if r['model'] == model_name and r['parameter'] == param):.6g}, "
                           f"{max(r['final_recovered'] for r in rows if r['model'] == model_name and r['parameter'] == param):.6g}]")
    if rows:
        table = pd.DataFrame(rows)
        ranked = table.groupby(["model", "parameter"])["peak_infected"].agg(
            lambda s: float(s.max() - s.min()))
        summary.append("")
        summary.append("Peak infected range across the factor grid "
                       "(larger = more influential):")
        for (model_name, param), spread in ranked.items():
            summary.append(f"  {model_name} {param}: {spread:.6g}")
        most = ranked.idxmax()
        summary.append(f"Most influential parameter: {most[0]} {most[1]}.")
    else:
        table = pd.DataFrame(columns=["model", "parameter", "factor", "value",
                                      "peak_infected", "peak_day", "final_recovered"])
    return table, summary


def latent_period_comparison(base_seir, infectivities=(0.0, 0.5, 1.0), path=None):
    """Compare SEIR epidemics with different infectiousness during incubation.

    infectivities: relative infectiousness of exposed individuals (0 = not
    infectious, the standard SEIR assumption). Returns a DataFrame; when path
    is given a text comparison is written there.
    """
    rows = []
    for eps in infectivities:
        cfg = dict(base_seir)
        cfg["latent_infectivity"] = float(eps)
        model = SEIRModel(cfg)
        result = model.run_simulation()
        metrics = epidemic_metrics(result)
        total_infected = float(model.N - result["S"][-1])
        rows.append({"latent_infectivity": float(eps),
                     "peak_infected": metrics["peak_infected"],
                     "peak_day": metrics["peak_day"],
                     "final_recovered": metrics["final_recovered"],
                     "total_infected": total_infected})
    table = pd.DataFrame(rows)
    baseline = table.loc[table["latent_infectivity"] == 0.0, "total_infected"]
    if path is not None:
        lines = ["Latent (incubation) period infectiousness comparison",
                 "=" * 60,
                 "latent_infectivity = 0 : exposed individuals are not infectious (standard SEIR)",
                 "latent_infectivity > 0 : exposed individuals transmit with that relative weight",
                 "",
                 table.to_string(index=False, float_format=lambda v: f"{v:.6g}")]
        if len(baseline):
            base_total = float(baseline.iloc[0])
            lines.append("")
            for _, row in table.iterrows():
                if row["latent_infectivity"] == 0.0:
                    continue
                diff = row["total_infected"] - base_total
                lines.append(f"Infectiousness {row['latent_infectivity']:.2f}: total infected changes by "
                             f"{diff:+.6g} relative to the non-infectious latent period.")
        io_utils.write_text(path, "\n".join(lines) + "\n")
    return table
