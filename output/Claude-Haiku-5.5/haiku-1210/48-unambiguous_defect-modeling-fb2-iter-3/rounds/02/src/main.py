"""Command-line demonstration of the maze generation and solving system."""

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.performance import PerformanceAnalyzer


def main():
    generator = MazeGenerator()
    generated = generator.generate("prim", 15, [0, 0], seed=42)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {maze.shape[0]}x{maze.shape[1]} maze in "
          f"{generated['generation_time']:.6f} s; start={start}, end={end}")

    report = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={report['valid']} errors={report['errors']}")

    finder = PathFinder()
    for algo in ("dfs", "bfs", "astar"):
        res = finder.solve(algo, maze, start, end)
        print(f"{algo}: found={res['found_solution']} length={res['path_length']} "
              f"explored={res['explored_nodes_count']} time={res['search_time']:.6f}s")

    analyzer = PerformanceAnalyzer(iterations=3)
    comparison = analyzer.compare_algorithms(maze, start, end)
    print(comparison["report"])
    for line in comparison["recommendations"]:
        print("- " + line)

    complexity = analyzer.evaluate_complexity(maze)
    print(f"Complexity: score={complexity['complexity_score']} "
          f"difficulty={complexity['difficulty_level']} "
          f"branches={complexity['branch_points']} dead_ends={complexity['dead_ends']}")

    reduced = generator.remove_walls(maze, 10, seed=7)
    print(f"Removed {generator.last_removed} walls; connectivity verified="
          f"{generator.connectivity_verified}")


if __name__ == "__main__":
    main()
