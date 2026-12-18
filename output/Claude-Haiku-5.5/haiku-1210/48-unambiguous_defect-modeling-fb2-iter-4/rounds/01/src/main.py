"""Example entry point demonstrating the maze system end to end."""
from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def main() -> None:
    """Generate, validate, solve, save and analyse a sample maze."""
    generator = MazeGenerator(seed=42)
    generated = generator.generate("dfs", 10, [0, 0])
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {maze.shape} maze in {generated['generation_time']:.6f}s; "
          f"start={start} end={end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} errors={validation['error_messages']}")

    finder = PathFinder()
    for algo in ("dfs", "bfs", "astar"):
        res = finder.solve(algo, maze, start, end)
        print(f"{algo}: found={res['found_solution']} length={res['path_length']} "
              f"explored={res['explored_nodes_count']} error={res['error']}")

    saved = DataManager().save(maze, "output/sample_maze.npy", {"algorithm": "dfs"})
    print(f"Save: success={saved['success']} error={saved['error']}")

    analyzer = PerformanceAnalyzer()
    report = analyzer.compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 3)
    for line in report["recommendations"]:
        print(f"- {line}")

    complexity = analyzer.evaluate_complexity(maze, start, end)
    print(f"Complexity: score={complexity['complexity_score']} "
          f"difficulty={complexity['difficulty_level']}")


if __name__ == "__main__":
    main()
