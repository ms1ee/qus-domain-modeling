"""Plotting utilities built on matplotlib (non-interactive Agg backend)."""

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red",
                "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the parent folder if needed."""
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        fig.tight_layout()
        fig.savefig(path, dpi=120)
        return True
    except OSError as exc:
        logger.error("Could not save figure %s: %s", path, exc)
        return False
    finally:
        plt.close(fig)


def plot_si(result, path):
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="S (susceptible)")
    ax.plot(result["time"], result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)
    for key in ("S", "I", "R"):
        ax2.plot(result["time"], result[key], label=key)
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key,
                color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(scenarios, path):
    """Compare infectious and hospitalised curves across isolation scenarios.

    ``scenarios`` maps a label to a result dict with keys time, I, H.
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for label, res in scenarios.items():
        ax1.plot(res["time"], res["I"], label=label)
        ax2.plot(res["time"], res["H"], label=label)
    ax1.set_title("Infectious individuals I(t)")
    ax2.set_title("Hospitalised individuals H(t)")
    for ax in (ax1, ax2):
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Counts of each state over time for the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key,
                color=STATE_COLORS[key])
    ax.plot(result["time"], result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian transmission model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size):
    """Save one scatter-plot frame per snapshot as frame_<index>.png.

    Returns the list of written file paths.
    """
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    written = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["state"]
        isolated = snap["isolated"]
        for key in ("S", "E", "I", "R"):
            mask = [s == key for s in states]
            mask_arr = [bool(m) for m in mask]
            xs = snap["x"][mask_arr]
            ys = snap["y"][mask_arr]
            ax.scatter(xs, ys, s=10, c=STATE_COLORS[key], label=key)
            iso = isolated[mask_arr]
            if iso.any():
                ax.scatter(xs[iso], ys[iso], s=28, facecolors="none",
                           edgecolors="k", linewidths=0.6)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['time']:.0f}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        file_path = out_path / f"frame_{index}.png"
        if _save(fig, file_path):
            written.append(file_path)
    return written
