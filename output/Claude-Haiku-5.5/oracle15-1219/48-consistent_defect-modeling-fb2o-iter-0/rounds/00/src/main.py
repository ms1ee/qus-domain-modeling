"""Command-line demonstration of the maze generation and solving system."""

from __future__ import annotations

from config import Config
from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer


def main() -> None:
    config = Config()
    generator = MazeGenerator(seed=config.get("random_seed"))
    gen = generator.generate("dfs", 21, config.get("default_dfs_start"))
    if not gen["success"]:
        print(f"Generation failed: {gen['error']}")
        return
    maze = gen["maze_matrix"]
    start, end = gen["start_point"], gen["end_point"]
    print(f"Generated DFS maze {maze.shape} in {gen['generation_time']:.6f} s")
    print(f"Start {start}, end {end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} {validation['error_messages']}")

    finder = PathFinder()
    for algo in ("dfs", "bfs", "astar"):
        res = finder.solve(algo, maze, start, end)
        print(
            f"{algo:>5}: found={res['found_solution']} "
            f"nodes={res['explored_nodes_count']} length={res['path_length']}"
        )

    analyzer = PerformanceAnalyzer(iterations=config.get("default_iterations"))
    report = analyzer.compare_algorithms(maze, start, end)
    for rec in report.get("recommendations", []):
        print(f"- {rec}")

    complexity = ComplexityEvaluator().evaluate(maze)
    print(
        f"Complexity score {complexity['complexity_score']} "
        f"({complexity['difficulty_level']}), branches={complexity['branch_points']}, "
        f"dead ends={complexity['dead_ends']}"
    )

    walled = generator.remove_walls(maze, 10)
    print(f"After removing walls, open cells: {int((walled == 0).sum())}")

    saved = DataManager(".").save_maze(maze, "output/maze.json")
    print(f"Save status: {saved['success']} ({saved['file_size']} bytes)")


if __name__ == "__main__":
    main()
