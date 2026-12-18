"""Command-line demonstration of the maze generation and solving system."""

import os

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer


def main():
    generator = MazeGenerator()
    result = generator.generate("prim", 21, seed=7)
    if not result["success"]:
        print(f"Generation failed: {result['error']}")
        return
    maze = result["maze_matrix"]
    start = result["start_point"]
    end = result["end_point"]
    print(f"Generated {result['algorithm_name']} maze {maze.shape} in {result['generation_time']:.6f} s")
    print(f"Start: {start}  End: {end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} errors={validation['error_messages']}")

    finder = PathFinder()
    for algorithm in ("dfs", "bfs", "astar"):
        res = finder.solve(algorithm, maze, start, end)
        print(f"{algorithm.upper():>5}: found={res['found_solution']} "
              f"explored={res['explored_nodes_count']} length={res['path_length']} "
              f"time={res['search_time']:.6f} s")

    report = PerformanceAnalyzer(iterations=3).compare_algorithms(
        maze, start, end, ["dfs", "bfs", "astar"], 3)
    if report["success"]:
        print(report["report"])
        for recommendation in report["recommendations"]:
            print(f"- {recommendation}")

    complexity = ComplexityEvaluator().evaluate(maze, start, end)
    print(f"Complexity: score={complexity['complexity_score']} "
          f"level={complexity['difficulty_level']} branches={complexity['branch_points']} "
          f"dead_ends={complexity['dead_ends']}")

    manager = DataManager()
    saved = manager.save(maze, os.path.join("output", "demo_maze.npy"), {"algorithm": "prim"})
    if saved["saved"]:
        print(f"Saved maze to {saved['file_path']} ({saved['file_size']} bytes)")
        loaded = manager.load(saved["file_path"])
        print(f"Reloaded: loaded={loaded['loaded']} shape={loaded['maze_matrix'].shape}")
    else:
        print(f"Save failed: {saved['error_message']}")


if __name__ == "__main__":
    main()
