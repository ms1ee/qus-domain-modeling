"""Parameter estimation for SI, SIR and SEIR models fitted to daily Hubei data."""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

STATE_NAMES = {"SI": ("S", "I"), "SIR": ("S", "I", "R"), "SEIR": ("S", "E", "I", "R")}
MODEL_PARAMETERS = {"SI": ("beta",), "SIR": ("beta", "gamma"),
                    "SEIR": ("beta", "sigma", "gamma")}
MODEL_TARGETS = {"SI": ("I",), "SIR": ("I", "R"), "SEIR": ("I", "R")}
PARAMETER_BOUNDS = {"beta": (1e-4, 5.0), "gamma": (1e-4, 2.0), "sigma": (1e-3, 2.0)}
INITIAL_GUESSES = {
    "SI": [(0.1,), (0.5,), (1.0,)],
    "SIR": [(0.2, 0.05), (0.5, 0.2), (1.0, 0.5)],
    "SEIR": [(0.3, 0.2, 0.1), (0.6, 0.3, 0.2), (1.0, 0.5, 0.3)],
}
PENALTY = 1e3


def error_metrics(y_true, y_pred):
    """Return MSE, MAE and RMSE between observed and predicted arrays."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    diff = y_pred - y_true
    mse = float(np.mean(diff ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(diff))), "RMSE": float(np.sqrt(mse))}


def _rhs(name, params, population):
    """Build the right-hand side function for a model with given parameters."""
    values = dict(zip(MODEL_PARAMETERS[name], params))
    beta = float(values["beta"])
    gamma = float(values.get("gamma", 0.0))
    sigma = float(values.get("sigma", 0.0))
    n_pop = float(population)

    if name == "SI":
        def rhs(_t, y):
            s_val, i_val = y
            infection = beta * s_val * i_val / n_pop
            return [-infection, infection]
    elif name == "SIR":
        def rhs(_t, y):
            s_val, i_val, _r = y
            infection = beta * s_val * i_val / n_pop
            return [-infection, infection - gamma * i_val, gamma * i_val]
    else:
        def rhs(_t, y):
            s_val, e_val, i_val, _r = y
            infection = beta * s_val * i_val / n_pop
            return [-infection, infection - sigma * e_val, sigma * e_val - gamma * i_val,
                    gamma * i_val]
    return rhs


def simulate_model(name, params, initial, population, t_eval):
    """Integrate the named model; returns {state: array} or None if it fails."""
    names = STATE_NAMES[name]
    y0 = [float(initial[s]) for s in names]
    rhs = _rhs(name, params, population)
    try:
        sol = solve_ivp(rhs, (float(t_eval[0]), float(t_eval[-1])), y0, t_eval=t_eval,
                        method="LSODA", rtol=1e-6, atol=1e-6)
    except Exception as exc:  # numerical failure inside the integrator
        logger.debug("simulation failed for %s: %s", name, exc)
        return None
    if not sol.success or sol.y.shape[1] != len(t_eval) or not np.all(np.isfinite(sol.y)):
        return None
    return {state: sol.y[i] for i, state in enumerate(names)}


def _numerical_jacobian(func, x, rel_step=1e-5):
    """Central-difference Jacobian of func at x."""
    x = np.asarray(x, dtype=float)
    f0 = func(x)
    jac = np.zeros((f0.size, x.size))
    for j in range(x.size):
        h = rel_step * max(abs(x[j]), 1e-3)
        x_plus = x.copy()
        x_minus = x.copy()
        x_plus[j] += h
        x_minus[j] -= h
        jac[:, j] = (func(x_plus) - func(x_minus)) / (2.0 * h)
    return jac


class ParameterEstimator:
    """Fit SI, SIR and SEIR models to daily S, E, I, R data (I and R are fitted)."""

    def __init__(self, daily_data, population):
        if daily_data is None or len(daily_data) < 5:
            raise ValueError("at least 5 days of daily data are required for estimation")
        if population is None or population <= 0:
            raise ValueError("population must be positive")
        self.N = float(population)
        self.t = np.arange(len(daily_data), dtype=float)
        self.observed = {k: daily_data[k].to_numpy(dtype=float) for k in ("S", "E", "I", "R")}
        self.scale = {k: max(float(np.max(np.abs(self.observed[k]))), 1.0) for k in ("I", "R")}

    def initial_state(self, name):
        """Initial compartment values taken from the first day of data."""
        e0 = float(self.observed["E"][0])
        i0 = max(float(self.observed["I"][0]), 1.0)
        r0 = float(self.observed["R"][0])
        if name == "SI":
            s0 = self.N - i0
        elif name == "SIR":
            s0 = self.N - i0 - r0
        else:
            s0 = self.N - e0 - i0 - r0
        return {"S": s0, "E": e0, "I": i0, "R": r0}

    def residual(self, name, params):
        """Scaled residual vector between simulation and observations."""
        init = self.initial_state(name)
        targets = MODEL_TARGETS[name]
        sim = simulate_model(name, params, init, self.N, self.t)
        if sim is None:
            return np.full(len(targets) * self.t.size, PENALTY)
        return np.concatenate([(sim[k] - self.observed[k]) / self.scale[k] for k in targets])

    def fit_model(self, name):
        """Estimate parameters with multi-start least squares plus Nelder-Mead refinement."""
        names = MODEL_PARAMETERS[name]
        lower = np.array([PARAMETER_BOUNDS[p][0] for p in names])
        upper = np.array([PARAMETER_BOUNDS[p][1] for p in names])

        def objective(x):
            return self.residual(name, x)

        candidates = []
        for guess in INITIAL_GUESSES[name]:
            x0 = np.clip(np.array(guess, dtype=float), lower + 1e-6, upper - 1e-6)
            try:
                ls_res = least_squares(objective, x0, bounds=(lower, upper),
                                       method="trf", max_nfev=200)
                candidates.append(("least_squares (trf)", ls_res.x))
                nm_res = minimize(lambda x: float(np.sum(objective(x) ** 2)), ls_res.x,
                                  method="Nelder-Mead", bounds=list(zip(lower, upper)),
                                  options={"maxiter": 300, "xatol": 1e-8, "fatol": 1e-10})
                candidates.append(("Nelder-Mead refinement", np.clip(nm_res.x, lower, upper)))
            except Exception as exc:
                logger.warning("%s fit from guess %s failed: %s", name, guess, exc)
        if not candidates:
            raise RuntimeError(f"no successful optimisation for model {name}")

        best = None
        for method, x in candidates:
            sse = float(np.sum(objective(x) ** 2))
            if best is None or sse < best[2]:
                best = (method, x, sse)
        method, x, sse = best
        return self._summarise(name, x, method, sse)

    def _summarise(self, name, x, method, sse):
        """Compute standard errors, error metrics and fitted trajectories."""
        names = MODEL_PARAMETERS[name]
        resid = self.residual(name, x)
        n_obs, n_par = resid.size, len(x)
        jac = _numerical_jacobian(lambda z: self.residual(name, z), x)
        dof = max(n_obs - n_par, 1)
        s2 = sse / dof
        try:
            cov = s2 * np.linalg.inv(jac.T @ jac)
        except np.linalg.LinAlgError:
            cov = s2 * np.linalg.pinv(jac.T @ jac)
        std_err = np.sqrt(np.abs(np.diag(cov)))

        params = {k: float(v) for k, v in zip(names, x)}
        errors = {k: float(v) for k, v in zip(names, std_err)}
        rel = {k: (100.0 * errors[k] / abs(params[k]) if params[k] != 0 else float("nan"))
               for k in names}
        init = self.initial_state(name)
        sim = simulate_model(name, x, init, self.N, self.t)
        if sim is None:
            raise RuntimeError(f"final parameters of {name} did not yield a valid simulation")
        metrics = {k: error_metrics(self.observed[k], sim[k]) for k in MODEL_TARGETS[name]}
        r0_value = None
        if "gamma" in params and params["gamma"] > 0:
            r0_value = params["beta"] / params["gamma"]
        return {
            "model": name, "method": method, "parameters": params,
            "standard_errors": errors, "relative_errors_pct": rel, "R0": r0_value,
            "sse": sse, "initial_state": init, "fitted": sim, "metrics": metrics,
        }

    def fit_all(self):
        """Fit SI, SIR and SEIR; failures are recorded instead of raised."""
        results = {}
        for name in MODEL_PARAMETERS:
            try:
                results[name] = self.fit_model(name)
                logger.info("%s fitted: %s", name, results[name]["parameters"])
            except Exception as exc:
                logger.error("estimation for %s failed: %s", name, exc)
                results[name] = {"model": name, "error": str(exc)}
        return results


def write_estimation_report(fits, path, data_description=""):
    """Write parameter estimates, standard errors and fit errors to a text file."""
    lines = ["PARAMETER ESTIMATION RESULTS", "=" * 70]
    if data_description:
        lines.append(f"Data: {data_description}")
    lines.append("")
    for name, res in fits.items():
        if "error" in res:
            lines.append(f"{name}: estimation failed ({res['error']})")
            lines.append("")
            continue
        lines.append(f"Model: {name}")
        lines.append(f"  fitting method : {res['method']}")
        for param, value in res["parameters"].items():
            se = res["standard_errors"][param]
            rel = res["relative_errors_pct"][param]
            lines.append(f"  {param:<8} = {value:.6f} +/- {se:.6f} "
                         f"(relative error {rel:.2f}%)")
        if res.get("R0") is not None:
            lines.append(f"  R0 = beta/gamma = {res['R0']:.4f}")
        init = res["initial_state"]
        lines.append("  initial state  : " + ", ".join(f"{k}={v:.1f}" for k, v in init.items()))
        for target, metric in res["metrics"].items():
            lines.append(f"  {target} fit error: MSE={metric['MSE']:.4g}, "
                         f"MAE={metric['MAE']:.4g}, RMSE={metric['RMSE']:.4g}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)
