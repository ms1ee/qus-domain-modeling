"""Command-line demonstration of the maze generation and solving system."""

from maze_generator import MazeGenerator
from path_finder import PathFinder
from maze_validator import MazeValidator
from utils.performance import PerformanceAnalyzer


def main() -> None:
    generator = MazeGenerator(seed=42)
    gen = generator.generate("dfs", 21, [0, 0])
    if not gen["success"]:
        print("Generation failed:", gen["error"])
        return

    maze = gen["maze_matrix"]
    start, end = gen["start_point"], gen["end_point"]
    print(f"Generated {gen['shape'][0]}x{gen['shape'][1]} maze in {gen['generation_time']:.6f}s")
    print(f"Start: {start}  End: {end}")

    validation = MazeValidator().validate(maze, start, end)
    print("Validation:", validation["message"])

    finder = PathFinder()
    for algo in ("dfs", "bfs", "astar"):
        res = finder.solve(algo, maze, start, end)
        print(f"{algo:>5}: found={res['found_solution']} length={res['path_length']} "
              f"explored={res['explored_nodes_count']} time={res['search_time']:.6f}s")

    analyzer = PerformanceAnalyzer()
    comparison = analyzer.compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 3)
    if comparison["success"]:
        print(comparison["report"])
        for rec in comparison["recommendations"]:
            print("- " + rec)

    complexity = analyzer.evaluate_complexity(maze)
    if complexity["success"]:
        print(f"Complexity score: {complexity['complexity_score']} ({complexity['difficulty']})")


if __name__ == "__main__":
    main()
