"""Model evaluation: sensitivity analysis, prediction accuracy comparison and
the latent-period (incubation infectiousness) comparison study."""

import logging
import math
import os

import numpy as np
import pandas as pd

from metrics import evaluate_prediction
from models.common import rk4_integrate
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)


def summarise_seir(result, population):
    """Summarise an SEIR trajectory (dict with S, I, R, time arrays).

    Returns:
        dict with peak_I, peak_day, final_R and total_infected (N - S(end)).
    """
    infected = np.asarray(result["I"], dtype=float)
    peak_idx = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_idx]),
        "peak_day": int(np.asarray(result["time"])[peak_idx]),
        "final_R": float(result["R"][-1]),
        "total_infected": float(population - result["S"][-1]),
    }


def run_sensitivity(base_config, factors=(0.8, 0.9, 1.1, 1.2),
                    parameters=("beta", "sigma", "gamma")):
    """Vary each parameter by the given multiplicative factors on the SEIR model.

    Args:
        base_config: complete SEIR configuration dict.
        factors: multiplicative factors applied to each parameter.
        parameters: parameter names to perturb.

    Returns:
        (DataFrame of all runs, dict of normalised sensitivities/elasticities).
    """
    base_model = SEIRModel(base_config)
    base_summary = summarise_seir(base_model.run_simulation(), base_model.N)
    base_peak = base_summary["peak_I"]
    rows = [{
        "parameter": "baseline", "factor": 1.0, "value": float("nan"),
        **base_summary,
        "peak_change_percent": 0.0,
    }]
    for name in parameters:
        if name not in base_config:
            raise ValueError(f"unknown sensitivity parameter '{name}'")
        base_value = float(base_config[name])
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = base_value * float(factor)
            try:
                summary = summarise_seir(SEIRModel(cfg).run_simulation(), base_model.N)
            except ValueError as exc:
                logger.warning("sensitivity run skipped for %s x%s: %s", name, factor, exc)
                continue
            change = (100.0 * (summary["peak_I"] - base_peak) / base_peak
                      if base_peak > 0 else math.nan)
            rows.append({
                "parameter": name, "factor": float(factor), "value": cfg[name],
                **summary, "peak_change_percent": change,
            })
    frame = pd.DataFrame(rows)
    elasticities = _elasticities(frame, parameters, base_peak)
    return frame, elasticities


def _elasticities(frame, parameters, base_peak):
    """Elasticity of the peak infection count with respect to each parameter.

    Computed from the factors closest to 0.9 and 1.1 (a central difference).
    """
    result = {}
    for name in parameters:
        sub = frame[frame["parameter"] == name]
        if sub.empty or base_peak <= 0:
            result[name] = math.nan
            continue
        lo = sub.loc[(sub["factor"] - 0.9).abs().idxmin()]
        hi = sub.loc[(sub["factor"] - 1.1).abs().idxmin()]
        spread = float(hi["factor"] - lo["factor"])
        if spread == 0.0:
            result[name] = math.nan
            continue
        relative_change = (float(hi["peak_I"]) - float(lo["peak_I"])) / base_peak
        result[name] = relative_change / spread
    return result


