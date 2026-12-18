"""Command-line demonstration of the maze system."""

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def main():
    generator = MazeGenerator(seed=42)
    result = generator.generate("dfs", 21)
    if not result["success"]:
        print("Generation failed:", result["error"])
        return
    maze = result["maze_matrix"]
    print("Generated maze", maze.shape, "in", f"{result['generation_time']:.6f}s")

    validation = MazeValidator().validate(maze, result["start_point"], result["end_point"])
    print("Valid:", validation["valid"], validation["error_message"])

    finder = PathFinder()
    for algo in ("dfs", "bfs", "astar"):
        res = finder.solve(algo, maze, result["start_point"], result["end_point"])
        print(f"{algo}: found={res['found_solution']} explored={res['explored_nodes_count']} "
              f"length={res['path_length']} time={res['search_time']:.6f}s")

    manager = DataManager()
    saved = manager.save_maze(maze, "data/mazes/demo_maze",
                              metadata={"algorithm": result["algorithm"]})
    print("Saved:", saved["success"], saved["error"] or saved["path"])
    if saved["success"]:
        loaded = manager.load_maze(saved["path"])
        print("Loaded:", loaded["load_status"], loaded["error"])

    analyzer = PerformanceAnalyzer()
    comparison = analyzer.compare_algorithms(
        maze, result["start_point"], result["end_point"], ["dfs", "bfs", "astar"], 3)
    if comparison["success"]:
        print(comparison["report"])
    complexity = analyzer.evaluate_complexity(maze)
    print("Complexity:", complexity.get("complexity_score"), complexity.get("difficulty"))


if __name__ == "__main__":
    main()
