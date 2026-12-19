"""Command-line demonstration of the maze generation and solving system."""

from config import SUPPORTED_GENERATORS
from maze_generator import MazeGenerator
from path_finder import PathFinder
from maze_validator import MazeValidator
from utils.performance import PerformanceAnalyzer
from utils.data_manager import DataManager


def main():
    """Generate a maze, validate it, solve it, and print a comparison."""
    generator = MazeGenerator(seed=42)
    generated = generator.generate("dfs", 21, start_point=[0, 0])
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return

    maze = generated["maze_matrix"]
    start = generated["start_point"]
    end = generated["end_point"]
    print(f"Generated {maze.shape} maze in {generated['generation_time']:.6f}s")
    print(f"Start: {start}  End: {end}")
    print(f"Supported generators: {list(SUPPORTED_GENERATORS)}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} error={validation['error']}")

    solved = PathFinder().solve("astar", maze, start, end)
    print(f"A* found={solved['found_solution']} length={solved['path_length']} "
          f"explored={solved['explored_nodes_count']}")

    comparison = PerformanceAnalyzer().compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 2)
    print(comparison["report"])
    for line in comparison["recommendations"]:
        print(" -", line)

    complexity = PerformanceAnalyzer().evaluate_complexity(maze)
    print(f"Complexity score={complexity['complexity_score']} "
          f"difficulty={complexity['difficulty_level']}")

    saved = DataManager().save_maze(maze, "outputs/demo_maze.npy", {"algorithm": "dfs"})
    print(f"Saved: {saved['success']} {saved['path'] or saved['error']}")


if __name__ == "__main__":
    main()
