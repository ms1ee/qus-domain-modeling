"""Command-line demonstration of maze generation, solving and analysis."""

from maze_generator import MazeGenerator
from path_finder import PathFinder
from maze_validator import MazeValidator
from utils.performance import PerformanceAnalyzer
from utils.data_manager import DataManager


def main():
    generator = MazeGenerator()
    result = generator.generate("prim", (21, 21), [0, 0], seed=42)
    if not result["success"]:
        print(f"Generation failed: {result['error']}")
        return

    maze = result["maze_matrix"]
    start, end = result["start_point"], result["end_point"]
    print(f"Generated {maze.shape} maze in {result['generation_time']:.6f} s")
    print(f"Start {start}, end {end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} errors={validation['errors']}")

    finder = PathFinder()
    for algo in ("dfs", "bfs", "astar"):
        solved = finder.solve(algo, maze, start, end)
        print(f"{algo}: found={solved['found_solution']} "
              f"length={solved['path_length']} explored={solved['explored_nodes_count']}")

    analyzer = PerformanceAnalyzer()
    comparison = analyzer.compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 2)
    if comparison["success"]:
        print(comparison["report"])
        for rec in comparison["recommendations"]:
            print(" -", rec)

    complexity = analyzer.evaluate_complexity(maze)
    if complexity["success"]:
        print(f"Complexity score {complexity['complexity_score']} "
              f"({complexity['difficulty_level']})")

    saved = DataManager().save_maze(maze, "output/demo_maze", {"algorithm": "prim"})
    print(f"Saved: {saved['path'] if saved['success'] else saved['error']}")


if __name__ == "__main__":
    main()
