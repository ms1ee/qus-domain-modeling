"""Matplotlib figure generation for every model in the project."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Mapping, Optional, Sequence, Union

import matplotlib

matplotlib.use("Agg")  # headless rendering; no display required
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from config import FRAME_DIR, IMAGE_DIR  # noqa: E402

logger = logging.getLogger(__name__)


class Visualization:
    """Create and save all figures used in the report."""

    STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}

    def __init__(self, output_dir: Union[str, Path] = IMAGE_DIR, dpi: int = 150, output_format: str = "png") -> None:
        if int(dpi) <= 0:
            raise ValueError("dpi must be positive")
        self.output_dir = Path(output_dir)
        self.dpi = int(dpi)
        self.output_format = str(output_format).lstrip(".")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _save(self, fig: "plt.Figure", filename: str, directory: Optional[Path] = None) -> Path:
        target_dir = Path(directory) if directory is not None else self.output_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        path = target_dir / filename
        try:
            fig.savefig(path, dpi=self.dpi, bbox_inches="tight")
        finally:
            plt.close(fig)
        logger.info("saved figure %s", path)
        return path

    # ------------------------------------------------------------------
    def plot_si(self, result: Mapping[str, np.ndarray], filename: str = "SI_model_result.png") -> Path:
        """Time series of the SI model."""
        fig, ax = plt.subplots(figsize=(8, 5))
        t = result["time"]
        ax.plot(t, result["S"], label="Susceptible S")
        ax.plot(t, result["I"], label="Infectious I")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.set_title("SI model time series")
        ax.grid(alpha=0.3)
        ax.legend()
        return self._save(fig, filename)

    def plot_sir(self, result: Mapping[str, np.ndarray], filename: str = "SIR_model_result.png") -> Path:
        """Phase diagram (S versus I) and time series of the SIR model."""
        fig, axes = plt.subplots(1, 2, figsize=(13, 5))
        axes[0].plot(result["S"], result["I"], color="tab:purple")
        axes[0].set_xlabel("Susceptible S")
        axes[0].set_ylabel("Infectious I")
        axes[0].set_title("SIR phase diagram")
        axes[0].grid(alpha=0.3)
        t = result["time"]
        axes[1].plot(t, result["S"], label="S")
        axes[1].plot(t, result["I"], label="I")
        axes[1].plot(t, result["R"], label="R")
        axes[1].set_xlabel("Time (days)")
        axes[1].set_ylabel("Individuals")
        axes[1].set_title("SIR time series")
        axes[1].grid(alpha=0.3)
        axes[1].legend()
        return self._save(fig, filename)

    def plot_seir(self, result: Mapping[str, np.ndarray], filename: str = "SEIR_model_result.png") -> Path:
        """Multi-state time series of the SEIR model."""
        fig, ax = plt.subplots(figsize=(9, 5.5))
        t = result["time"]
        for key, label in (("S", "Susceptible S"), ("E", "Exposed E"), ("I", "Infectious I"), ("R", "Recovered R")):
            ax.plot(t, result[key], label=label, color=self.STATE_COLORS[key])
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.set_title("SEIR model time series")
        ax.grid(alpha=0.3)
        ax.legend()
        return self._save(fig, filename)

    def plot_isolation_comparison(
        self,
        baseline: Mapping[str, np.ndarray],
        isolated: Mapping[str, np.ndarray],
        filename: str = "isolation_comparison.png",
    ) -> Path:
        """Compare transmission curves with and without isolation measures."""
        fig, axes = plt.subplots(2, 2, figsize=(13, 9))
        t = baseline["time"]
        ax = axes[0, 0]
        ax.plot(t, baseline["I"], "--", label="No isolation")
        ax.plot(t, isolated["I"], label="With isolation")
        ax.set_title("Infectious I(t)")
        ax = axes[0, 1]
        ax.plot(t, baseline["E"], "--", label="No isolation")
        ax.plot(t, isolated["E"], label="With isolation")
        ax.set_title("Exposed E(t)")
        ax = axes[1, 0]
        ax.plot(t, isolated["Sq"] + isolated["Eq"], label="Isolated (Sq + Eq)")
        ax.plot(t, isolated["H"], label="Hospitalised H")
        ax.set_title("Isolation and hospital states (with isolation)")
        ax = axes[1, 1]
        ax.plot(t, baseline["R"], "--", label="No isolation")
        ax.plot(t, isolated["R"], label="With isolation")
        ax.set_title("Recovered R(t)")
        for ax in axes.ravel():
            ax.set_xlabel("Time (days)")
            ax.set_ylabel("Individuals")
            ax.grid(alpha=0.3)
            ax.legend()
        fig.suptitle("Isolation measures: comparison of transmission curves")
        return self._save(fig, filename)

    def plot_spatial_frames(
        self,
        snapshots: Sequence[Mapping[str, object]],
        grid_size: int,
        frame_dir: Union[str, Path] = FRAME_DIR,
    ) -> List[Path]:
        """Save one PNG per snapshot named frame_%d.png (index starting at 0)."""
        paths: List[Path] = []
        for index, snap in enumerate(snapshots):
            fig, ax = plt.subplots(figsize=(6.5, 6.5))
            x = np.asarray(snap["x"])
            y = np.asarray(snap["y"])
            states = np.asarray(snap["state"])
            isolated = np.asarray(snap["isolated"], dtype=bool)
            for state, color in self.STATE_COLORS.items():
                mask = states == state
                ax.scatter(x[mask], y[mask], s=12, color=color, label=state)
            if isolated.any():
                ax.scatter(x[isolated], y[isolated], s=30, facecolors="none", edgecolors="k",
                           linewidths=0.8, label="isolated")
            ax.set_xlim(0, grid_size)
            ax.set_ylim(0, grid_size)
            ax.set_title(f"Spatial spread, day {snap['day']}")
            ax.set_xlabel("x")
            ax.set_ylabel("y")
            ax.legend(loc="upper right", fontsize=8)
            paths.append(self._save(fig, f"frame_{index}.png", directory=Path(frame_dir)))
        return paths

    def plot_spatial_timeseries(
        self,
        results: Mapping[str, Mapping[str, np.ndarray]],
        filename: str = "spatial_brownian_timeseries.png",
    ) -> Path:
        """Infectious counts for every isolation strategy and SEIR counts of the reference run."""
        fig, axes = plt.subplots(1, 2, figsize=(13, 5))
        for name, res in results.items():
            axes[0].plot(res["time"], res["I"], label=name)
        axes[0].set_xlabel("Time (days)")
        axes[0].set_ylabel("Infectious individuals")
        axes[0].set_title("Infectious count by isolation strategy")
        axes[0].grid(alpha=0.3)
        axes[0].legend()
        if results:
            reference: Optional[Mapping[str, np.ndarray]] = results.get("baseline")
            if reference is None:
                reference = next(iter(results.values()))
            for key, color in self.STATE_COLORS.items():
                axes[1].plot(reference["time"], reference[key], color=color, label=key)
            axes[1].plot(reference["time"], reference["isolated"], "k--", label="isolated")
            axes[1].set_title("State counts (reference strategy)")
            axes[1].set_xlabel("Time (days)")
            axes[1].set_ylabel("Individuals")
            axes[1].grid(alpha=0.3)
            axes[1].legend()
        return self._save(fig, filename)
