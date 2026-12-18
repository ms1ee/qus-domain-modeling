"""Matplotlib figures for the classic, isolation and spatial models."""

from __future__ import annotations

import os
from typing import Dict, List, Mapping, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


class Visualizer:
    """Creates and saves all figures under ``output_directory``.

    Attributes:
        dpi: figure resolution.
        output_directory: absolute path of the images root directory.
    """

    STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}

    def __init__(self, output_directory: str, dpi: int = 150) -> None:
        if int(dpi) < 1:
            raise ValueError("dpi must be >= 1")
        self.dpi = int(dpi)
        self.output_directory = os.path.abspath(output_directory)
        os.makedirs(self.output_directory, exist_ok=True)

    def _save(self, fig, relative_path: str) -> str:
        path = os.path.join(self.output_directory, relative_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fig.tight_layout()
        fig.savefig(path, dpi=self.dpi)
        plt.close(fig)
        return path

    @staticmethod
    def _decorate(ax, xlabel: str, ylabel: str, title: str) -> None:
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)

    def plot_si(self, result: Mapping[str, np.ndarray],
                filename: str = "SI_model_result.png") -> str:
        """Time series of S and I for the SI model."""
        days = np.arange(len(result["S"]))
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.plot(days, result["S"], label="Susceptible S")
        ax.plot(days, result["I"], label="Infectious I")
        self._decorate(ax, "Day", "Individuals", "SI model time series")
        return self._save(fig, filename)

    def plot_sir(self, result: Mapping[str, np.ndarray],
                 basic_reproduction_number: Optional[float] = None,
                 filename: str = "SIR_model_result.png") -> str:
        """SIR time series and S-I phase diagram in one figure."""
        days = np.arange(len(result["S"]))
        fig, (ax_ts, ax_phase) = plt.subplots(1, 2, figsize=(12, 5))
        for key in ("S", "I", "R"):
            ax_ts.plot(days, result[key], label=key)
        title = "SIR time series"
        if basic_reproduction_number is not None:
            title += f" (R0 = {basic_reproduction_number:.2f})"
        self._decorate(ax_ts, "Day", "Individuals", title)
        ax_phase.plot(result["S"], result["I"], color="tab:purple")
        self._decorate(ax_phase, "Susceptible S", "Infectious I",
                       "SIR phase diagram (S-I plane)")
        return self._save(fig, filename)

    def plot_seir(self, result: Mapping[str, np.ndarray],
                  filename: str = "SEIR_model_result.png") -> str:
        """Multi-state time series of the SEIR model."""
        time = np.asarray(result.get("time", np.arange(len(result["S"]))))
        fig, ax = plt.subplots(figsize=(9, 5))
        for key in ("S", "E", "I", "R"):
            ax.plot(time, result[key], label=key)
        self._decorate(ax, "Day", "Individuals", "SEIR model time series")
        return self._save(fig, filename)

    def plot_isolation_comparison(self, scenarios: Mapping[str, Mapping[str, np.ndarray]],
                                  filename: str = "isolation_comparison.png") -> str:
        """Compare infectious curves and quarantined counts across isolation scenarios."""
        fig, (ax_i, ax_q) = plt.subplots(1, 2, figsize=(13, 5))
        for label, data in scenarios.items():
            days = np.arange(len(data["I"]))
            ax_i.plot(days, data["I"], label=label)
            quarantined = data["Sq"] + data["Eq"] + data["H"]
            ax_q.plot(days, quarantined, label=label)
        self._decorate(ax_i, "Day", "Infectious I", "Transmission under isolation")
        self._decorate(ax_q, "Day", "Isolated + hospitalised",
                       "Isolated and hospitalised individuals")
        return self._save(fig, filename)

    def plot_spatial_frames(self, frames: Sequence[Mapping[str, object]], grid_size: float,
                            subdir: str = "spatial_spread_frames") -> List[str]:
        """Save one PNG per snapshot: positions coloured by health state."""
        paths: List[str] = []
        for index, frame in enumerate(frames):
            x = np.asarray(frame["x"])
            y = np.asarray(frame["y"])
            states = np.asarray(frame["states"])
            isolated = np.asarray(frame["isolated"], dtype=bool)
            fig, ax = plt.subplots(figsize=(6, 6))
            for state, color in self.STATE_COLORS.items():
                mask = (states == state) & ~isolated
                ax.scatter(x[mask], y[mask], s=6, c=color, label=state)
            if np.any(isolated):
                ax.scatter(x[isolated], y[isolated], s=14, facecolors="none",
                           edgecolors="black", linewidths=0.6, label="isolated")
            ax.set_xlim(0, grid_size)
            ax.set_ylim(0, grid_size)
            ax.set_title(f"Spatial spread, day {frame['day']}")
            ax.legend(loc="upper right", fontsize=7)
            paths.append(self._save(fig, os.path.join(subdir, f"frame_{index}.png")))
        return paths

    def plot_spatial_timeseries(self, results: Mapping[str, Mapping[str, np.ndarray]],
                                filename: str = "spatial_brownian_timeseries.png") -> str:
        """Infectious curves for all scenarios and state counts for the first one."""
        fig, (ax_i, ax_s) = plt.subplots(1, 2, figsize=(13, 5))
        for label, data in results.items():
            ax_i.plot(data["time"], data["I"], label=f"I ({label})")
        self._decorate(ax_i, "Day", "Infectious individuals", "Infection by scenario")
        first_label, first = next(iter(results.items()))
        for key in ("S", "E", "I", "R"):
            ax_s.plot(first["time"], first[key], label=key)
        ax_s.plot(first["time"], first["isolated"], "k--", label="isolated")
        self._decorate(ax_s, "Day", "Individuals", f"State counts ({first_label})")
        return self._save(fig, filename)