def write_sensitivity_outputs(frame, elasticities, csv_path, summary_path):
    """Write the sensitivity CSV and a plain-text summary ranking the parameters."""
    os.makedirs(os.path.dirname(os.path.abspath(os.fspath(csv_path))), exist_ok=True)
    frame.to_csv(os.fspath(csv_path), index=False, float_format="%.6g")
    ranked = sorted(
        elasticities.items(),
        key=lambda kv: -abs(kv[1]) if not math.isnan(kv[1]) else 0.0,
    )
    lines = [
        "Sensitivity analysis summary (SEIR peak infectious count)",
        "=" * 60,
        "Elasticity = relative change of peak I per relative change of the parameter",
        "(central difference between factors 0.9 and 1.1).",
        "",
        "Ranking by absolute elasticity:",
    ]
    for rank, (name, value) in enumerate(ranked, start=1):
        text = "n/a" if math.isnan(value) else f"{value:.4f}"
        lines.append(f"  {rank}. {name}: elasticity = {text}")
    if ranked and not math.isnan(ranked[0][1]):
        lines.append("")
        lines.append(f"Most influential parameter: {ranked[0][0]}")
    os.makedirs(os.path.dirname(os.path.abspath(os.fspath(summary_path))), exist_ok=True)
    with open(os.fspath(summary_path), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return os.fspath(csv_path), os.fspath(summary_path)


def _row(name, observed, predicted, n_train):
    """Build one comparison row with train, holdout and full-series errors."""
    train = evaluate_prediction(observed[:n_train], predicted[:n_train])
    if n_train < observed.size:
        test = evaluate_prediction(observed[n_train:], predicted[n_train:])
    else:
        test = {"MSE": math.nan, "MAE": math.nan}
    full = evaluate_prediction(observed, predicted)
    return {
        "model": name,
        "train_MSE": train["MSE"], "train_MAE": train["MAE"],
        "test_MSE": test["MSE"], "test_MAE": test["MAE"],
        "full_MSE": full["MSE"], "full_MAE": full["MAE"], "full_RMSE": full["RMSE"],
    }


def evaluate_models(fits, observed_I, n_train):
    """Compute prediction errors for every fitted model and a naive baseline.

    Args:
        fits: dict from ParameterEstimator.fit_all().
        observed_I: observed active infectious counts.
        n_train: number of training days.

    Returns:
        list of row dicts.
    """
    observed = np.asarray(observed_I, dtype=float)
    rows = [_row(name, observed, np.asarray(fit["fitted"]["I"], dtype=float), n_train)
            for name, fit in fits.items()]
    persistence = np.concatenate(([observed[0]], observed[:-1]))
    rows.append(_row("Persistence (naive)", observed, persistence, n_train))
    return rows


def write_model_comparison(rows, path):
    """Write the prediction accuracy comparison (MSE and MAE) to a text file."""
    def key(row):
        value = row["test_MAE"] if not math.isnan(row["test_MAE"]) else row["full_MAE"]
        return value if not math.isnan(value) else math.inf

    ranked = sorted(rows, key=key)
    header = (f"{'Model':<22}{'train MSE':>14}{'train MAE':>14}"
              f"{'test MSE':>14}{'test MAE':>14}{'full MAE':>14}")
    lines = ["Model prediction accuracy comparison", "=" * len(header), header, "-" * len(header)]
    for row in rows:
        lines.append(f"{row['model']:<22}{row['train_MSE']:>14.6g}{row['train_MAE']:>14.6g}"
                     f"{row['test_MSE']:>14.6g}{row['test_MAE']:>14.6g}{row['full_MAE']:>14.6g}")
    lines.append("")
    if ranked:
        lines.append(f"Ranking (holdout MAE, falling back to full-series MAE): "
                     + " > ".join(r["model"] for r in ranked))
        lines.append(f"Conclusion: {ranked[0]['model']} gives the most accurate predictions.")
    os.makedirs(os.path.dirname(os.path.abspath(os.fspath(path))), exist_ok=True)
    with open(os.fspath(path), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return os.fspath(path)


def simulate_latent_variant(config, epsilon):
    """Simulate an SEIR variant in which exposed individuals transmit with weight epsilon.

    The force of infection is beta * S * (I + epsilon * E) / N. epsilon = 0
    reproduces the classic SEIR model.

    Returns:
        dict with arrays time, S, E, I, R.
    """
    if epsilon < 0:
        raise ValueError("epsilon must be non-negative")
    model = SEIRModel(config)
    N, beta, sigma, gamma = model.N, model.beta, model.sigma, model.gamma

    def rhs(y):
        s, e, i, _r = y
        new = beta * s * (i + epsilon * e) / N
        return np.array([-new, new - sigma * e, sigma * e - gamma * i, gamma * i])

    traj = rk4_integrate(rhs, [model.S0, model.E0, model.I0, model.R0], model.days, model.dt)
    return {
        "time": model.time.copy(),
        "S": traj[:, 0].copy(),
        "E": traj[:, 1].copy(),
        "I": traj[:, 2].copy(),
        "R": traj[:, 3].copy(),
    }


def compare_latent_infectiousness(config, epsilon):
    """Compare SEIR models without and with infectiousness during the incubation period.

    The next-generation reproduction number of the variant is
    R0 = beta * (epsilon / sigma + 1 / gamma).

    Returns:
        list of two row dicts (without / with latent infectiousness).
    """
    model = SEIRModel(config)
    rows = []
    variants = (
        ("without infectiousness in incubation period", 0.0),
        ("with infectiousness in incubation period", float(epsilon)),
    )
    for label, eps in variants:
        result = simulate_latent_variant(config, eps)
        summary = summarise_seir(result, model.N)
        if model.sigma > 0:
            r0_ng = model.beta * (eps / model.sigma + 1.0 / model.gamma)
        else:
            r0_ng = math.nan
        rows.append({"label": label, "epsilon": eps, "R0_next_generation": r0_ng, **summary})
    return rows


def write_latent_comparison(rows, path):
    """Write the latent-period comparison table to a text file."""
    header = (f"{'Variant':<44}{'epsilon':>9}{'R0 (NGM)':>11}{'peak I':>14}"
              f"{'peak day':>10}{'final R':>14}{'total inf.':>14}")
    lines = ["Infectiousness during the incubation (latent) period", "=" * len(header),
             header, "-" * len(header)]
    for row in rows:
        lines.append(
            f"{row['label']:<44}{row['epsilon']:>9.3f}{row['R0_next_generation']:>11.4f}"
            f"{row['peak_I']:>14.2f}{row['peak_day']:>10d}{row['final_R']:>14.2f}"
            f"{row['total_infected']:>14.2f}"
        )
    if len(rows) == 2:
        delta = rows[1]["total_infected"] - rows[0]["total_infected"]
        lines.append("")
        lines.append(f"Change in total infections caused by latent infectiousness: {delta:+.2f}")
    os.makedirs(os.path.dirname(os.path.abspath(os.fspath(path))), exist_ok=True)
    with open(os.fspath(path), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return os.fspath(path)
