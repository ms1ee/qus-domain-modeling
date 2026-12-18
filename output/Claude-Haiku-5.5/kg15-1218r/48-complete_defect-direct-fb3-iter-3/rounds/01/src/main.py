"""Example entry point demonstrating generation, solving and analysis."""

from maze_generator import MazeGenerator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def main():
    generator = MazeGenerator(seed=42)
    result = generator.generate("prim", 21)
    maze = result["maze_matrix"]
    print(f"Generated {result['shape']} maze in {result['generation_time']:.6f}s, valid={result['valid']}")

    finder = PathFinder()
    for algorithm in ("dfs", "bfs", "astar"):
        solved = finder.solve(algorithm, maze, result["start_point"], result["end_point"])
        print(f"{algorithm}: found={solved['found_solution']} "
              f"explored={solved['explored_nodes_count']} length={solved['path_length']} "
              f"error={solved['error']}")

    analyzer = PerformanceAnalyzer()
    report = analyzer.compare_algorithms(maze, result["start_point"], result["end_point"],
                                         ["dfs", "bfs", "astar"], 3)
    for recommendation in report["recommendations"]:
        print("-", recommendation)
    complexity = analyzer.evaluate_complexity(maze, result["start_point"], result["end_point"])
    print("complexity:", complexity["complexity_score"], complexity["difficulty_level"])

    saved = DataManager().save_maze(maze, "outputs/example_maze.npy", {"algorithm": "prim"})
    print(saved["message"])


if __name__ == "__main__":
    main()
