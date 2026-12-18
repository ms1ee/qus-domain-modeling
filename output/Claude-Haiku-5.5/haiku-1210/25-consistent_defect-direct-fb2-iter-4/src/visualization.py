"""Matplotlib figures for the epidemic models and the spatial simulation."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save_figure(fig, path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    time = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], color=STATE_COLORS["S"], label="S (susceptible)")
    ax.plot(time, result["I"], color=STATE_COLORS["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_sir_result(result, path, r0=None):
    """Phase diagram (S versus I) and time series of S, I, R for the SIR model."""
    time = np.arange(len(result["S"]))
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(13, 5))
    ax_phase.plot(result["S"], result["I"], color=STATE_COLORS["I"])
    ax_phase.set_xlabel("S (susceptible)")
    ax_phase.set_ylabel("I (infectious)")
    ax_phase.set_title("Phase diagram (S-I)")
    ax_phase.grid(alpha=0.3)

    ax_time.plot(time, result["S"], color=STATE_COLORS["S"], label="S")
    ax_time.plot(time, result["I"], color=STATE_COLORS["I"], label="I")
    ax_time.plot(time, result["R"], color=STATE_COLORS["R"], label="R")
    ax_time.set_xlabel("Time (days)")
    ax_time.set_ylabel("Number of individuals")
    ax_time.set_title("Time series")
    ax_time.grid(alpha=0.3)
    ax_time.legend()

    title = "SIR model"
    if r0 is not None:
        title += " (R0 = %.3f)" % r0
    fig.suptitle(title)
    return _save_figure(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of S, E, I, R for the SEIR model."""
    time = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], color=STATE_COLORS[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_isolation_comparison(time, baseline_infectious, isolated_infectious,
                              baseline_cumulative, isolated_cumulative, path):
    """Compare transmission curves before (no isolation) and after isolation measures."""
    fig, (ax_i, ax_c) = plt.subplots(1, 2, figsize=(13, 5))
    ax_i.plot(time, baseline_infectious, "--", color="gray", label="without isolation")
    ax_i.plot(time, isolated_infectious, color="tab:red", label="with isolation")
    ax_i.set_xlabel("Time (days)")
    ax_i.set_ylabel("Infectious individuals (I)")
    ax_i.set_title("Infectious population")
    ax_i.grid(alpha=0.3)
    ax_i.legend()

    ax_c.plot(time, baseline_cumulative, "--", color="gray", label="without isolation")
    ax_c.plot(time, isolated_cumulative, color="tab:purple", label="with isolation")
    ax_c.set_xlabel("Time (days)")
    ax_c.set_ylabel("Cumulative infected (N - S - Sq)")
    ax_c.set_title("Cumulative infections")
    ax_c.grid(alpha=0.3)
    ax_c.legend()
    fig.suptitle("Effect of isolation measures")
    return _save_figure(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of S, E, I, R and the number of isolated individuals (spatial model)."""
    time = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], color=STATE_COLORS[key], label=key)
    if "isolated" in result:
        ax.plot(time, result["isolated"], "--", color="black", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_spatial_frame(snapshot, day, grid_size, path):
    """Scatter plot of individual positions coloured by state (isolated = 'x' markers)."""
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    x = snapshot["x"]
    y = snapshot["y"]
    state = snapshot["state"]
    isolated = snapshot["isolated"]
    for key in ("S", "E", "I", "R"):
        mask = (state == key) & (~isolated)
        ax.scatter(x[mask], y[mask], s=8, color=STATE_COLORS[key], label=key)
        mask_iso = (state == key) & isolated
        ax.scatter(x[mask_iso], y[mask_iso], s=14, marker="x", color=STATE_COLORS[key])
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_xlabel("x (grid units)")
    ax.set_ylabel("y (grid units)")
    ax.set_title("Day %d (isolated individuals shown as x)" % day)
    ax.legend(loc="upper right", fontsize=8)
    return _save_figure(fig, path)
