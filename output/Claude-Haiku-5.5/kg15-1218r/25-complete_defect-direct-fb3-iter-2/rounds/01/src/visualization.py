"""Matplotlib figures for the models and analyses (written to disk, headless)."""

import matplotlib

matplotlib.use("Agg")  # headless backend: figures are only saved to files

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DPI = 120
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _decorate(ax, title, xlabel, ylabel):
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(alpha=0.3)
    ax.legend()


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible (S)")
    ax.plot(result["time"], result["I"], label="Infectious (I)")
    _decorate(ax, "SI model: time series", "Time (days)", "Individuals")
    _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series of S, I, R for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.plot(result["S"][0], result["I"][0], "go", label="start")
    ax1.plot(result["S"][-1], result["I"][-1], "rs", label="end")
    _decorate(ax1, "SIR phase diagram", "Susceptible (S)", "Infectious (I)")
    ax2.plot(result["time"], result["S"], label="Susceptible (S)")
    ax2.plot(result["time"], result["I"], label="Infectious (I)")
    ax2.plot(result["time"], result["R"], label="Recovered (R)")
    _decorate(ax2, "SIR time series", "Time (days)", "Individuals")
    _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of S, E, I, R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for state in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[state], label=state, color=STATE_COLORS[state])
    _decorate(ax, "SEIR model: time series", "Time (days)", "Individuals")
    _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare I, E, H and R with and without isolation measures."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    for ax, var in zip(axes.ravel(), ("I", "E", "H", "R")):
        ax.plot(baseline["time"], baseline[var], "--", label=f"{var} without isolation")
        ax.plot(isolated["time"], isolated[var], "-", label=f"{var} with isolation")
        _decorate(ax, f"Compartment {var}", "Time (days)", "Individuals")
    fig.suptitle("Effect of isolation measures (seven-state SEIR model)")
    _save(fig, path)


def plot_spatial_timeseries(results, path):
    """Infected count and isolated count over time for each isolation strategy."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for name, res in results.items():
        ax1.plot(res["time"], res["I"], label=name)
        ax2.plot(res["time"], res["isolated"], label=name)
    _decorate(ax1, "Infectious individuals (spatial model)", "Time (days)", "Individuals")
    _decorate(ax2, "Individuals in isolation", "Time (days)", "Individuals")
    _save(fig, path)


def save_spatial_frame(model, day, path):
    """Scatter plot of individual positions coloured by infection status.

    Isolated individuals are drawn as crosses.
    """
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        members = [ind for ind in model.individuals if ind.state == state]
        if not members:
            continue
        xs = np.array([ind.x for ind in members])
        ys = np.array([ind.y for ind in members])
        isolated = np.array([ind.is_isolated for ind in members], dtype=bool)
        ax.scatter(xs[~isolated], ys[~isolated], s=6, color=color, label=state)
        if isolated.any():
            ax.scatter(xs[isolated], ys[isolated], s=16, color=color, marker="x")
    ax.set_xlim(0, model.grid_size)
    ax.set_ylim(0, model.grid_size)
    ax.set_title(f"Spatial spread, day {day} (x = isolated)")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend(loc="upper right", fontsize=7)
    fig.savefig(path, dpi=100)
    plt.close(fig)
