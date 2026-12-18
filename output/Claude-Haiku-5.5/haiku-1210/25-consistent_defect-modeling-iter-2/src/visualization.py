"""Plotting helpers based on matplotlib (non-interactive Agg backend)."""

import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DEFAULT_DPI = 150
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save_figure(fig, path, dpi=DEFAULT_DPI):
    """Save and close a figure, creating the parent directory if needed."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def plot_si_result(result, path, dpi=DEFAULT_DPI):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path, dpi)


def plot_sir_result(result, path, dpi=DEFAULT_DPI):
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    s, i, r = result["S"], result["I"], result["R"]
    t = np.arange(len(s))
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(13, 5))

    ax_phase.plot(s, i, color="tab:purple")
    ax_phase.scatter([s[0]], [i[0]], color="green", label="start", zorder=3)
    ax_phase.scatter([s[-1]], [i[-1]], color="red", label="end", zorder=3)
    ax_phase.set_xlabel("Susceptible S")
    ax_phase.set_ylabel("Infectious I")
    ax_phase.set_title("SIR phase diagram (S-I)")
    ax_phase.legend()
    ax_phase.grid(alpha=0.3)

    ax_time.plot(t, s, label="S")
    ax_time.plot(t, i, label="I")
    ax_time.plot(t, r, label="R")
    ax_time.set_xlabel("Time (days)")
    ax_time.set_ylabel("Number of individuals")
    ax_time.set_title("SIR time series")
    ax_time.legend()
    ax_time.grid(alpha=0.3)
    return _save_figure(fig, path, dpi)


def plot_seir_result(result, path, dpi=DEFAULT_DPI):
    """Multi-state time series (S, E, I, R) for the SEIR model."""
    t = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path, dpi)


def plot_isolation_comparison(baseline, isolated, path, dpi=DEFAULT_DPI):
    """Compare infectious and hospitalised curves without and with isolation.

    ``baseline`` and ``isolated`` are dicts with keys "time", "I" and "H".
    """
    fig, (ax_i, ax_h) = plt.subplots(1, 2, figsize=(13, 5))
    ax_i.plot(baseline["time"], baseline["I"], "--", label="Without isolation")
    ax_i.plot(isolated["time"], isolated["I"], label="With isolation")
    ax_i.set_xlabel("Time (days)")
    ax_i.set_ylabel("Infectious I")
    ax_i.set_title("Infectious population")
    ax_i.legend()
    ax_i.grid(alpha=0.3)

    ax_h.plot(baseline["time"], baseline["H"], "--", label="Without isolation")
    ax_h.plot(isolated["time"], isolated["H"], label="With isolation")
    ax_h.set_xlabel("Time (days)")
    ax_h.set_ylabel("Hospitalised H")
    ax_h.set_title("Hospital occupancy")
    ax_h.legend()
    ax_h.grid(alpha=0.3)
    return _save_figure(fig, path, dpi)


def plot_spatial_frame(snapshot, grid_size, path, dpi=DEFAULT_DPI):
    """Scatter plot of individual positions coloured by health state."""
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    states = snapshot["state"]
    xs, ys = snapshot["x"], snapshot["y"]
    isolated = snapshot["isolated"]
    for state, color in STATE_COLORS.items():
        free = (states == state) & (~isolated)
        ax.scatter(xs[free], ys[free], s=10, color=color,
                   label=f"{state} ({int(free.sum())})")
        iso = (states == state) & isolated
        if iso.any():
            ax.scatter(xs[iso], ys[iso], s=22, color=color, marker="x")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_xlabel("x (grid units)")
    ax.set_ylabel("y (grid units)")
    ax.set_title(f"Spatial spread, day {snapshot['day']} (x = isolated)")
    ax.legend(loc="upper right", fontsize=8)
    return _save_figure(fig, path, dpi)


def save_spatial_frames(snapshots, out_dir, grid_size, interval=5, dpi=DEFAULT_DPI):
    """Save frame_<day>.png for every ``interval``-th day. Returns the file paths."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for snap in snapshots:
        if snap["day"] % max(int(interval), 1) == 0:
            path = os.path.join(out_dir, f"frame_{snap['day']}.png")
            paths.append(plot_spatial_frame(snap, grid_size, path, dpi))
    return paths


def plot_spatial_timeseries(result, path, dpi=DEFAULT_DPI):
    """Time series of state counts and isolated individuals for the spatial model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path, dpi)
