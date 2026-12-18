"""Matplotlib visualisation of simulation results, real-data fits and spatial frames."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


class Visualizer:
    """Creates and saves all figures of the project."""

    def __init__(self, dpi=150, outputFormat="png"):
        self.dpi = int(dpi)
        self.outputFormat = outputFormat

    def _save(self, fig, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        fig.tight_layout()
        fig.savefig(path, dpi=self.dpi, format=self.outputFormat)
        plt.close(fig)
        return path

    def plot_si(self, result, path):
        """Time series of S and I."""
        t = np.arange(len(result["S"]))
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.plot(t, result["S"], label="S (susceptible)")
        ax.plot(t, result["I"], label="I (infectious)")
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.set_title("SI model time series")
        ax.legend()
        ax.grid(alpha=0.3)
        return self._save(fig, path)

    def plot_sir(self, result, path):
        """Phase diagram (S versus I) and time series of S, I and R."""
        s, i, r = result["S"], result["I"], result["R"]
        t = np.arange(len(s))
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
        ax1.plot(s, i, color="tab:purple")
        ax1.scatter([s[0]], [i[0]], color="green", zorder=3, label="start")
        ax1.set_xlabel("S (susceptible)")
        ax1.set_ylabel("I (infectious)")
        ax1.set_title("SIR phase diagram")
        ax1.legend()
        ax1.grid(alpha=0.3)
        ax2.plot(t, s, label="S")
        ax2.plot(t, i, label="I")
        ax2.plot(t, r, label="R")
        ax2.set_xlabel("Day")
        ax2.set_ylabel("Individuals")
        ax2.set_title("SIR time series")
        ax2.legend()
        ax2.grid(alpha=0.3)
        return self._save(fig, path)

    def plot_seir(self, result, path):
        """Multi-state time series of S, E, I and R."""
        t = result["time"]
        fig, ax = plt.subplots(figsize=(9, 5))
        for key in ("S", "E", "I", "R"):
            ax.plot(t, result[key], label=key)
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.set_title("SEIR model time series")
        ax.legend()
        ax.grid(alpha=0.3)
        return self._save(fig, path)

    def plot_isolation_comparison(self, baseline, isolated, path):
        """Infectious and exposed curves before (no isolation) and after isolation."""
        t = baseline["time"]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
        ax1.plot(t, baseline["I"], "--", label="I without isolation")
        ax1.plot(t, isolated["I"], label="I with isolation")
        ax1.set_title("Infectious individuals")
        ax2.plot(t, baseline["E"], "--", label="E without isolation")
        ax2.plot(t, isolated["E"], label="E with isolation")
        ax2.set_title("Exposed individuals")
        for ax in (ax1, ax2):
            ax.set_xlabel("Day")
            ax.set_ylabel("Individuals")
            ax.legend()
            ax.grid(alpha=0.3)
        return self._save(fig, path)

    def plot_spatial_timeseries(self, histories, path, population):
        """Infectious counts and cumulative infections for each isolation strategy."""
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
        for label, hist in histories.items():
            t = hist["time"]
            ax1.plot(t, hist["I"], label=label)
            ax2.plot(t, population - hist["S"], label=label)
        ax1.set_title("Infectious individuals (spatial model)")
        ax1.set_xlabel("Day")
        ax1.set_ylabel("Individuals")
        ax2.set_title("Cumulative infections (spatial model)")
        ax2.set_xlabel("Day")
        ax2.set_ylabel("Individuals")
        for ax in (ax1, ax2):
            ax.legend()
            ax.grid(alpha=0.3)
        return self._save(fig, path)

    def plot_spatial_frame(self, snapshot, path, grid_size, title):
        """Scatter plot of positions coloured by state; isolated individuals are crosses."""
        fig, ax = plt.subplots(figsize=(6, 6))
        x, y = snapshot["x"], snapshot["y"]
        states, isolated = snapshot["states"], snapshot["isolated"]
        for state, color in STATE_COLORS.items():
            free = (states == state) & (~isolated)
            ax.scatter(x[free], y[free], s=8, c=color, label=state)
            held = (states == state) & isolated
            ax.scatter(x[held], y[held], s=14, c=color, marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(title)
        ax.legend(loc="upper right", fontsize=8)
        return self._save(fig, path)

    def plot_fit(self, observed, predictions, path, title="Model fit to observed active infections"):
        """Observed series together with model predictions."""
        t = np.arange(len(observed))
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.plot(t, observed, "k.", label="observed")
        for name, pred in predictions.items():
            ax.plot(t, pred, label=name)
        ax.set_xlabel("Day since first record")
        ax.set_ylabel("Active infections I")
        ax.set_title(title)
        ax.legend()
        ax.grid(alpha=0.3)
        return self._save(fig, path)
