"""Model evaluation: prediction accuracy, sensitivity, latent-period and spatial isolation studies."""

import csv
import logging

import numpy as np

from data_management import write_text_lines
from models._validation import merge_config
from models.integrator import integrate_daily
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)

DT = 0.1
SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
LATENT_KAPPAS = (0.0, 0.5, 1.0)


# ----------------------------------------------------------------------
# Prediction accuracy
# ----------------------------------------------------------------------
def prediction_metrics(observed, predicted):
    """Mean squared error, mean absolute error and RMSE between two series."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if observed.shape != predicted.shape:
        raise ValueError("observed and predicted series must have the same length")
    error = predicted - observed
    mse = float(np.mean(error ** 2))
    return {
        "mse": mse,
        "mae": float(np.mean(np.abs(error))),
        "rmse": float(np.sqrt(mse)),
    }


def compare_models(fits, series, population, sigma):
    """Predict the infected series with each fitted model and score it against data.

    Effective parameters are used: SI and SEIR fits absorb the contact rate
    ``r``, so the prediction configurations set ``r = 1``.

    Returns
    -------
    list of dict
        One row per model with keys ``model``, ``mse``, ``mae``, ``rmse``
        (or ``error`` when that model could not be evaluated).
    """
    observed = np.asarray(series["I"], dtype=float)
    days = observed.size - 1
    i0 = float(max(observed[0], 1.0))
    r0 = float(series["R"][0])
    e0 = float(series["E"][0])
    rows = []

    def predict_si():
        fit = fits["SI"]
        model = SIModel({
            "N": population, "beta": fit["beta"], "r": 1.0,
            "S0": population - i0, "I0": i0, "days": days, "dt": DT,
        })
        return model.run_simulation()["I"]

    def predict_sir():
        fit = fits["SIR"]
        model = SIRModel({
            "N": population, "beta": fit["beta"], "gamma": fit["gamma"],
            "S0": population - i0 - r0, "I0": i0, "R0": r0,
            "days": days, "dt": DT,
        })
        return model.run_simulation()["I"]

    def predict_seir():
        fit = fits["SEIR"]
        model = SEIRModel({
            "N": population, "beta": fit["beta"], "sigma": fit["sigma"],
            "gamma": fit["gamma"], "r": 1.0,
            "S0": population - e0 - i0 - r0, "E0": e0, "I0": i0, "R0": r0,
            "days": days, "dt": DT,
        })
        return model.run_simulation()["I"]

    predictors = (("SI", predict_si), ("SIR", predict_sir), ("SEIR", predict_seir))
    for name, predictor in predictors:
        fit = fits.get(name, {})
        if "error" in fit or not fit:
            rows.append({"model": name, "error": fit.get("error", "no fit available")})
            continue
        try:
            predicted = predictor()
            metrics = prediction_metrics(observed, predicted)
            rows.append({"model": name, **metrics})
        except ValueError as exc:
            logger.error("Prediction with %s failed: %s", name, exc)
            rows.append({"model": name, "error": str(exc)})
    return rows


def write_model_comparison(rows, path, population, sigma):
    """Write the prediction error table and the best-model conclusion."""
    lines = [
        "Model prediction comparison (infected series I)",
        "=" * 50,
        f"Population N: {population:.0f}, sigma: {sigma}",
        "",
        f"{'model':<8}{'MSE':>18}{'MAE':>18}{'RMSE':>18}",
    ]
    valid = []
    for row in rows:
        if "error" in row:
            lines.append(f"{row['model']:<8}  not evaluated: {row['error']}")
            continue
        lines.append(
            f"{row['model']:<8}{row['mse']:>18.6g}{row['mae']:>18.6g}{row['rmse']:>18.6g}"
        )
        valid.append(row)
    lines.append("")
    if valid:
        best = min(valid, key=lambda item: item["mse"])
        lines.append(f"Best model by MSE: {best['model']}")
    else:
        lines.append("No model could be evaluated.")
    return write_text_lines(path, lines)


# ----------------------------------------------------------------------
# Sensitivity analysis
# ----------------------------------------------------------------------
def summarize_epidemic(infected, removed, susceptible, population):
    """Peak infected, peak day and final epidemic size of a trajectory."""
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(peak_index),
        "final_size": float(removed[-1] / population),
        "total_infected_fraction": float((population - susceptible[-1]) / population),
    }


def run_sensitivity(base_config, parameters=SENSITIVITY_PARAMETERS,
                    factors=SENSITIVITY_FACTORS):
    """Vary each SEIR parameter by the given factors and record outcomes.

    Returns
    -------
    list of dict
        Keys: parameter, factor, value, R0_basic, peak_infected, peak_day,
        final_size, total_infected_fraction.
    """
    base = SEIRModel(base_config)
    rows = []
    for name in parameters:
        base_value = float(getattr(base, name))
        for factor in factors:
            cfg = merge_config(base_config, None)
            cfg[name] = base_value * factor
            try:
                model = SEIRModel(cfg)
            except ValueError as exc:
                logger.warning("Sensitivity case %s x%.2f skipped: %s", name, factor, exc)
                continue
            result = model.run_simulation()
            summary = summarize_epidemic(result["I"], result["R"], result["S"], model.N)
            rows.append({
                "parameter": name,
                "factor": factor,
                "value": cfg[name],
                "R0_basic": result["R0_basic"],
                **summary,
            })
    return rows


def write_sensitivity_csv(rows, path):
    """Write sensitivity rows to CSV."""
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "parameter", "factor", "value", "R0_basic", "peak_infected",
        "peak_day", "final_size", "total_infected_fraction",
    ]
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def write_sensitivity_summary(rows, path):
    """Rank parameters by elasticity of the peak and the final size.

    Elasticity is ``(y_max - y_min) / ((f_max - f_min) * y_base)``, i.e. the
    relative change of the outcome per relative change of the parameter.
    """
    lines = ["Sensitivity analysis summary (SEIR)", "=" * 40]
    ranking = []
    for name in SENSITIVITY_PARAMETERS:
        subset = sorted((r for r in rows if r["parameter"] == name), key=lambda r: r["factor"])
        if len(subset) < 2:
            continue
        base = next((r for r in subset if abs(r["factor"] - 1.0) < 1e-12), subset[0])
        low, high = subset[0], subset[-1]
        span = high["factor"] - low["factor"]
        peak_el = (
            (high["peak_infected"] - low["peak_infected"]) / (span * base["peak_infected"])
            if base["peak_infected"] else float("nan")
        )
        size_el = (
            (high["final_size"] - low["final_size"]) / (span * base["final_size"])
            if base["final_size"] else float("nan")
        )
        ranking.append((name, peak_el, size_el))
        lines.append(
            f"{name}: peak elasticity = {peak_el:.4f}, final-size elasticity = {size_el:.4f}"
        )
    valid = [item for item in ranking if np.isfinite(item[1])]
    if valid:
        most = max(valid, key=lambda item: abs(item[1]))
        lines.append("")
        lines.append(f"Most influential parameter on peak infections: {most[0]}")
    return write_text_lines(path, lines)


# ----------------------------------------------------------------------
# Latent-period infectiousness comparison
# ----------------------------------------------------------------------
def run_latent_period_comparison(base_config, kappas=LATENT_KAPPAS):
    """Compare SEIR variants where exposed people transmit with weight ``kappa``.

    ``kappa = 0`` is the standard SEIR (no transmission in the latent period);
    ``kappa = 1`` treats exposed people as fully infectious. The force of
    infection is ``beta * r * (I + kappa * E) / N``.
    """
    model = SEIRModel(base_config)
    rows = []
    for kappa in kappas:
        if kappa < 0:
            raise ValueError("kappa must be non-negative")

        def deriv(y, kappa=kappa):
            s, e, i, _ = y
            lam = model.beta * model.r * (i + kappa * e) / model.N
            return np.array([
                -lam * s,
                lam * s - model.sigma * e,
                model.sigma * e - model.gamma * i,
                model.gamma * i,
            ])

        traj = integrate_daily(
            deriv, [model.S0, model.E0, model.I0, model.R0], model.days, model.dt
        )
        summary = summarize_epidemic(traj[:, 2], traj[:, 3], traj[:, 0], model.N)
        rows.append({"kappa": kappa, **summary})
    return rows


def write_latent_period_comparison(rows, path):
    """Write latent-period infectiousness comparison results."""
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "=" * 50,
        "kappa = relative infectiousness of exposed (incubation-period) individuals",
        "",
        f"{'kappa':>6}{'peak_I':>14}{'peak_day':>10}{'final_size':>13}{'total_inf':>13}",
    ]
    for row in rows:
        lines.append(
            f"{row['kappa']:>6.2f}{row['peak_infected']:>14.2f}{row['peak_day']:>10.0f}"
            f"{row['final_size']:>13.4f}{row['total_infected_fraction']:>13.4f}"
        )
    if rows:
        base = next((r for r in rows if r["kappa"] == 0.0), rows[0])
        top = max(rows, key=lambda r: r["peak_infected"])
        lines.append("")
        lines.append(
            f"Peak change vs standard SEIR (kappa={base['kappa']}): "
            f"{top['peak_infected'] - base['peak_infected']:+.2f} at kappa={top['kappa']}"
        )
    return write_text_lines(path, lines)


# ----------------------------------------------------------------------
# Spatial isolation inhibition
# ----------------------------------------------------------------------
def summarize_spatial(result, population):
    """Peak infected, peak day and total ever infected for a spatial run."""
    infected = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(peak_index),
        "total_infected": float(population - result["S"][-1]),
        "max_isolated": float(np.max(result["isolated"])),
    }


def run_spatial_isolation_comparison(config):
    """Run the spatial model without and with isolation strategies.

    Both runs share the same seed so that initial populations are identical.
    Returns a dict with the summaries, the isolated-run series and its frames.
    """
    base = merge_config(config, None)
    no_iso_cfg = dict(base, v1=0.0, v2=0.0)
    no_iso_model = SpatialBrownianModel(no_iso_cfg)
    no_iso_result = no_iso_model.run_simulation()

    iso_model = SpatialBrownianModel(base)
    iso_result = iso_model.run_simulation(record_frames=True)

    population = iso_model.num_individuals
    return {
        "without_isolation": summarize_spatial(no_iso_result, population),
        "with_isolation": summarize_spatial(iso_result, population),
        "isolated_series": iso_result,
        "baseline_series": no_iso_result,
        "frames": list(iso_model.frames),
        "population": population,
    }


def write_spatial_comparison(summary, path):
    """Write the isolation inhibition analysis for the spatial model."""
    without = summary["without_isolation"]
    with_iso = summary["with_isolation"]
    reduction = without["total_infected"] - with_iso["total_infected"]
    lines = [
        "Spatial Brownian model: isolation inhibition analysis",
        "=" * 50,
        f"Individuals: {summary['population']}",
        "",
        f"{'scenario':<22}{'peak_I':>10}{'peak_day':>10}{'total_inf':>12}{'max_isol':>10}",
        (f"{'without isolation':<22}{without['peak_infected']:>10.1f}"
         f"{without['peak_day']:>10.0f}{without['total_infected']:>12.1f}"
         f"{without['max_isolated']:>10.1f}"),
        (f"{'with isolation':<22}{with_iso['peak_infected']:>10.1f}"
         f"{with_iso['peak_day']:>10.0f}{with_iso['total_infected']:>12.1f}"
         f"{with_iso['max_isolated']:>10.1f}"),
        "",
        f"Reduction in total infections due to isolation: {reduction:.1f}",
    ]
    return write_text_lines(path, lines)
