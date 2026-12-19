"""Command-line demonstration of the maze generation and solving system."""

from __future__ import annotations

import os

from config import Config
from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer


def main() -> int:
    config = Config()
    generator = MazeGenerator(seed=config.get("random_seed"))
    finder = PathFinder()
    validator = MazeValidator()
    analyzer = PerformanceAnalyzer()
    evaluator = ComplexityEvaluator()
    manager = DataManager()
    output_dir = config.get("data_directory", "maze_output")

    for algorithm in ("dfs", "prim"):
        generated = generator.generate(algorithm, config.get("default_size", 10),
                                       config.get("default_start_point", [0, 0]))
        if not generated["success"]:
            print(f"Generation with {algorithm} failed: {generated['error']}")
            continue
        maze = generated["maze_matrix"]
        print(f"[{algorithm}] shape={maze.shape} start={generated['start_point']} "
              f"end={generated['end_point']} time={generated['generation_time']:.6f}s")

        validation = validator.validate(maze, generated["start_point"], generated["end_point"])
        print(f"  valid: {validation['valid']} {validation['error'] or ''}")

        result = finder.solve("astar", maze, generated["start_point"], generated["end_point"])
        print(f"  A* path_length={result['path_length']} explored={result['explored_nodes_count']}")

        complexity = evaluator.evaluate(maze)
        print(f"  complexity score={complexity['complexity_score']} "
              f"difficulty={complexity['difficulty_level']}")

        report = analyzer.compare_algorithms(
            maze, generated["start_point"], generated["end_point"],
            config.get("default_compare_algorithms", ["dfs", "bfs", "astar"]),
            config.get("default_iterations", 5),
        )
        if report["success"]:
            print(report["report"])
        else:
            print(f"  comparison failed: {report['error']}")

        saved = manager.save(maze, os.path.join(output_dir, f"{algorithm}_maze.npy"),
                             {"algorithm": algorithm, "start_point": generated["start_point"]})
        print(f"  save: {saved['path'] if saved['saved'] else saved['error']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
