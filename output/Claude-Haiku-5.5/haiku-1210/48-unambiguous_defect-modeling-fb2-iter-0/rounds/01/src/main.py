"""Command-line demonstration of the maze generation, solving and analysis features."""

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def main():
    generator = MazeGenerator(seed=42)
    generated = generator.generate("prim", (21, 21), [0, 0])
    if generated["error"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {maze.shape} maze in {generated['generation_time']:.6f} s")
    print(f"Start {start}, end {end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: {validation['message']}")

    finder = PathFinder()
    for algorithm in ("dfs", "bfs", "astar"):
        result = finder.solve(algorithm, maze, start, end)
        print(f"{algorithm}: found={result['found_solution']} "
              f"explored={result['explored_nodes_count']} path_length={result['path_length']}")

    analyzer = PerformanceAnalyzer()
    report = analyzer.compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 3)
    if report["success"]:
        for line in report["recommendations"]:
            print(line)
    complexity = analyzer.evaluate_complexity(maze)
    if complexity["success"]:
        print(f"Complexity score {complexity['complexity_score']} ({complexity['difficulty_level']})")

    saved = DataManager().save_maze(maze, "output/demo_maze.npy", {"algorithm": "prim", "seed": 42})
    print("Saved:" if saved["saved"] else f"Save failed: {saved['error']}", saved.get("save_path") or "")


if __name__ == "__main__":
    main()
