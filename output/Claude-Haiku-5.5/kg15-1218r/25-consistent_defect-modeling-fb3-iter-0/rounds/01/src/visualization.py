"""Matplotlib visualisations for all model outputs."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Sequence, Union

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


class Visualizer:
    """Creates and saves all PNG figures of the project."""

    def __init__(self, dpi: int = 150) -> None:
        self.dpi = int(dpi)

    def _save(self, fig, path: Union[str, Path]) -> str:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        fig.tight_layout()
        fig.savefig(target, dpi=self.dpi)
        plt.close(fig)
        return str(target)

    def plot_si(self, result: Dict[str, np.ndarray], time: np.ndarray,
                path: Union[str, Path]) -> str:
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.plot(time, result["S"], label="S (susceptible)")
        ax.plot(time, result["I"], label="I (infectious)")
        ax.set(xlabel="Time (days)", ylabel="Population", title="SI model")
        ax.grid(alpha=0.3)
        ax.legend()
        return self._save(fig, path)

    def plot_sir(self, result: Dict[str, np.ndarray], time: np.ndarray,
                 path: Union[str, Path], r0: float = float("nan")) -> str:
        r0_text = f"{r0:.3f}" if np.isfinite(r0) else "inf"
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
        ax1.plot(result["S"], result["I"], color="tab:purple")
        ax1.set(xlabel="S (susceptible)", ylabel="I (infectious)",
                title=f"SIR phase diagram (R0={r0_text})")
        ax1.grid(alpha=0.3)
        ax2.plot(time, result["S"], label="S")
        ax2.plot(time, result["I"], label="I")
        ax2.plot(time, result["R"], label="R")
        ax2.set(xlabel="Time (days)", ylabel="Population", title="SIR time series")
        ax2.grid(alpha=0.3)
        ax2.legend()
        return self._save(fig, path)

    def plot_seir(self, result: Dict[str, np.ndarray], path: Union[str, Path]) -> str:
        fig, ax = plt.subplots(figsize=(9, 5.5))
        time = result["time"]
        for key in ("S", "E", "I", "R"):
            ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
        ax.set(xlabel="Time (days)", ylabel="Population", title="SEIR model")
        ax.grid(alpha=0.3)
        ax.legend()
        return self._save(fig, path)

    def plot_isolation_comparison(self, time: np.ndarray, baseline: Dict[str, np.ndarray],
                                  isolated: Dict[str, np.ndarray],
                                  path: Union[str, Path]) -> str:
        fig, axes = plt.subplots(1, 3, figsize=(16, 5))
        panels = [("I", "Infectious I"), ("ever_infected", "Cumulative infections (N - S)"),
                  ("H", "Hospitalised H")]
        for ax, (key, title) in zip(axes, panels):
            ax.plot(time, baseline[key], "--", label="without isolation")
            ax.plot(time, isolated[key], "-", label="with isolation")
            ax.set(xlabel="Time (days)", ylabel="Population", title=title)
            ax.grid(alpha=0.3)
            ax.legend()
        fig.suptitle("Effect of isolation measures")
        return self._save(fig, path)

    def plot_spatial_timeseries(self, history: Dict[str, np.ndarray],
                                path: Union[str, Path]) -> str:
        fig, ax = plt.subplots(figsize=(9, 5.5))
        time = history["time"]
        for key in ("S", "E", "I", "R"):
            ax.plot(time, history[key], label=key, color=STATE_COLORS[key])
        ax.plot(time, history["isolated"], "k--", label="isolated")
        ax.set(xlabel="Time (days)", ylabel="Individuals",
               title="Spatial Brownian SEIR model")
        ax.grid(alpha=0.3)
        ax.legend()
        return self._save(fig, path)

    def save_spatial_frames(self, frames: Sequence[Dict[str, np.ndarray]], grid_size: float,
                            directory: Union[str, Path], stride: int = 1) -> List[str]:
        """Save snapshots of individual positions as frame_<day>.png."""
        out = Path(directory)
        out.mkdir(parents=True, exist_ok=True)
        paths: List[str] = []
        stride = max(1, int(stride))
        for idx, frame in enumerate(frames):
            if idx % stride:
                continue
            fig, ax = plt.subplots(figsize=(6, 6))
            for code, state in enumerate(("S", "E", "I", "R")):
                mask = frame["state"] == code
                isolated_mask = mask & frame["isolated"]
                normal_mask = mask & ~frame["isolated"]
                ax.scatter(frame["x"][normal_mask], frame["y"][normal_mask], s=8,
                           color=STATE_COLORS[state], label=state)
                if isolated_mask.any():
                    ax.scatter(frame["x"][isolated_mask], frame["y"][isolated_mask], s=30,
                               facecolors="none", edgecolors="black", marker="s",
                               label=f"{state} (isolated)")
            ax.set_xlim(0, grid_size)
            ax.set_ylim(0, grid_size)
            ax.set_aspect("equal")
            ax.set_title(f"Day {idx}")
            ax.legend(loc="upper right", fontsize=7)
            target = out / f"frame_{idx}.png"
            fig.savefig(target, dpi=self.dpi)
            plt.close(fig)
            paths.append(str(target))
        return paths
