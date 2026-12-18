"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""
import logging
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

MODEL_SPECS = {
    "SI": {
        "params": ["beta"],
        "bounds": ([1e-4], [5.0]),
        "starts": [[0.1], [0.5], [1.0]],
        "observed": ["I"],
    },
    "SIR": {
        "params": ["beta", "gamma"],
        "bounds": ([1e-4, 1e-4], [5.0, 2.0]),
        "starts": [[0.2, 0.1], [0.5, 0.2], [0.1, 0.05]],
        "observed": ["I", "R"],
    },
    "SEIR": {
        "params": ["beta", "sigma", "gamma"],
        "bounds": ([1e-4, 1e-3, 1e-4], [5.0, 2.0, 2.0]),
        "starts": [[0.3, 0.2, 0.1], [0.6, 0.3, 0.15], [0.2, 0.1, 0.05]],
        "observed": ["E", "I", "R"],
    },
}


def _scale(values):
    """Positive normalisation scale for a series."""
    magnitude = float(np.max(np.abs(values)))
    return magnitude if magnitude > 0 else 1.0


def simulate_model(name, params, data, N, dt):
    """Run the named model from the initial state of ``data``.

    The simulation covers len(data["I"]) - 1 days. Returns the model's output
    dictionary (arrays of length len(data["I"])).
    """
    days = len(data["I"]) - 1
    init = {key: float(data[key][0]) for key in ("S", "E", "I", "R")}
    if name == "SI":
        model = SIModel({"N": N, "beta": params["beta"], "r": 1.0,
                         "S0": init["S"], "I0": init["I"],
                         "days": days, "dt": dt})
    elif name == "SIR":
        model = SIRModel({"N": N, "beta": params["beta"],
                          "gamma": params["gamma"], "S0": init["S"],
                          "I0": init["I"], "R0": init["R"],
                          "days": days, "dt": dt})
    elif name == "SEIR":
        model = SEIRModel({"N": N, "beta": params["beta"],
                           "sigma": params["sigma"], "gamma": params["gamma"],
                           "S0": init["S"], "E0": init["E"], "I0": init["I"],
                           "R0": init["R"], "days": days, "dt": dt})
    else:
        raise ValueError(f"unknown model {name!r}")
    return model.run_simulation()


class ParameterEstimator:
    """Least-squares fitting of epidemic models to daily S, E, I, R data."""

    def __init__(self, N, data, dt=0.25):
        self.N = float(N)
        if self.N <= 0:
            raise ValueError("population N must be positive")
        self.data = {key: np.asarray(data[key], dtype=float)
                     for key in ("S", "E", "I", "R")}
        if len(self.data["I"]) < 3:
            raise ValueError("at least three observations are required")
        if not 0 < dt <= 1:
            raise ValueError("dt must lie in (0, 1]")
        self.dt = float(dt)

    @staticmethod
    def _standard_errors(result):
        """Approximate standard errors from the Gauss-Newton covariance."""
        jac = result.jac
        dof = max(result.fun.size - jac.shape[1], 1)
        residual_var = 2.0 * result.cost / dof
        cov = np.linalg.pinv(jac.T @ jac) * residual_var
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))

    def fit(self, name):
        """Fit the named model ('SI', 'SIR' or 'SEIR') using multi-start LSQ.

        Returns a dict with parameters, standard_errors, rmse per observed
        compartment, cost, success and message (plus R0 for SIR/SEIR).
        Raises RuntimeError if every starting point fails.
        """
        if name not in MODEL_SPECS:
            raise ValueError(f"unknown model {name!r}")
        spec = MODEL_SPECS[name]
        observed = spec["observed"]
        param_names = spec["params"]
        for key in observed:
            if key not in self.data:
                raise ValueError(f"data does not contain series {key}")
        scales = {key: _scale(self.data[key]) for key in observed}

        def residuals(p):
            sim = simulate_model(name, dict(zip(param_names, p)), self.data,
                                 self.N, self.dt)
            return np.concatenate([(sim[k][1:] - self.data[k][1:]) / scales[k]
                                   for k in observed])

        best = None
        for start in spec["starts"]:
            try:
                result = least_squares(residuals, np.asarray(start, float),
                                       bounds=spec["bounds"], x_scale="jac",
                                       max_nfev=200)
            except (ValueError, FloatingPointError) as exc:
                logger.warning("%s fit from start %s failed: %s",
                               name, start, exc)
                continue
            if best is None or result.cost < best.cost:
                best = result
        if best is None:
            raise RuntimeError(f"parameter estimation failed for {name}")

        params = {p: float(v) for p, v in zip(param_names, best.x)}
        standard_errors = self._standard_errors(best)
        sim = simulate_model(name, params, self.data, self.N, self.dt)
        rmse = {k: float(np.sqrt(np.mean((sim[k] - self.data[k]) ** 2)))
                for k in observed}
        output = {
            "model": name,
            "parameters": params,
            "standard_errors": {p: float(s)
                                for p, s in zip(param_names, standard_errors)},
            "rmse": rmse,
            "cost": float(best.cost),
            "success": bool(best.success),
            "message": str(best.message),
        }
        if "beta" in params and "gamma" in params:
            output["R0"] = params["beta"] / params["gamma"]
        return output


def write_parameter_estimation(fits, path):
    """Write the fitted parameters, errors and fit statistics to a text file."""
    lines = [
        "Parameter estimation results",
        "Method: nonlinear least squares (scipy.optimize.least_squares, "
        "multi-start)",
        "Errors: standard errors from the Gauss-Newton covariance matrix",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name)
        lines.append(f"Model: {name}")
        if fit is None:
            lines.extend(["  estimation failed", ""])
            continue
        for param, value in fit["parameters"].items():
            error = fit["standard_errors"][param]
            lines.append(f"  {param} = {value:.6g} +/- {error:.3g}")
        if "R0" in fit:
            lines.append(f"  R0 (beta/gamma) = {fit['R0']:.4g}")
        for key, value in fit["rmse"].items():
            lines.append(f"  RMSE({key}) = {value:.4f}")
        lines.append(f"  cost = {fit['cost']:.6g}, converged = "
                     f"{fit['success']}, message = {fit['message']}")
        lines.append("")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target
