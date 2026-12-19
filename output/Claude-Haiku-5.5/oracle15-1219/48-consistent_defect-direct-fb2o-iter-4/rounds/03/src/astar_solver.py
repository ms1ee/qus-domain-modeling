"""Top-level entry point for the A* solver (re-exports algorithms.astar_solver)."""

from algorithms.astar_solver import astar_solve, manhattan_distance

__all__ = ["astar_solve", "manhattan_distance"]
