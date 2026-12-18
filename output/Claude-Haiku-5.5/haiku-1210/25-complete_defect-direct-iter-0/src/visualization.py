"""Matplotlib figures for model results, isolation comparison, spatial spread
and real-data fits. All figures are written to disk with the Agg backend."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=120):
    """Save a figure, creating its directory, and close it."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def plot_si_model(result, path):
    """Time series of S(t) and I(t) for the SI model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], color="tab:blue", label="S(t) susceptible")
    ax.plot(t, result["I"], color="tab:red", label="I(t) infectious")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_model(result, path):
    """Phase diagram (S versus I) and time series of the SIR model."""
    t = result["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], color="tab:blue", label="S")
    ax2.plot(t, result["I"], color="tab:red", label="I")
    ax2.plot(t, result["R"], color="tab:green", label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(without, with_iso, path):
    """Compare epidemic curves with and without isolation measures."""
    t = with_iso["time"]
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    panels = (("I", "Infectious I(t)", axes[0, 0]),
              ("E", "Exposed E(t)", axes[0, 1]),
              ("H", "Hospitalised H(t)", axes[1, 0]))
    for key, title, ax in panels:
        ax.plot(without["time"], without[key], "--", color="black", label="no isolation")
        ax.plot(t, with_iso[key], "-", color="tab:red", label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.legend()
        ax.grid(alpha=0.3)
    ax = axes[1, 1]
    total0 = with_iso["S"][0] + with_iso["E"][0] + with_iso["I"][0] + with_iso["Sq"][0] \
        + with_iso["Eq"][0] + with_iso["H"][0] + with_iso["R"][0]
    cum_with = total0 - with_iso["S"] - with_iso["Sq"]
    cum_without = (without["N"] - without["S"])
    ax.plot(without["time"], cum_without, "--", color="black", label="no isolation")
    ax.plot(t, cum_with, "-", color="tab:purple", label="with isolation")
    ax.set_title("Cumulative infections (N - S - Sq)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(snapshots, grid_size, out_dir, dpi=80):
    """Write one PNG per snapshot as frame_<index>.png and return the paths."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for idx, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        for code, state in enumerate(("S", "E", "I", "R")):
            mask = (snap["state"] == code) & (~snap["isolated"])
            ax.scatter(snap["x"][mask], snap["y"][mask], s=6,
                       color=STATE_COLORS[state], label=state)
            iso_mask = (snap["state"] == code) & snap["isolated"]
            if np.any(iso_mask):
                ax.scatter(snap["x"][iso_mask], snap["y"][iso_mask], s=14,
                           marker="x", color="black")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Spatial spread, step {idx} (x = isolated)")
        ax.legend(loc="upper right", fontsize=7, markerscale=2)
        path = os.path.join(out_dir, "frame_%d.png" % idx)
        _save(fig, path, dpi=dpi)
        paths.append(path)
    return paths


def plot_spatial_timeseries(runs, path):
    """Infectious counts, exposed counts and cumulative infections for each run."""
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    for label, res in runs.items():
        t = res["time"]
        axes[0].plot(t, res["I"], label=label)
        axes[1].plot(t, res["E"], label=label)
        axes[2].plot(t, res["cumulative_infected"], label=label)
    axes[0].set_title("Infectious individuals I(t)")
    axes[1].set_title("Exposed individuals E(t)")
    axes[2].set_title("Cumulative infected (N - S)")
    for ax in axes:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)


def plot_real_data_fit(time, observed, predictions, path):
    """Observed infectious series versus model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.scatter(time, observed, s=14, color="black", label="observed I")
    for name, pred in predictions.items():
        ax.plot(time, pred, label=f"{name} prediction")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Infectious cases")
    ax.set_title("Hubei COVID-19 data: model fit")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
