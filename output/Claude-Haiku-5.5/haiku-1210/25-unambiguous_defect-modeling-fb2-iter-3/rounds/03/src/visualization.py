"""Matplotlib figure generation for all simulation modules."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {
    "S": "tab:blue",
    "E": "tab:orange",
    "I": "tab:red",
    "R": "tab:green",
}


def _save(fig, path):
    """Save a figure to ``path`` (creating parent folders) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    time = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="Susceptible (S)", color="tab:blue")
    ax.plot(time, result["I"], label="Infectious (I)", color="tab:red")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result, basic_reproduction_number, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible (S)")
    ax1.set_ylabel("Infectious (I)")
    ax1.set_title("SIR phase diagram")
    ax1.grid(True, alpha=0.3)
    time = result["time"]
    ax2.plot(time, result["S"], label="S", color="tab:blue")
    ax2.plot(time, result["I"], label="I", color="tab:red")
    ax2.plot(time, result["R"], label="R", color="tab:green")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title(f"SIR time series (R0 = {basic_reproduction_number:.3g})")
    ax2.grid(True, alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    time = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(
        f"SEIR model (R0 = {result['R0_basic']:.3g})"
    )
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(scenarios, path):
    """Compare infectious and hospitalized curves across isolation
    scenarios.

    Parameters
    ----------
    scenarios : dict
        Mapping scenario name to a dict with "time", "I" and "H" arrays.
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for name, data in scenarios.items():
        ax1.plot(data["time"], data["I"], label=name)
        ax2.plot(data["time"], data["H"], label=name)
    ax1.set_title("Infectious individuals (I)")
    ax2.set_title("Hospitalized individuals (H)")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(with_isolation, without_isolation, path):
    """Spatial model time series with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    for ax, result, title in (
        (ax1, with_isolation, "With isolation"),
        (ax2, without_isolation, "Without isolation"),
    ):
        time = result["time"]
        for key in ("S", "E", "I", "R"):
            ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
        ax.set_title(title)
        ax.set_xlabel("Day")
        ax.grid(True, alpha=0.3)
        ax.legend()
    ax1.set_ylabel("Individuals")
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size=50, frame_every=5):
    """Save scatter plots of positions and states, one file per frame.

    Files are named ``frame_<day>.png`` inside ``out_dir``.
    Returns the list of written paths.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        day = snap["day"]
        if day % frame_every != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        colors = [STATE_COLORS[s] for s in snap["state"]]
        edges = ["black" if flag else "none" for flag in snap["isolated"]]
        ax.scatter(snap["x"], snap["y"], c=colors, s=12,
                   edgecolors=edges, linewidths=0.6)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        counts = {s: snap["state"].count(s) for s in STATE_COLORS}
        ax.set_title(
            f"Day {day}: S={counts['S']} E={counts['E']} "
            f"I={counts['I']} R={counts['R']}"
        )
        path = out / f"frame_{day}.png"
        fig.tight_layout()
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(str(path))
    return paths
