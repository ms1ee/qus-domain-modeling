"""Figure generation for all models (matplotlib, non-interactive backend)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


class PlotGenerator:
    """Creates and saves the figures of the project inside one output directory."""

    def __init__(self, output_directory, dpi=150, image_format="png"):
        self.output_directory = output_directory
        self.dpi = dpi
        self.image_format = image_format
        os.makedirs(output_directory, exist_ok=True)

    def _save(self, fig, filename):
        path = os.path.join(self.output_directory, filename)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fig.tight_layout()
        fig.savefig(path, dpi=self.dpi, format=self.image_format)
        plt.close(fig)
        return path

    @staticmethod
    def _plot_series(ax, time, series, title, ylabel="Number of individuals"):
        for label, values in series:
            ax.plot(time, values, label=label, color=STATE_COLORS.get(label))
        ax.set_xlabel("Day")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.legend()
        ax.grid(True, alpha=0.3)

    def plot_si(self, result, filename="SI_model_result.png"):
        """Time series of S and I for the SI model."""
        fig, ax = plt.subplots(figsize=(8, 5))
        time = np.arange(len(result["S"]))
        self._plot_series(ax, time, [("S", result["S"]), ("I", result["I"])], "SI model: time series")
        return self._save(fig, filename)

    def plot_sir(self, result, filename="SIR_model_result.png"):
        """Phase diagram (S versus I) and time series for the SIR model."""
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
        ax1.plot(result["S"], result["I"], color="tab:red")
        ax1.set_xlabel("Susceptible S")
        ax1.set_ylabel("Infectious I")
        ax1.set_title("SIR phase diagram (S-I)")
        ax1.grid(True, alpha=0.3)
        time = np.arange(len(result["S"]))
        self._plot_series(
            ax2,
            time,
            [("S", result["S"]), ("I", result["I"]), ("R", result["R"])],
            "SIR model: time series",
        )
        return self._save(fig, filename)

    def plot_seir(self, result, filename="SEIR_model_result.png"):
        """Multi-state time series of the SEIR model."""
        fig, ax = plt.subplots(figsize=(9, 5.5))
        self._plot_series(
            ax,
            result["time"],
            [("S", result["S"]), ("E", result["E"]), ("I", result["I"]), ("R", result["R"])],
            "SEIR model: time series",
        )
        return self._save(fig, filename)

    def plot_isolation_comparison(self, baseline, isolated, filename="isolation_comparison.png"):
        """Infectious and exposed curves before (no measures) and after isolation measures."""
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
        time = baseline["time"]
        ax1.plot(time, baseline["I"], "--", color="tab:red", label="I without isolation")
        ax1.plot(isolated["time"], isolated["I"], color="darkred", label="I with isolation")
        ax1.set_title("Infectious individuals")
        ax2.plot(time, baseline["E"], "--", color="tab:orange", label="E without isolation")
        ax2.plot(isolated["time"], isolated["E"], color="darkorange", label="E with isolation")
        ax2.set_title("Exposed individuals")
        for ax in (ax1, ax2):
            ax.set_xlabel("Day")
            ax.set_ylabel("Number of individuals")
            ax.legend()
            ax.grid(True, alpha=0.3)
        return self._save(fig, filename)

    def plot_spatial_timeseries(self, history, filename="spatial_brownian_timeseries.png"):
        """Daily state counts of the spatial Brownian model."""
        fig, ax = plt.subplots(figsize=(9, 5.5))
        time = history["time"]
        self._plot_series(
            ax,
            time,
            [("S", history["S"]), ("E", history["E"]), ("I", history["I"]), ("R", history["R"])],
            "Spatial Brownian SEIR: time series",
        )
        ax.plot(time, history["isolated"], "k--", label="isolated")
        ax.legend()
        return self._save(fig, filename)

    def save_spatial_frames(self, snapshots, grid_size, subdir="spatial_spread_frames"):
        """Save one PNG per snapshot as subdir/frame_<index>.png; returns the file paths."""
        directory = os.path.join(self.output_directory, subdir)
        os.makedirs(directory, exist_ok=True)
        paths = []
        for index, snap in enumerate(snapshots):
            fig, ax = plt.subplots(figsize=(6, 6))
            for state, color in STATE_COLORS.items():
                mask = snap["states"] == state
                ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state, edgecolors="none")
            iso = snap["isolated"]
            if np.any(iso):
                ax.scatter(
                    snap["x"][iso],
                    snap["y"][iso],
                    s=28,
                    facecolors="none",
                    edgecolors="black",
                    linewidths=0.6,
                    label="isolated",
                )
            ax.set_xlim(0, grid_size)
            ax.set_ylim(0, grid_size)
            ax.set_aspect("equal")
            ax.set_title(f"Day {snap['day']}")
            ax.legend(loc="upper right", fontsize=7)
            path = os.path.join(directory, f"frame_{index}.png")
            fig.savefig(path, dpi=self.dpi)
            plt.close(fig)
            paths.append(path)
        return paths
