"""Matplotlib figures for every model and analysis in the project."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402


def _save(fig, path, dpi=120):
    """Save a figure (creating its directory) and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set(xlabel="Day", ylabel="Individuals", title="SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Time series (left) and phase diagram S vs I (right) for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set(xlabel="Day", ylabel="Individuals", title="SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax2.scatter([result["S"][-1]], [result["I"][-1]], color="red", label="end")
    ax2.set(xlabel="Susceptible S", ylabel="Infectious I", title="SIR phase diagram")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set(xlabel="Day", ylabel="Individuals", title="SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves with and without isolation measures."""
    t = np.arange(len(isolated["I"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))
    ax1.plot(t, baseline["I"], "--", color="tab:red", label="I without isolation")
    ax1.plot(t, isolated["I"], color="tab:red", label="I with isolation")
    ax1.plot(t, baseline["E"], "--", color="tab:orange", label="E without isolation")
    ax1.plot(t, isolated["E"], color="tab:orange", label="E with isolation")
    ax1.plot(t, isolated["H"], color="tab:gray", label="H (hospital, with isolation)")
    ax1.set(xlabel="Day", ylabel="Individuals", title="Exposed and infectious")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)

    def total(res):
        return res["E"] + res["Eq"] + res["I"] + res["H"] + res["R"]

    ax2.plot(t, total(baseline), "--", label="cumulative infected, without isolation")
    ax2.plot(t, total(isolated), label="cumulative infected, with isolation")
    ax2.plot(t, isolated["Sq"] + isolated["Eq"], label="isolated (Sq + Eq), with isolation")
    ax2.set(xlabel="Day", ylabel="Individuals", title="Cumulative infections and isolation")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_frame(individuals, day, grid_size, path):
    """Scatter plot of individual positions coloured by infection status."""
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in colors.items():
        pts = [p for p in individuals if p.state == state and not p.is_isolated]
        if pts:
            ax.scatter([p.x for p in pts], [p.y for p in pts], s=10, c=color, label=state)
    isolated = [p for p in individuals if p.is_isolated]
    if isolated:
        ax.scatter([p.x for p in isolated], [p.y for p in isolated], s=30,
                   facecolors="none", edgecolors="black", linewidths=0.6, label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread - day {day}")
    ax.legend(loc="upper right", fontsize=7)
    return _save(fig, path, dpi=90)


def plot_spatial_timeseries(results, path):
    """Spatial model time series: all states (with isolation) and infectious counts per scenario."""
    main = results["with_isolation"]
    t = main["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))
    for key in ("S", "E", "I", "R"):
        ax1.plot(t, main[key], label=key)
    ax1.plot(t, main["isolated"], "--", color="black", label="isolated")
    ax1.set(xlabel="Day", ylabel="Individuals", title="Spatial Brownian SEIR (with isolation)")
    ax1.grid(alpha=0.3)
    ax1.legend()
    for label, res in results.items():
        if label.startswith("lines"):
            continue
        ax2.plot(res["time"], res["I"], label=f"I {label.replace('_', ' ')}")
    ax2.set(xlabel="Day", ylabel="Infectious individuals", title="Isolation inhibition effect")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_model_fit(observed_cumulative, predictions, path):
    """Observed cumulative confirmed cases against fitted model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = np.arange(len(observed_cumulative))
    ax.plot(t, observed_cumulative, "k.", label="observed cumulative confirmed")
    for name, pred in predictions.items():
        ax.plot(t[:len(pred)], pred, label=f"{name} fit")
    ax.set(xlabel="Day index", ylabel="Cumulative confirmed cases", title="Model fit to data")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
