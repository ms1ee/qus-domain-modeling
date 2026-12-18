"""Matplotlib figures for all models (headless, PNG output)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless backend; must precede pyplot import
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def _cumulative_infections(res):
    return res["E"] + res["I"] + res["Eq"] + res["H"] + res["R"]


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, path, basic_reproduction_number=None):
    """Time series and S-I phase diagram for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.plot(t, result["R"], label="R (recovered)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    title = "SIR time series"
    if basic_reproduction_number is not None:
        title += f" (R0 = {basic_reproduction_number:.2f})"
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)

    ax2 = axes[1]
    ax2.plot(result["S"], result["I"], "-", color="tab:purple")
    ax2.plot(result["S"][0], result["I"][0], "go", label="start")
    ax2.plot(result["S"][-1], result["I"][-1], "ks", label="end")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("Phase diagram (S-I plane)")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series (S, E, I, R) for the SEIR model."""
    t = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result.get('R0_basic', float('nan')):.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before, after, path, before_label="without isolation (q=0)",
                              after_label="with isolation"):
    """Compare infectious counts and cumulative infections before and after isolation."""
    t = before["time"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(t, before["I"], "--", label=f"I {before_label}")
    axes[0].plot(t, after["I"], label=f"I {after_label}")
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Infectious curve: isolation effect")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    axes[1].plot(t, _cumulative_infections(before), "--", label=before_label)
    axes[1].plot(t, _cumulative_infections(after), label=after_label)
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Cumulative infected")
    axes[1].set_title("Cumulative infections")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(results_by_label, path, focus_label=None):
    """Infectious curves for all strategies and S/E/I/R for the focus strategy."""
    labels = list(results_by_label.keys())
    focus = focus_label if focus_label in results_by_label else labels[-1]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for label in labels:
        res = results_by_label[label]
        axes[0].plot(res["time"], res["I"], label=label)
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Spatial model: infectious count by isolation strategy")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)

    res = results_by_label[focus]
    for key in ("S", "E", "I", "R"):
        axes[1].plot(res["time"], res[key], label=key, color=STATE_COLORS[key])
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title(f"Spatial model: {focus}")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(history, grid_size, out_dir, every=5):
    """Save one scatter-plot frame every `every` steps as frame_<step>.png."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for idx, snap in enumerate(history):
        if idx % max(1, int(every)) != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            in_state = snap["state"] == state
            free = in_state & ~snap["isolated"]
            ax.scatter(snap["x"][free], snap["y"][free], s=10, c=color, label=state)
            isolated = in_state & snap["isolated"]
            if np.any(isolated):
                ax.scatter(snap["x"][isolated], snap["y"][isolated], s=22,
                           facecolors="none", edgecolors="black",
                           label=f"{state} (isolated)")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['time']:g}")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, out / f"frame_{idx}.png"))
    return paths
