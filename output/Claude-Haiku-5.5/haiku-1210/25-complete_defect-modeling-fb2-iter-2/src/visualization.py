"""Matplotlib figures for all models (PRD 2.1, 2.3, 2.4)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLOURS = {
    "S": "tab:blue",
    "E": "tab:orange",
    "I": "tab:red",
    "R": "tab:green",
}
STATE_LABELS = {
    "S": "Susceptible",
    "E": "Exposed",
    "I": "Infectious",
    "R": "Recovered",
}


@dataclass
class Frame:
    """A saved animation frame of the spatial model."""

    index: int
    path: Path


def _save(figure, path) -> Path:
    """Save a figure to disk, creating parent directories and closing it."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(file_path, dpi=110)
    plt.close(figure)
    return file_path


def plot_si_result(result: Mapping[str, np.ndarray], path) -> Path:
    """Time series of S and I for the SI model."""
    time = np.arange(len(result["S"]))
    figure, axis = plt.subplots(figsize=(8, 5))
    axis.plot(time, result["S"], label="Susceptible S")
    axis.plot(time, result["I"], label="Infectious I")
    axis.set(xlabel="Time (days)", ylabel="Population", title="SI model")
    axis.grid(alpha=0.3)
    axis.legend()
    return _save(figure, path)


def plot_sir_result(result: Mapping[str, np.ndarray], path) -> Path:
    """Phase diagram (S versus I) and time series for the SIR model."""
    time = np.arange(len(result["S"]))
    figure, (phase_axis, time_axis) = plt.subplots(1, 2, figsize=(12, 5))
    phase_axis.plot(result["S"], result["I"], color="tab:purple")
    phase_axis.set(xlabel="Susceptible S", ylabel="Infectious I", title="SIR phase diagram")
    phase_axis.grid(alpha=0.3)
    time_axis.plot(time, result["S"], label="S")
    time_axis.plot(time, result["I"], label="I")
    time_axis.plot(time, result["R"], label="R")
    time_axis.set(xlabel="Time (days)", ylabel="Population", title="SIR time series")
    time_axis.grid(alpha=0.3)
    time_axis.legend()
    return _save(figure, path)


def plot_seir_result(result: Mapping[str, np.ndarray], path) -> Path:
    """Multi-state time series for the SEIR model."""
    figure, axis = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        axis.plot(result["time"], result[key], label=label)
    axis.set(xlabel="Time (days)", ylabel="Population", title="SEIR model")
    axis.grid(alpha=0.3)
    axis.legend()
    return _save(figure, path)


def plot_isolation_comparison(baseline, isolated, path) -> Path:
    """Compare transmission curves without and with isolation measures.

    Args:
        baseline: IsolationSEIRModel after solve_ode() without isolation.
        isolated: IsolationSEIRModel after solve_ode() with isolation.
    """
    figure, axes = plt.subplots(2, 2, figsize=(12, 9))
    panels = [
        ("Infectious I", lambda m: m.I),
        ("Exposed E + isolated exposed Eq", lambda m: m.E + m.Eq),
        ("Hospitalised H", lambda m: m.H),
        ("Cumulative infected", lambda m: m.E + m.Eq + m.I + m.H + m.R),
    ]
    for axis, (title, getter) in zip(axes.ravel(), panels):
        axis.plot(baseline.time, getter(baseline), label="without isolation")
        axis.plot(isolated.time, getter(isolated), label="with isolation")
        axis.set(xlabel="Time (days)", ylabel="Persons", title=title)
        axis.grid(alpha=0.3)
        axis.legend()
    figure.suptitle("Effect of isolation measures (seven-state SEIR)")
    return _save(figure, path)


def plot_spatial_frame(individuals: Sequence[object], grid_size: float, day: int, path) -> Path:
    """Scatter plot of individual positions coloured by health state."""
    figure, axis = plt.subplots(figsize=(6, 6))
    for state, colour in STATE_COLOURS.items():
        points = [ind for ind in individuals if ind.state == state and not ind.is_isolated]
        if points:
            axis.scatter(
                [p.x for p in points],
                [p.y for p in points],
                s=8,
                c=colour,
                label=STATE_LABELS[state],
            )
    isolated = [ind for ind in individuals if ind.is_isolated]
    if isolated:
        axis.scatter(
            [p.x for p in isolated],
            [p.y for p in isolated],
            s=20,
            marker="x",
            c="black",
            label="Isolated",
        )
    axis.set_xlim(0, grid_size)
    axis.set_ylim(0, grid_size)
    axis.set_aspect("equal")
    axis.set_title(f"Spatial spread, day {day}")
    axis.legend(loc="upper right", fontsize=7)
    return _save(figure, path)


def plot_spatial_timeseries(results: Mapping[str, Mapping[str, np.ndarray]], path) -> Path:
    """Compare spatial simulation time series across isolation scenarios."""
    figure, (infect_axis, cumulative_axis) = plt.subplots(1, 2, figsize=(12, 5))
    for label, result in results.items():
        time = result["time"]
        infect_axis.plot(time, result["I"], label=label)
        population = float(result["S"][0] + result["E"][0] + result["I"][0] + result["R"][0])
        cumulative_axis.plot(time, population - result["S"], label=label)
    infect_axis.set(xlabel="Time (days)", ylabel="Infectious individuals", title="Infectious count")
    cumulative_axis.set(xlabel="Time (days)", ylabel="Individuals ever infected", title="Cumulative infections")
    for axis in (infect_axis, cumulative_axis):
        axis.grid(alpha=0.3)
        axis.legend()
    return _save(figure, path)


class SpatialFrameRecorder:
    """Callback that saves spatial snapshots as frame_<index>.png files."""

    def __init__(self, output_dir, grid_size: float, interval: int = 5) -> None:
        if interval < 1:
            raise ValueError(f"interval must be >= 1, got {interval}")
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.grid_size = grid_size
        self.interval = int(interval)
        self.frames: List[Frame] = []

    def __call__(self, day: int, individuals: Sequence[object]) -> None:
        """Save a frame when the day is a multiple of the interval."""
        if day % self.interval != 0:
            return
        index = len(self.frames)
        path = self.output_dir / f"frame_{index}.png"
        plot_spatial_frame(individuals, self.grid_size, day, path)
        self.frames.append(Frame(index=index, path=path))
