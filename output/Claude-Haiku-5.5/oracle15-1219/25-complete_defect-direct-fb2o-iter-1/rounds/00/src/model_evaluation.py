"""Model evaluation: prediction errors, sensitivity and latent-period studies."""

import math

import numpy as np

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
LATENT_EPSILONS = (0.0, 0.5, 1.0)


def compute_errors(observed, predicted):
    """Return MSE, MAE and RMSE between two equal-length series.

    Raises
    ------
    ValueError
        If the lengths differ, the series are empty or contain non-finite values.
    """
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must be non-empty and equal in length")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    err = pred - obs
    mse = float(np.mean(err ** 2))
    return {
        "MSE": mse,
        "MAE": float(np.mean(np.abs(err))),
        "RMSE": math.sqrt(mse),
    }


def compare_models(observed, predictions):
    """Compare several model predictions against observations.

    Parameters
    ----------
    observed : array-like
        Observed cumulative infections.
    predictions : dict[str, array-like]
        Predicted series per model name.

    Returns
    -------
    dict
        ``{"metrics": {name: {...}}, "best_model": name or None}``; the best
        model has the smallest MSE.
    """
    metrics = {name: compute_errors(observed, pred) for name, pred in predictions.items()}
    best = min(metrics, key=lambda name: metrics[name]["MSE"]) if metrics else None
    return {"metrics": metrics, "best_model": best}


def summarize_epidemic(result, population):
    """Summarise an epidemic trajectory.

    Returns
    -------
    dict
        ``peak_infected``, ``peak_day``, ``final_size`` (cumulative infections
        at the end, ``N - S``) and ``duration_days`` (days with I >= 1).
    """
    infected = np.asarray(result["I"], dtype=float)
    susceptible = np.asarray(result["S"], dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": peak_index,
        "final_size": float(population - susceptible[-1]),
        "duration_days": int(np.sum(infected >= 1.0)),
    }


def sensitivity_analysis(sir_base, seir_base, factors=SENSITIVITY_FACTORS):
    """One-at-a-time sensitivity analysis of the SIR and SEIR models.

    Each listed parameter is multiplied by every factor in ``factors`` while the
    others stay at their base values.

    Returns
    -------
    list[dict]
        One row per (model, parameter, factor) with the summary metrics.
    """
    rows = []
    specs = (
        ("SIR", SIRModel, sir_base, ("beta", "gamma")),
        ("SEIR", SEIRModel, seir_base, ("beta", "sigma", "gamma")),
    )
    for model_name, model_cls, base, params in specs:
        for param in params:
            for factor in factors:
                cfg = dict(base)
                cfg[param] = base[param] * factor
                result = model_cls(cfg).run_simulation()
                summary = summarize_epidemic(result, base["N"])
                rows.append(
                    {
                        "model": model_name,
                        "parameter": param,
                        "factor": factor,
                        "value": cfg[param],
                        "R0_basic": cfg["beta"] / cfg["gamma"],
                        **summary,
                    }
                )
    return rows


def _find_row(rows, model, param, factor):
    """Return the sensitivity row matching model, parameter and factor."""
    for row in rows:
        if (row["model"] == model and row["parameter"] == param
                and math.isclose(row["factor"], factor)):
            return row
    raise KeyError(f"no sensitivity row for {model}/{param}/{factor}")


def elasticities(rows, low=0.8, high=1.2, base=1.0):
    """Compute normalised central-difference sensitivities.

    The elasticity is ``((y_high - y_low) / y_base) / ((p_high - p_low) / p_base)``
    for the output metrics ``peak_infected`` and ``final_size``.

    Returns
    -------
    dict
        Mapping ``(model, parameter) -> {metric: elasticity}``.
    """
    pairs = []
    for row in rows:
        key = (row["model"], row["parameter"])
        if key not in pairs:
            pairs.append(key)
    result = {}
    for model, param in pairs:
        lo = _find_row(rows, model, param, low)
        hi = _find_row(rows, model, param, high)
        mid = _find_row(rows, model, param, base)
        values = {}
        for metric in ("peak_infected", "final_size"):
            y0 = mid[metric]
            if y0 == 0:
                values[metric] = float("nan")
                continue
            rel_out = (hi[metric] - lo[metric]) / y0
            rel_in = (hi["value"] - lo["value"]) / mid["value"]
            values[metric] = rel_out / rel_in
        result[(model, param)] = values
    return result


def latent_period_comparison(seir_base, epsilons=LATENT_EPSILONS):
    """Compare SEIR epidemics with and without infectiousness in the latent period.

    ``epsilon`` is the relative infectiousness of exposed individuals:
    0 means no infectiousness during incubation, 1 means full infectiousness.

    Returns
    -------
    list[dict]
        One row per epsilon with the summary metrics.
    """
    rows = []
    for eps in epsilons:
        cfg = dict(seir_base)
        cfg["E_infectiousness"] = float(eps)
        result = SEIRModel(cfg).run_simulation()
        summary = summarize_epidemic(result, cfg["N"])
        label = "no latent infectiousness" if eps == 0 else f"latent infectiousness {eps:g}"
        rows.append({"label": label, "epsilon": eps, **summary})
    return rows
