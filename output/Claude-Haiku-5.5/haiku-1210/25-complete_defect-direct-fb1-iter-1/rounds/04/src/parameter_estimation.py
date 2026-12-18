"""Parameter estimation for the SIR and SEIR models using real data."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from validation import check_positive


def _integrate(rhs, y0, t_eval: np.ndarray) -> np.ndarray:
    """Integrate an ODE system and sample it at ``t_eval``."""
    sol = solve_ivp(
        rhs,
        (float(t_eval[0]), float(t_eval[-1])),
        y0,
        t_eval=t_eval,
        rtol=1e-6,
        atol=1e-6,
    )
    if not sol.success or sol.y.shape[1] != len(t_eval):
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return np.clip(sol.y, 0.0, None)


def _simulate_sir(beta, gamma, y0, t_eval, population) -> np.ndarray:
    def rhs(_t, y):
        s, i, _r = y
        infection = beta * s * i / population
        return [-infection, infection - gamma * i, gamma * i]

    return _integrate(rhs, y0, t_eval)


def _simulate_seir(beta, sigma, gamma, y0, t_eval, population) -> np.ndarray:
    def rhs(_t, y):
        s, e, i, _r = y
        infection = beta * s * i / population
        return [
            -infection,
            infection - sigma * e,
            sigma * e - gamma * i,
            gamma * i,
        ]

    return _integrate(rhs, y0, t_eval)


def _standard_errors(result, n_params: int) -> np.ndarray:
    """Approximate standard errors from the Gauss-Newton covariance."""
    jac = result.jac
    m = jac.shape[0]
    dof = max(m - n_params, 1)
    s2 = 2.0 * result.cost / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _multi_start_fit(residuals, starts, lower, upper):
    """Run least squares from several starting points and keep the best."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(
                residuals,
                x0=np.asarray(x0, dtype=float),
                bounds=(lower, upper),
                method="trf",
                max_nfev=2000,
            )
        except Exception:  # noqa: BLE001 - try the next starting point
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("all parameter estimation starts failed")
    return best


def _rmse(sim: np.ndarray, obs: np.ndarray) -> float:
    return float(np.sqrt(np.mean((sim - obs) ** 2)))


