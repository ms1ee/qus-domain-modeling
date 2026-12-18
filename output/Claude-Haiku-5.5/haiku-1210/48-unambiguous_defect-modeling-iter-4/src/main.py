"""Command-line demonstration of the maze generation and solving system."""

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.performance import PerformanceAnalyzer


def main():
    """Generate a maze, validate it, solve it and print a comparison."""
    generator = MazeGenerator(seed=42)
    generated = generator.generate("prim", 21)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start = generated["start_point"]
    end = generated["end_point"]
    print(f"Generated {generated['algorithm']} maze {maze.shape} "
          f"in {generated['generation_time']:.6f}s")

    print("Validation:", MazeValidator().validate(maze, start, end)["message"])

    finder = PathFinder()
    for name in ("dfs", "bfs", "astar"):
        res = finder.solve(name, maze, start, end)
        print(f"{name:>5}: found={res['found_solution']} length={res['path_length']} "
              f"explored={res['explored_nodes_count']} time={res['search_time']:.6f}s")

    analyzer = PerformanceAnalyzer()
    report = analyzer.compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 3)
    if report["success"]:
        print("Recommended:", report["recommended_algorithm"])
        for line in report["recommendations"]:
            print(" -", line)
    complexity = analyzer.assess_complexity(maze)
    if complexity["success"]:
        print(f"Complexity score={complexity['complexity_score']} "
              f"difficulty={complexity['difficulty_level']} "
              f"branches={complexity['branch_points']} dead_ends={complexity['dead_ends']}")


if __name__ == "__main__":
    main()
