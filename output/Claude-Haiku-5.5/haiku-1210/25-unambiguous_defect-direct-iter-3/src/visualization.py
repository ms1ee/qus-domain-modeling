"""Matplotlib figure generation for all models and analyses."""

import logging
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating its directory if needed."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    logger.info("figure saved: %s", path)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    S = np.asarray(result["S"])
    I = np.asarray(result["I"])
    t = np.arange(S.size)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, S, label="Susceptible S")
    ax.plot(t, I, label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    S = np.asarray(result["S"])
    I = np.asarray(result["I"])
    R = np.asarray(result["R"])
    t = np.arange(S.size)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(S, I, color="purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram (S-I plane)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, S, label="S")
    ax2.plot(t, I, label="I")
    ax2.plot(t, R, label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, np.asarray(result[key]), label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious and hospitalised curves with and without isolation."""
    t = np.asarray(isolated["time"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, np.asarray(baseline["I"]), "--", label="Without isolation")
    ax1.plot(t, np.asarray(isolated["I"]), label="With isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("Transmission curve before vs after isolation")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, np.asarray(baseline["H"]), "--", label="Without isolation")
    ax2.plot(t, np.asarray(isolated["H"]), label="With isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Hospitalised H")
    ax2.set_title("Hospital occupancy")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    return _save(fig, path)


def plot_spatial_frame(individuals, day, grid_size, path):
    """Scatter plot of individual positions coloured by epidemic state."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        pts = [ind for ind in individuals if ind.state == state and not ind.is_isolated]
        if pts:
            ax.scatter([p.x for p in pts], [p.y for p in pts], s=8, c=color, label=state)
    isolated = [ind for ind in individuals if ind.is_isolated]
    if isolated:
        ax.scatter([p.x for p in isolated], [p.y for p in isolated], s=14,
                   facecolors="none", edgecolors="black", label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread, day {day}")
    ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
    return _save(fig, path)


def plot_spatial_timeseries(records, path):
    """Time series of states and isolated count for the spatial model."""
    t = np.asarray(records["time"])
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, np.asarray(records[key]), label=key, color=STATE_COLORS[key])
    ax.plot(t, np.asarray(records["isolated"]), "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_model_fit(observed, predictions, path):
    """Observed active cases against fitted model predictions."""
    obs = np.asarray(observed, dtype=float)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.scatter(np.arange(obs.size), obs, s=12, color="black", label="observed")
    for name, pred in predictions.items():
        ax.plot(np.arange(len(pred)), np.asarray(pred), label=name)
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active infected cases")
    ax.set_title("Model fit to Hubei data")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