class ParameterEstimator:
    """Fit SIR and SEIR parameters to observed daily S/E/I/R data."""

    def __init__(self, observed: dict, population: float) -> None:
        self.N = check_positive("population", population)
        for key in ("E", "I", "R"):
            if key not in observed:
                raise ValueError(f"observed data is missing series '{key}'")
        self.observed = {
            key: np.asarray(observed[key], dtype=float) for key in ("E", "I", "R")
        }
        lengths = {len(v) for v in self.observed.values()}
        if len(lengths) != 1:
            raise ValueError("observed series must have equal lengths")
        self.n = lengths.pop()
        if self.n < 5:
            raise ValueError("at least 5 observations are required for fitting")
        for key, arr in self.observed.items():
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"observed series '{key}' contains non-finite values")
        self.t = np.arange(self.n, dtype=float)

    def fit_sir(self) -> dict:
        """Estimate beta and gamma of the SIR model from I and R data."""
        i_obs = self.observed["I"]
        r_obs = self.observed["R"]
        i0, r0 = float(i_obs[0]), float(r_obs[0])
        y0 = np.array([self.N - i0 - r0, i0, r0])
        scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

        def residuals(p):
            try:
                sim = _simulate_sir(p[0], p[1], y0, self.t, self.N)
            except Exception:  # noqa: BLE001 - penalise failed simulations
                return np.full(2 * self.n, 1e3)
            return np.concatenate(((sim[1] - i_obs) / scale_i, (sim[2] - r_obs) / scale_r))

        result = _multi_start_fit(
            residuals,
            starts=[(0.1, 0.05), (0.3, 0.1), (0.6, 0.2), (1.0, 0.3)],
            lower=[1e-6, 1e-6],
            upper=[5.0, 2.0],
        )
        beta, gamma = (float(v) for v in result.x)
        se = _standard_errors(result, 2)
        sim = _simulate_sir(beta, gamma, y0, self.t, self.N)
        return {
            "model": "SIR",
            "parameters": {"beta": beta, "gamma": gamma},
            "errors": {"beta": float(se[0]), "gamma": float(se[1])},
            "R0": beta / gamma,
            "cost": float(result.cost),
            "success": bool(result.success),
            "rmse": {"I": _rmse(sim[1], i_obs), "R": _rmse(sim[2], r_obs)},
            "predicted": {"S": sim[0], "I": sim[1], "R": sim[2]},
        }

    def fit_seir(self) -> dict:
        """Estimate beta, sigma and gamma of the SEIR model from E, I and R data."""
        e_obs = self.observed["E"]
        i_obs = self.observed["I"]
        r_obs = self.observed["R"]
        e0, i0, r0 = float(e_obs[0]), float(i_obs[0]), float(r_obs[0])
        y0 = np.array([self.N - e0 - i0 - r0, e0, i0, r0])
        scale_e = max(float(np.max(np.abs(e_obs))), 1.0)
        scale_i = max(float(np.max(np.abs(i_obs))), 1.0)
        scale_r = max(float(np.max(np.abs(r_obs))), 1.0)

        def residuals(p):
            try:
                sim = _simulate_seir(p[0], p[1], p[2], y0, self.t, self.N)
            except Exception:  # noqa: BLE001 - penalise failed simulations
                return np.full(3 * self.n, 1e3)
            return np.concatenate(
                (
                    (sim[1] - e_obs) / scale_e,
                    (sim[2] - i_obs) / scale_i,
                    (sim[3] - r_obs) / scale_r,
                )
            )

        result = _multi_start_fit(
            residuals,
            starts=[(0.2, 0.2, 0.05), (0.5, 0.1, 0.1), (1.0, 0.3, 0.2)],
            lower=[1e-6, 1e-6, 1e-6],
            upper=[5.0, 2.0, 2.0],
        )
        beta, sigma, gamma = (float(v) for v in result.x)
        se = _standard_errors(result, 3)
        sim = _simulate_seir(beta, sigma, gamma, y0, self.t, self.N)
        return {
            "model": "SEIR",
            "parameters": {"beta": beta, "sigma": sigma, "gamma": gamma},
            "errors": {"beta": float(se[0]), "sigma": float(se[1]), "gamma": float(se[2])},
            "R0": beta / gamma,
            "cost": float(result.cost),
            "success": bool(result.success),
            "rmse": {
                "E": _rmse(sim[1], e_obs),
                "I": _rmse(sim[2], i_obs),
                "R": _rmse(sim[3], r_obs),
            },
            "predicted": {"S": sim[0], "E": sim[1], "I": sim[2], "R": sim[3]},
        }

    def estimate_all(self) -> list[dict]:
        """Fit both SIR and SEIR models."""
        return [self.fit_sir(), self.fit_seir()]


def write_parameter_estimation(path, results: list[dict], population: float, n_days: int) -> Path:
    """Write fitted parameters, standard errors and fit statistics to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        "=" * 60,
        f"Population N = {population:.0f}",
        f"Observation days = {n_days}",
        "Standard errors are approximate (Gauss-Newton covariance).",
        "",
    ]
    for res in results:
        lines.append(f"Model: {res['model']}")
        for name, value in res["parameters"].items():
            err = res["errors"].get(name, float("nan"))
            lines.append(f"  {name:<8s} = {value:.6f} +/- {err:.6f}")
        lines.append(f"  R0 (beta/gamma) = {res['R0']:.6f}")
        for var, val in res["rmse"].items():
            lines.append(f"  RMSE({var}) = {val:.4f}")
        lines.append(f"  cost = {res['cost']:.6g}, converged = {res['success']}")
        lines.append("")
    try:
        path.write_text("\n".join(lines), encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path
