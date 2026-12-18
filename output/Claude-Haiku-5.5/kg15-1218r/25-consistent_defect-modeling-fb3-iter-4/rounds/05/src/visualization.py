"""Matplotlib visualisations for all models and the spatial animation frames."""
from __future__ import annotations

import os
from dataclasses import dataclass

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:gray", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


@dataclass
class AnimationFrame:
    """One saved spatial animation frame."""

    frame_index: int
    file_path: str


class Visualizer:
    """Creates and saves figures in the output directory."""

    def __init__(self, output_directory: str, dpi: int = 150) -> None:
        self.output_directory = output_directory
        self.dpi = int(dpi)
        os.makedirs(output_directory, exist_ok=True)

    def _save(self, fig, filename: str) -> str:
        path = os.path.join(self.output_directory, filename)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fig.tight_layout()
        fig.savefig(path, dpi=self.dpi)
        plt.close(fig)
        return path

    def plot_si(self, result: dict, filename: str = "SI_model_result.png") -> str:
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.plot(result["time"], result["S"], label="S (susceptible)")
        ax.plot(result["time"], result["I"], label="I (infectious)")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.set_title("SI model")
        ax.legend()
        ax.grid(alpha=0.3)
        return self._save(fig, filename)

    def plot_sir(self, result: dict, filename: str = "SIR_model_result.png") -> str:
        fig, axes = plt.subplots(1, 2, figsize=(13, 5))
        axes[0].plot(result["S"], result["I"], color="tab:purple")
        axes[0].set_xlabel("S")
        axes[0].set_ylabel("I")
        axes[0].set_title("SIR phase diagram (S vs I)")
        axes[0].grid(alpha=0.3)
        for key in ("S", "I", "R"):
            axes[1].plot(result["time"], result[key], label=key)
        axes[1].set_xlabel("Time (days)")
        axes[1].set_ylabel("Individuals")
        axes[1].set_title("SIR time series")
        axes[1].legend()
        axes[1].grid(alpha=0.3)
        return self._save(fig, filename)

    def plot_seir(self, result: dict, filename: str = "SEIR_model_result.png") -> str:
        fig, ax = plt.subplots(figsize=(9, 5))
        for key in ("S", "E", "I", "R"):
            ax.plot(result["time"], result[key], label=key)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.set_title("SEIR model")
        ax.legend()
        ax.grid(alpha=0.3)
        return self._save(fig, filename)

    def plot_isolation_comparison(self, baseline: dict, isolated: dict,
                                  filename: str = "isolation_comparison.png") -> str:
        fig, axes = plt.subplots(1, 2, figsize=(13, 5))
        axes[0].plot(baseline["time"], baseline["I"], "--", label="I without isolation")
        axes[0].plot(isolated["time"], isolated["I"], label="I with isolation")
        axes[0].set_xlabel("Time (days)")
        axes[0].set_ylabel("Individuals")
        axes[0].set_title("Infectious curve before/after isolation")
        axes[0].legend()
        axes[0].grid(alpha=0.3)
        axes[1].plot(baseline["time"], baseline["H"], "--", label="H without isolation")
        axes[1].plot(isolated["time"], isolated["H"], label="H with isolation")
        axes[1].plot(isolated["time"], isolated["Sq"] + isolated["Eq"], label="Sq+Eq (isolated)")
        axes[1].set_xlabel("Time (days)")
        axes[1].set_ylabel("Individuals")
        axes[1].set_title("Hospitalised and isolated individuals")
        axes[1].legend()
        axes[1].grid(alpha=0.3)
        return self._save(fig, filename)

    def plot_spatial_timeseries(self, baseline: dict, isolated: dict,
                                filename: str = "spatial_brownian_timeseries.png") -> str:
        fig, axes = plt.subplots(1, 2, figsize=(13, 5))
        for key in ("S", "E", "I", "R"):
            axes[0].plot(isolated["time"], isolated[key], label=key)
        axes[0].set_title("Spatial SEIR with isolation strategy")
        axes[1].plot(baseline["time"], baseline["I"], "--", label="I without isolation")
        axes[1].plot(isolated["time"], isolated["I"], label="I with isolation")
        axes[1].set_title("Inhibition effect of isolation")
        for ax in axes:
            ax.set_xlabel("Time (days)")
            ax.set_ylabel("Individuals")
            ax.legend()
            ax.grid(alpha=0.3)
        return self._save(fig, filename)

    def save_spatial_frames(self, history: list[dict], frame_dir: str, interval: int = 5,
                            grid_size: int = 50) -> list[AnimationFrame]:
        """Save one PNG per selected day showing positions and infection states."""
        os.makedirs(frame_dir, exist_ok=True)
        frames: list[AnimationFrame] = []
        selected = history[::max(1, int(interval))]
        for index, snap in enumerate(selected):
            fig, ax = plt.subplots(figsize=(6, 6))
            states = np.asarray(snap["states"])
            isolated = np.asarray(snap["isolated"], dtype=bool)
            x = np.asarray(snap["x"])
            y = np.asarray(snap["y"])
            for state, color in STATE_COLORS.items():
                mask = states == state
                if np.any(mask):
                    edges = ["black" if flag else "none" for flag in isolated[mask]]
                    ax.scatter(x[mask], y[mask], s=12, c=color, label=state,
                               edgecolors=edges, linewidths=0.6)
            ax.set_xlim(0, grid_size)
            ax.set_ylim(0, grid_size)
            ax.set_title(f"Day {snap['day']} (black edge = isolated)")
            ax.legend(loc="upper right", fontsize=8)
            path = os.path.join(frame_dir, f"frame_{index}.png")
            fig.savefig(path, dpi=min(self.dpi, 100))
            plt.close(fig)
            frames.append(AnimationFrame(index, path))
        return frames
