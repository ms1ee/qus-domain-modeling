"""Least-squares parameter estimation for the SI, SIR and SEIR models.

Each model is fitted to the first 80% of the observed daily series (training
window). The fitted model is then integrated over the whole series so that
the remaining days can be used as a prediction (test) window.
"""

import logging

import numpy as np
from scipy.optimize import least_squares

import report
from config import HUBEI_POPULATION, TRAIN_FRACTION
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

LOGGER = logging.getLogger(__name__)
MIN_OBSERVATIONS = 5


def _initial_values(observed):
    """Initial compartment values taken from the first observed day."""
    return {
        "I0": max(float(observed["I"][0]), 1.0),
        "E0": max(float(observed["E"][0]), 0.0),
        "R0": max(float(observed["R"][0]), 0.0),
    }


def _fit_model(name, names, x0, bounds, simulate, variables, observed, n_train):
    """Fit parameters ``names`` by least squares on the first ``n_train`` days.

    Args:
        simulate: callable mapping a parameter dict to a dict of full-length
            predicted arrays for the variables in ``variables``.

    Returns:
        dict describing the fit (parameters, standard errors, predictions).
    """
    targets = {var: observed[var][:n_train] for var in variables}

    def residual_fn(x):
        prediction = simulate(dict(zip(names, x)))
        return np.concatenate([prediction[var][:n_train] - targets[var] for var in variables])

    lower = [low for low, _ in bounds]
    upper = [high for _, high in bounds]
    fit = least_squares(residual_fn, np.asarray(x0, dtype=float),
                        bounds=(lower, upper), method="trf", x_scale="jac", max_nfev=500)

    params = {name_: float(value) for name_, value in zip(names, fit.x)}
    dof = max(fit.fun.size - len(names), 1)
    residual_sq = float(fit.fun @ fit.fun) / dof
    try:
        covariance = residual_sq * np.linalg.pinv(fit.jac.T @ fit.jac)
        std_errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
    except np.linalg.LinAlgError:
        std_errors = np.full(len(names), np.nan)

    prediction = simulate(params)
    return {
        "model": name,
        "success": bool(fit.success),
        "message": str(fit.message),
        "params": params,
        "std_errors": dict(zip(names, (float(v) for v in std_errors))),
        "R0": None,
        "variables": list(variables),
        "n_train": n_train,
        "observed": {var: observed[var] for var in variables},
        "predictions": {var: prediction[var] for var in variables},
        "cost": float(fit.cost),
    }


def _fit_si(observed, population, days, n_train):
    init = _initial_values(observed)

    def simulate(p):
        out = SIModel({"N": population, "beta": p["beta"], "r": 1.0,
                       "I0": init["I0"], "days": days, "dt": 1.0}).run_simulation()
        return {"I": out["I"]}

    return _fit_model("SI", ["beta"], [0.3], [(1e-6, 10.0)], simulate, ["I"],
                      observed, n_train)


def _fit_sir(observed, population, days, n_train):
    init = _initial_values(observed)

    def simulate(p):
        out = SIRModel({"N": population, "beta": p["beta"], "gamma": p["gamma"],
                        "I0": init["I0"], "R0": init["R0"],
                        "days": days, "dt": 1.0}).run_simulation()
        return {"I": out["I"], "R": out["R"]}

    result = _fit_model("SIR", ["beta", "gamma"], [0.3, 0.1],
                        [(1e-6, 10.0), (1e-6, 10.0)], simulate, ["I", "R"],
                        observed, n_train)
    result["R0"] = result["params"]["beta"] / result["params"]["gamma"]
    return result


def _fit_seir(observed, population, days, n_train):
    init = _initial_values(observed)

    def simulate(p):
        out = SEIRModel({"N": population, "beta": p["beta"], "sigma": p["sigma"],
                         "gamma": p["gamma"], "E0": init["E0"], "I0": init["I0"],
                         "R0": init["R0"], "days": days, "dt": 1.0}).run_simulation()
        return {"E": out["E"], "I": out["I"], "R": out["R"]}

    result = _fit_model("SEIR", ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1],
                        [(1e-6, 10.0)] * 3, simulate, ["E", "I", "R"],
                        observed, n_train)
    result["R0"] = result["params"]["beta"] / result["params"]["gamma"]
    return result


def _failed_result(name, message, variables, observed, n_train):
    """Placeholder result for a model whose fit raised an exception."""
    return {
        "model": name, "success": False, "message": message, "params": {},
        "std_errors": {}, "R0": None, "variables": list(variables),
        "n_train": n_train, "observed": {v: observed[v] for v in variables},
        "predictions": None, "cost": float("nan"),
    }


def estimate_all(compartments, population=HUBEI_POPULATION, train_fraction=TRAIN_FRACTION):
    """Fit SI, SIR and SEIR models to the processed compartments.

    Args:
        compartments: DataFrame with columns "S", "E", "I", "R".
        population: total population N used by the models.
        train_fraction: fraction of days used for fitting.

    Returns:
        list of result dicts (one per model, in the order SI, SIR, SEIR).

    Raises:
        ValueError: if there are too few observations.
    """
    observed = {key: compartments[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
    n_obs = len(observed["I"])
    if n_obs < MIN_OBSERVATIONS:
        raise ValueError(f"At least {MIN_OBSERVATIONS} observations are required")
    n_train = min(max(int(round(n_obs * train_fraction)), 3), n_obs)
    days = n_obs - 1

    fitters = [
        ("SI", ["I"], _fit_si),
        ("SIR", ["I", "R"], _fit_sir),
        ("SEIR", ["E", "I", "R"], _fit_seir),
    ]
    results = []
    for name, variables, fitter in fitters:
        try:
            result = fitter(observed, population, days, n_train)
            LOGGER.info("%s fit finished: %s", name, result["params"])
        except Exception as exc:  # keep the other models even if one fit fails
            LOGGER.error("%s parameter estimation failed: %s", name, exc)
            result = _failed_result(name, str(exc), variables, observed, n_train)
        results.append(result)
    return results


def _training_rmse(result):
    """Root-mean-square error over the training window (all fitted variables)."""
    n = result["n_train"]
    errors = [result["predictions"][v][:n] - result["observed"][v][:n]
              for v in result["variables"]]
    return float(np.sqrt(np.mean(np.concatenate(errors) ** 2)))


def format_estimation(results):
    """Return the human-readable lines of the parameter estimation report."""
    lines = ["Parameter estimation results (least-squares fit to Hubei COVID-19 data)", ""]
    for res in results:
        lines.append(f"Model: {res['model']}")
        status = "converged" if res["success"] else "not converged / failed"
        lines.append(f"  Status: {status} ({res['message']})")
        if res["predictions"] is None:
            lines.append("  No estimates available.")
            lines.append("")
            continue
        for name, value in res["params"].items():
            lines.append(f"  {name} = {value:.6g} +/- {res['std_errors'][name]:.3g}")
        if res["R0"] is not None:
            lines.append(f"  R0 = beta/gamma = {res['R0']:.4f}")
        lines.append(f"  Training window: {res['n_train']} days")
        lines.append(f"  Training RMSE = {_training_rmse(res):.4f}")
        lines.append("")
    return lines


def save_estimation_results(results, path):
    """Write the estimation results to ``path`` (directories must exist)."""
    report.write_lines(format_estimation(results), path)
