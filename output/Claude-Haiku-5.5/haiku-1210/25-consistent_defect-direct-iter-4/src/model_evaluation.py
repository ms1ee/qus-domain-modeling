"""Model evaluation: prediction errors, sensitivity analysis, latent-period
infectiousness and spatial isolation strategies."""

import math

import numpy as np

from models.integrator import rk4_daily
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel


# ---------------------------------------------------------------------------
# Error metrics
# ---------------------------------------------------------------------------
def _check_pair(observed, predicted):
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted must be non-empty arrays of equal length")
    return obs, pred


def mse(observed, predicted):
    """Mean squared error."""
    obs, pred = _check_pair(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error."""
    obs, pred = _check_pair(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def compare_models(observed_I, in_sample_fits, out_sample_fits, n_fit):
    """Compare prediction accuracy of fitted models on the infected series.

    in-sample metrics use the fit window of the model fitted on all data;
    out-of-sample metrics use predictions of the model fitted on the first
    ``n_fit`` observations, evaluated on the remaining observations.
    """
    obs = np.asarray(observed_I, dtype=float)
    rows = []
    for name, fit in in_sample_fits.items():
        pred_in = np.asarray(fit["prediction"]["I"], dtype=float)
        row = {
            "model": name,
            "fit_MSE": mse(obs[:n_fit], pred_in[:n_fit]),
            "fit_MAE": mae(obs[:n_fit], pred_in[:n_fit]),
            "test_MSE": math.nan,
            "test_MAE": math.nan,
        }
        test_fit = out_sample_fits.get(name)
        if test_fit is not None and test_fit.get("prediction") is not None and n_fit < len(obs):
            pred_out = np.asarray(test_fit["prediction"]["I"], dtype=float)
            row["test_MSE"] = mse(obs[n_fit:], pred_out[n_fit:])
            row["test_MAE"] = mae(obs[n_fit:], pred_out[n_fit:])
        rows.append(row)
    return rows


def best_model_conclusion(rows):
    """Return a sentence naming the model with the smallest error."""
    usable = [r for r in rows if not math.isnan(r["test_MSE"])] or rows
    key = "test_MSE" if not math.isnan(usable[0]["test_MSE"]) else "fit_MSE"
    usable = [r for r in usable if not math.isnan(r[key])]
    if not usable:
        return "no model produced valid predictions."
    best = min(usable, key=lambda r: r[key])
    return (f"{best['model']} gives the smallest {key} ({best[key]:.4f}); "
            "the SEIR structure with an exposed compartment is preferred when it is best.")


# ---------------------------------------------------------------------------
# Sensitivity analysis
# ---------------------------------------------------------------------------
SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def _seir_outputs(config):
    model = SEIRModel(config)
    result = model.run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    attack = (model.N - result["S"][-1]) / model.N
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": int(result["time"][peak_index]),
        "attack_rate": float(attack),
        "R0_basic": float(result["R0_basic"]),
    }


def sensitivity_analysis(base_config, factors=(0.5, 0.75, 1.0, 1.25, 1.5)):
    """Vary each SEIR parameter by the given multiplicative factors.

    Returns a list of row dictionaries suitable for CSV export.
    """
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        if param not in base_config:
            raise ValueError(f"base configuration lacks parameter '{param}'")
        base_value = float(base_config[param])
        for factor in factors:
            cfg = dict(base_config)
            cfg[param] = base_value * factor
            outputs = _seir_outputs(cfg)
            rows.append({
                "parameter": param,
                "factor": factor,
                "value": cfg[param],
                **outputs,
            })
    return rows


def sensitivity_summary_lines(base_config, rows):
    """Elasticities (relative output change per relative parameter change)
    computed between factors 0.75 and 1.25 for the attack rate and peak size."""
    lines = []
    base_outputs = _seir_outputs(base_config)
    for param in SENSITIVITY_PARAMETERS:
        lo = next(r for r in rows if r["parameter"] == param and r["factor"] == 0.75)
        hi = next(r for r in rows if r["parameter"] == param and r["factor"] == 1.25)
        dp = (hi["value"] - lo["value"]) / float(base_config[param])
        ea = ((hi["attack_rate"] - lo["attack_rate"]) / base_outputs["attack_rate"] / dp
              if base_outputs["attack_rate"] else math.nan)
        ep = ((hi["peak_infected"] - lo["peak_infected"]) / base_outputs["peak_infected"] / dp
              if base_outputs["peak_infected"] else math.nan)
        lines.append(f"{param}: attack-rate elasticity = {ea:.4f}, peak-infected elasticity = {ep:.4f}")
    most = max(SENSITIVITY_PARAMETERS,
               key=lambda p: abs(next(r for r in rows if r['parameter'] == p and r['factor'] == 1.25)['attack_rate']
                                 - next(r for r in rows if r['parameter'] == p and r['factor'] == 0.75)['attack_rate']))
    lines.append(f"Most influential parameter on the attack rate (factor 0.75 to 1.25): {most}")
    lines.append(f"Base R0 = beta*r/gamma = {base_outputs['R0_basic']:.4f}")
    return lines


# ---------------------------------------------------------------------------
# Latent-period infectiousness
# ---------------------------------------------------------------------------
def _simulate_latent(config, epsilon):
    """SEIR simulation where exposed individuals transmit with relative weight epsilon."""
    model = SEIRModel(config)
    beta, sigma, gamma, r, N = model.beta, model.sigma, model.gamma, model.contact_rate, model.N

    def rhs(_time, y):
        S, E, I, R = y
        force = beta * r * S * (I + epsilon * E) / N
        return [-force, force - sigma * E, sigma * E - gamma * I, gamma * I]

    y0 = [model.S0, model.E0, model.I0, model.initial_recovered]
    traj = rk4_daily(rhs, y0, model.days, model.dt)
    infected = traj[:, 2]
    peak_index = int(np.argmax(infected))
    attack = (N - traj[-1, 0]) / N
    if sigma > 0 and gamma > 0:
        r0 = beta * r * (epsilon / sigma + 1.0 / gamma)
    else:
        r0 = math.nan
    return {
        "peak_I": float(infected[peak_index]),
        "peak_day": peak_index,
        "attack_rate": float(attack),
        "R0": float(r0),
    }


def latent_period_comparison(base_config, epsilon=0.5):
    """Compare SEIR without and with infectiousness during the latent period."""
    if not 0.0 <= epsilon <= 1.0:
        raise ValueError(f"Out-of-range parameter epsilon={epsilon}: must lie in [0, 1]")
    standard = _simulate_latent(base_config, 0.0)
    latent = _simulate_latent(base_config, epsilon)
    return {
        "epsilon": epsilon,
        "standard": standard,
        "latent": latent,
        "delta_peak": latent["peak_I"] - standard["peak_I"],
        "delta_attack_rate": latent["attack_rate"] - standard["attack_rate"],
    }


# ---------------------------------------------------------------------------
# Spatial isolation strategies
# ---------------------------------------------------------------------------
def spatial_isolation_strategies(base_config):
    """Run the spatial model under several isolation strategies with the same seed."""
    v1, v2 = base_config.get("v1", 0.0), base_config.get("v2", 0.0)
    strategies = {
        "no isolation": {"v1": 0.0, "v2": 0.0},
        "exposed isolation only": {"v1": v1, "v2": 0.0},
        "infectious isolation only": {"v1": 0.0, "v2": v2},
        "both isolation rates": {"v1": v1, "v2": v2},
    }
    rows = []
    for name, override in strategies.items():
        cfg = dict(base_config)
        cfg.update(override)
        result = SpatialBrownianModel(cfg).run_simulation()
        infected = result["I"]
        peak_index = int(np.argmax(infected))
        n_total = float(result["S"][0] + result["E"][0] + result["I"][0] + result["R"][0])
        rows.append({
            "strategy": name,
            "ever_infected": n_total - float(result["S"][-1]),
            "peak_I": float(infected[peak_index]),
            "peak_day": float(result["time"][peak_index]),
            "final_R": float(result["R"][-1]),
        })
    return rows
