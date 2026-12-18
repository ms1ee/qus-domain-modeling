"""Demonstration of the maze generation and solving system.

Run with:  python src/main.py
"""

from config import Configuration
from maze_generator import MazeGenerator, remove_walls
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.performance import PerformanceAnalyzer


def main():
    config = Configuration()
    config.load()
    size = config.default_size
    start = config.default_start_point

    generator = MazeGenerator()
    generated = generator.generate(config.values["default_algorithm"], size, start, seed=42)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {maze.shape[0]}x{maze.shape[1]} maze with "
          f"{generated['algorithm']} in {generated['generation_time']:.6f} s")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} {validation['error_messages']}")

    finder = PathFinder()
    for name in finder.supported_algorithms():
        res = finder.solve(name, maze, start, end)
        print(f"{name:>6}: found={res['found_solution']} explored={res['explored_nodes_count']} "
              f"length={res['path_length']} time={res['search_time']:.6f}s")

    try:
        opened = remove_walls(maze, 5, seed=7)
        print(f"Removed 5 walls; walls before={int((maze == 1).sum())} after={int((opened == 1).sum())}")
    except ValueError as exc:
        print(f"Wall removal skipped: {exc}")

    analyzer = PerformanceAnalyzer(iterations=config.values["performance_iterations"])
    comparison = analyzer.compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], None)
    if comparison["success"]:
        print(comparison["report"])
        for rec in comparison["recommendations"]:
            print(f" - {rec}")
    else:
        print(f"Comparison failed: {comparison['error']}")

    complexity = analyzer.evaluate_complexity(maze, start, end)
    if complexity["success"]:
        print(f"Complexity score={complexity['complexity_score']} "
              f"level={complexity['difficulty_level']} path={complexity['path_length']} "
              f"branches={complexity['branch_point_count']} "
              f"dead_ends={complexity['dead_end_count']}")
    else:
        print(f"Complexity evaluation failed: {complexity['error']}")


if __name__ == "__main__":
    main()
