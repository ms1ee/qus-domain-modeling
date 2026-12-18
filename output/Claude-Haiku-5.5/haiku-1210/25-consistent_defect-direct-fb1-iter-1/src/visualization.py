"""Matplotlib figures for all models. Uses the non-interactive Agg backend."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure to path (creating the folder) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible S")
    ax.plot(result["time"], result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model: time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, path):
    """Time series plus S-I and I-R phase diagrams for the SIR model."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    axes[0].plot(result["time"], result["S"], label="S")
    axes[0].plot(result["time"], result["I"], label="I")
    axes[0].plot(result["time"], result["R"], label="R")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Population")
    axes[0].set_title("SIR time series")
    axes[0].legend()
    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].set_xlabel("S")
    axes[1].set_ylabel("I")
    axes[1].set_title("Phase diagram (S-I)")
    axes[2].plot(result["R"], result["I"], color="tab:brown")
    axes[2].set_xlabel("R")
    axes[2].set_ylabel("I")
    axes[2].set_title("Phase diagram (R-I)")
    for ax in axes:
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of S, E, I and R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model: multi-state time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves with and without isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = baseline["time"]
    axes[0].plot(t, baseline["I"], "--", label="Without isolation")
    axes[0].plot(t, isolated["I"], label="With isolation")
    axes[0].set_title("Infectious population I(t)")
    axes[0].set_xlabel("Time (days)")
    axes[0].legend()
    axes[1].plot(t, baseline["E"] + baseline["I"], "--", label="Without isolation")
    axes[1].plot(t, isolated["E"] + isolated["I"], label="With isolation")
    axes[1].set_title("Active infections E(t) + I(t)")
    axes[1].set_xlabel("Time (days)")
    axes[1].legend()
    for ax in axes:
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of the spatial model compartments and isolated count."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(history["time"], history[key], label=key, color=STATE_COLORS[key])
    ax.plot(history["time"], history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model: time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(model, out_dir, interval=5):
    """Save animation frames frame_<step>.png showing positions and states.

    Frames are written every ``interval`` steps and always for the final step.
    Returns the list of written paths.
    """
    if not model.snapshots:
        raise ValueError("model has no snapshots; run run_simulation() first")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    last = len(model.snapshots) - 1
    paths = []
    for step, snap in enumerate(model.snapshots):
        if step % max(1, int(interval)) != 0 and step != last:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        iso = snap["isolated"]
        if iso.any():
            ax.scatter(snap["x"][iso], snap["y"][iso], s=40, facecolors="none",
                       edgecolors="k", label="isolated")
        ax.set_xlim(0, model.grid_size)
        ax.set_ylim(0, model.grid_size)
        ax.set_title("Spatial spread, day {}".format(step))
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        ax.legend(loc="upper right", fontsize=7)
        path = out_dir / "frame_{}.png".format(step)
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths
