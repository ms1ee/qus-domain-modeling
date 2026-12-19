"""Command-line demo: generate a maze, solve it and print a comparison."""
from __future__ import annotations

import argparse

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.performance import PerformanceAnalyzer


def _render(matrix) -> str:
    lines = []
    for row in matrix:
        lines.append("".join("#" if cell else " " for cell in row))
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Maze generation and solving demo.")
    parser.add_argument("--algorithm", default="dfs", choices=["dfs", "prim"])
    parser.add_argument("--size", type=int, default=21)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    generator = MazeGenerator(seed=args.seed)
    generated = generator.generate(args.algorithm, args.size)
    if generated["error"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(_render(maze))
    print(f"Generated in {generated['generation_time']:.6f} s; start={start}, end={end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: {'passed' if validation['valid'] else validation['errors']}")

    solved = PathFinder().solve("bfs", maze, start, end)
    print(f"BFS path length: {solved['path_length']} (explored {solved['explored_nodes_count']})")

    report = PerformanceAnalyzer().compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 3)
    for key, value in report["path_lengths"].items():
        print(f"{key}: path_length={value}, explored={report['explored_node_counts'][key]}")
    for line in report["recommendations"]:
        print(f"- {line}")


if __name__ == "__main__":
    main()
