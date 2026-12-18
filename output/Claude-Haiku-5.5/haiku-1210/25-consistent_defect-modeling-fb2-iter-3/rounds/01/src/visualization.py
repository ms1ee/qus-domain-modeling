"""Matplotlib figures for all models. Figures are written with the Agg backend."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save_figure(fig, path):
    """Create the output folder, save the figure and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    susceptible = np.asarray(result["S"])
    infectious = np.asarray(result["I"])
    days = np.arange(susceptible.size)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, susceptible, label="Susceptible S", color="tab:blue")
    ax.plot(days, infectious, label="Infectious I", color="tab:red")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    susceptible = np.asarray(result["S"])
    infectious = np.asarray(result["I"])
    recovered = np.asarray(result["R"])
    days = np.arange(susceptible.size)
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(12, 5))
    ax_phase.plot(susceptible, infectious, color="tab:purple")
    ax_phase.scatter([susceptible[0]], [infectious[0]], color="black", zorder=3, label="start")
    ax_phase.set_xlabel("Susceptible S")
    ax_phase.set_ylabel("Infectious I")
    ax_phase.set_title("SIR phase diagram (S-I plane)")
    ax_phase.legend()
    ax_phase.grid(alpha=0.3)

    ax_time.plot(days, susceptible, label="S", color="tab:blue")
    ax_time.plot(days, infectious, label="I", color="tab:red")
    ax_time.plot(days, recovered, label="R", color="tab:green")
    ax_time.set_xlabel("Day")
    ax_time.set_ylabel("Individuals")
    ax_time.set_title("SIR time series")
    ax_time.legend()
    ax_time.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series (S, E, I, R) for the SEIR model."""
    days = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(days, np.asarray(result[key]), label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious curves and cumulative infections before and after isolation."""
    days = np.asarray(isolated["time"])
    fig, (ax_i, ax_cum) = plt.subplots(1, 2, figsize=(12, 5))
    ax_i.plot(days, baseline["I"], "--", color="tab:red", label="Before isolation (q=0, lambda=0)")
    ax_i.plot(days, isolated["I"], "-", color="darkred", label="After isolation")
    ax_i.set_xlabel("Day")
    ax_i.set_ylabel("Infectious I")
    ax_i.set_title("Infectious population")
    ax_i.legend()
    ax_i.grid(alpha=0.3)

    cumulative_before = baseline["N"] - np.asarray(baseline["S"]) - np.asarray(baseline["Sq"])
    cumulative_after = isolated["N"] - np.asarray(isolated["S"]) - np.asarray(isolated["Sq"])
    ax_cum.plot(days, cumulative_before, "--", color="tab:blue", label="Before isolation")
    ax_cum.plot(days, cumulative_after, "-", color="navy", label="After isolation")
    ax_cum.set_xlabel("Day")
    ax_cum.set_ylabel("Cumulative infected (N - S - Sq)")
    ax_cum.set_title("Cumulative infections")
    ax_cum.legend()
    ax_cum.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_fit_to_data(observed_infectious, observed_recovered, predictions, path):
    """Observed data points and model trajectories for I and R."""
    observed_i = np.asarray(observed_infectious, dtype=float)
    observed_r = np.asarray(observed_recovered, dtype=float)
    days = np.arange(observed_i.size)
    fig, (ax_i, ax_r) = plt.subplots(1, 2, figsize=(12, 5))
    ax_i.scatter(days, observed_i, s=12, color="black", label="observed")
    ax_r.scatter(days, observed_r, s=12, color="black", label="observed")
    for name, (pred_i, pred_r) in predictions.items():
        ax_i.plot(days, np.asarray(pred_i)[:days.size], label=name)
        ax_r.plot(days, np.asarray(pred_r)[:days.size], label=name)
    ax_i.set_title("Active infected: observed vs fitted")
    ax_r.set_title("Removed (deaths + recovered): observed vs fitted")
    for ax in (ax_i, ax_r):
        ax.set_xlabel("Day")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def save_spatial_frame(individuals, day, grid_size, path):
    """Save a scatter plot of individual positions coloured by health state.

    Isolated individuals are drawn with 'x' markers.
    """
    fig, ax = plt.subplots(figsize=(6, 6), dpi=100)
    for state, color in STATE_COLORS.items():
        free = [(ind.x, ind.y) for ind in individuals if ind.state == state and not ind.is_isolated]
        isolated = [(ind.x, ind.y) for ind in individuals if ind.state == state and ind.is_isolated]
        if free:
            points = np.asarray(free)
            ax.scatter(points[:, 0], points[:, 1], s=8, color=color, label=state)
        if isolated:
            points = np.asarray(isolated)
            ax.scatter(points[:, 0], points[:, 1], s=14, color=color, marker="x")
    ax.scatter([], [], s=14, color="black", marker="x", label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread, day {day}")
    ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
    return _save_figure(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of state counts and isolated individuals for the spatial model."""
    days = np.asarray(history["time"])
    fig, ax = plt.subplots(figsize=(9, 5))
    for state, label in (("S", "Susceptible"), ("E", "Exposed"),
                         ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(days, np.asarray(history[state]), label=label, color=STATE_COLORS[state])
    ax.plot(days, np.asarray(history["isolated"]), "--", color="black", label="Isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)
