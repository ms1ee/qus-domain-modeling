"""Matplotlib figures for every model and analysis output."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_model(result, path):
    """Time series (left) and phase diagram S-I (right) for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    t = result["time"]
    ax = axes[0]
    ax.plot(t, result["S"], label="S")
    ax.plot(t, result["I"], label="I")
    ax.plot(t, result["R"], label="R")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SIR time series")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    ax.plot(result["S"], result["I"], color="tab:purple")
    ax.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax.scatter([result["S"][-1]], [result["I"][-1]], color="red", label="end")
    ax.set_xlabel("Susceptible S")
    ax.set_ylabel("Infectious I")
    ax.set_title("SIR phase diagram (S-I)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious and hospitalised curves with and without isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    t = baseline["time"]
    ax = axes[0]
    ax.plot(t, baseline["I"], "--", label="Infectious I (no isolation)")
    ax.plot(t, isolated["I"], label="Infectious I (with isolation)")
    ax.plot(t, baseline["E"], "--", color="tab:orange", label="Exposed E (no isolation)")
    ax.plot(t, isolated["E"], color="tab:olive", label="Exposed E (with isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("Transmission curves before and after isolation")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

    ax = axes[1]
    ax.plot(t, baseline["R"], "--", label="Recovered R (no isolation)")
    ax.plot(t, isolated["R"], label="Recovered R (with isolation)")
    ax.plot(t, baseline["H"], "--", color="tab:red", label="Hospitalised H (no isolation)")
    ax.plot(t, isolated["H"], color="tab:brown", label="Hospitalised H (with isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("Outcomes before and after isolation")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Daily counts of S, E, I, R and isolated individuals for the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"),
                       ("R", "Recovered"), ("isolated", "Isolated")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frame(snapshot, grid_size, path):
    """Scatter plot of individual positions coloured by infection state."""
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    fig, ax = plt.subplots(figsize=(6, 6))
    states = np.asarray(snapshot["states"])
    x = np.asarray(snapshot["x"])
    y = np.asarray(snapshot["y"])
    isolated = np.asarray(snapshot["isolated"], dtype=bool)
    for state, color in colors.items():
        mask = states == state
        ax.scatter(x[mask], y[mask], s=8, c=color, label=state, alpha=0.8)
    if isolated.any():
        ax.scatter(x[isolated], y[isolated], s=30, facecolors="none",
                   edgecolors="black", linewidths=0.6, label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Day {snapshot['day']}")
    ax.legend(loc="upper right", fontsize=7)
    return _save(fig, path)
