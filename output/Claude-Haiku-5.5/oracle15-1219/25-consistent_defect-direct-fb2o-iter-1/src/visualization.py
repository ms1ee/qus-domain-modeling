"""Matplotlib figures for every model and analysis in the project."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path):
    """Save a figure to disk and release it."""
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    s_arr = np.asarray(result["S"])
    i_arr = np.asarray(result["I"])
    days = np.arange(s_arr.size)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, s_arr, label="Susceptible (S)")
    ax.plot(days, i_arr, label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model: time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    s_arr = np.asarray(result["S"])
    i_arr = np.asarray(result["I"])
    r_arr = np.asarray(result["R"])
    days = np.arange(s_arr.size)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(days, s_arr, label="S")
    ax1.plot(days, i_arr, label="I")
    ax1.plot(days, r_arr, label="R")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("SIR model: time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(s_arr, i_arr, color="tab:purple")
    ax2.scatter([s_arr[0]], [i_arr[0]], color="green", label="start")
    ax2.set_xlabel("Susceptible (S)")
    ax2.set_ylabel("Infectious (I)")
    ax2.set_title("SIR model: phase diagram (S vs I)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I, R for the SEIR model."""
    time = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible (S)"), ("E", "Exposed (E)"),
                       ("I", "Infectious (I)"), ("R", "Recovered (R)")):
        ax.plot(time, np.asarray(result[key]), label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model: multi-state time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves before (baseline) and after isolation.

    Both arguments are dicts with keys time, S, E, I, Sq, Eq, H, R.
    """
    time = np.asarray(baseline["time"])
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))

    axes[0, 0].plot(time, baseline["I"], label="Without isolation")
    axes[0, 0].plot(time, isolated["I"], label="With isolation")
    axes[0, 0].set_title("Infectious individuals I(t)")

    axes[0, 1].plot(time, baseline["E"], label="Without isolation")
    axes[0, 1].plot(time, isolated["E"], label="With isolation")
    axes[0, 1].set_title("Exposed individuals E(t)")

    isolated_total = (np.asarray(isolated["Sq"]) + np.asarray(isolated["Eq"])
                      + np.asarray(isolated["H"]))
    axes[1, 0].plot(time, isolated_total, color="tab:red", label="Sq + Eq + H")
    axes[1, 0].set_title("Individuals under isolation / treatment")

    cum_base = np.asarray(baseline["S"])[0] - np.asarray(baseline["S"])
    cum_iso = np.asarray(isolated["S"])[0] - np.asarray(isolated["S"])
    axes[1, 1].plot(time, cum_base, label="Without isolation")
    axes[1, 1].plot(time, cum_iso, label="With isolation")
    axes[1, 1].set_title("Cumulative infections")

    for ax in axes.ravel():
        ax.set_xlabel("Day")
        ax.set_ylabel("Number of individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


_STATE_COLORS = {0: "tab:blue", 1: "gold", 2: "tab:red", 3: "tab:green"}
_STATE_LABELS = {0: "Susceptible", 1: "Exposed", 2: "Infectious", 3: "Recovered"}


def plot_spatial_frame(snapshot, day, grid_size, path):
    """Scatter plot of individual positions coloured by state.

    ``snapshot`` is a tuple (x, y, state_codes, isolated_mask).
    """
    x_pos, y_pos, codes, isolated = snapshot
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for code, color in _STATE_COLORS.items():
        mask = codes == code
        ax.scatter(x_pos[mask], y_pos[mask], s=8, c=color, label=_STATE_LABELS[code])
    if np.any(isolated):
        ax.scatter(x_pos[isolated], y_pos[isolated], s=22, facecolors="none",
                   edgecolors="black", linewidths=0.6, label="Isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {day}")
    ax.legend(loc="upper right", fontsize=7)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of S, E, I, R and isolated counts for the spatial model."""
    time = np.asarray(history["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"),
                       ("R", "Recovered"), ("isolated", "Isolated")):
        ax.plot(time, np.asarray(history[key]), label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian model: time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_real_data_fit(time, observed_I, observed_R, predictions, path):
    """Observed versus fitted I and R for the real data.

    ``predictions`` maps model name -> dict with keys "I" and "R".
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(time, observed_I, "ko", markersize=3, label="Observed")
    ax2.plot(time, observed_R, "ko", markersize=3, label="Observed")
    for name, pred in predictions.items():
        ax1.plot(time, pred["I"], label=f"{name} fit")
        ax2.plot(time, pred["R"], label=f"{name} fit")
    ax1.set_title("Infectious I(t): data vs model")
    ax2.set_title("Removed R(t): data vs model")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day index")
        ax.set_ylabel("Number of individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)
