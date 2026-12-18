"""Matplotlib figures for every model of the project."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _time_axis(result, length):
    if "time" in result:
        return result["time"]
    return range(length)


def plot_si(result, days, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = range(len(result["S"]))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SI model ({days} days)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path, r0_value):
    """Phase diagram (S vs I) and time series of the SIR model in one figure."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S (susceptible)")
    axes[0].set_ylabel("I (infectious)")
    axes[0].set_title(f"SIR phase diagram (R0 = {r0_value:.2f})")
    axes[0].grid(alpha=0.3)

    t = range(len(result["S"]))
    axes[1].plot(t, result["S"], label="S")
    axes[1].plot(t, result["I"], label="I")
    axes[1].plot(t, result["R"], label="R")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("SIR time series")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = _time_axis(result, len(result["S"]))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolation, path):
    """Compare infectious and hospitalised curves without and with isolation.

    baseline and isolation are dicts with keys "time", "I", "H", "Sq", "Eq".
    """
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    t = baseline["time"]
    axes[0].plot(t, baseline["I"], label="no isolation (q=0)", linestyle="--")
    axes[0].plot(t, isolation["I"], label="with isolation (q=1e-6)")
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Infectious curve before/after isolation")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    axes[1].plot(t, baseline["H"], label="H, no isolation", linestyle="--")
    axes[1].plot(t, isolation["H"], label="H, with isolation")
    axes[1].plot(t, isolation["Sq"], label="Sq, with isolation")
    axes[1].plot(t, isolation["Eq"], label="Eq, with isolation")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("Hospital and isolated compartments")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history, path, baseline=None):
    """Time series of the spatial model (optionally with a no-isolation baseline)."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = history["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, history["isolated"], label="isolated", color="black", linestyle=":")
    if baseline is not None:
        ax.plot(t, baseline["I"], label="I, no isolation", color="tab:red",
                linestyle="--", alpha=0.6)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(individuals, grid_size, day, path):
    """Scatter plot of individual positions coloured by infection status."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        xs = [ind.x for ind in individuals if ind.state == state]
        ys = [ind.y for ind in individuals if ind.state == state]
        ax.scatter(xs, ys, s=10, c=color, label=state)
    isolated = [ind for ind in individuals if ind.is_isolated]
    if isolated:
        ax.scatter([ind.x for ind in isolated], [ind.y for ind in isolated],
                   s=30, facecolors="none", edgecolors="black", label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {day}")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)
