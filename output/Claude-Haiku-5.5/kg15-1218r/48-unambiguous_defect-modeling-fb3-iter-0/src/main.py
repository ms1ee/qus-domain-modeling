"""Command-line demonstration of the maze generation and solving system."""

from config import Config
from maze_generator import MazeGenerator
from path_finder import PathFinder
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer


def run_demo(size=15, seed=42):
    """Generate a maze with each algorithm, solve it and print the results."""
    config = Config({"random_seed": seed})
    generator = MazeGenerator(config=config)
    finder = PathFinder()
    analyzer = PerformanceAnalyzer(iterations=2)
    evaluator = ComplexityEvaluator()

    for algorithm in ("dfs", "prim"):
        generated = generator.generate(algorithm, size)
        if not generated["success"]:
            print(f"[{algorithm}] generation failed: {generated['error']}")
            continue
        maze = generated["maze_matrix"]
        start, end = generated["start_point"], generated["end_point"]
        print(f"[{algorithm}] maze shape {maze.shape}, start {start}, end {end}, "
              f"time {generated['generation_time']:.6f} s")

        report = evaluator.evaluate(maze, start, end)
        print(f"[{algorithm}] complexity {report['complexity_score']} "
              f"({report['difficulty_level']})")

        comparison = analyzer.compare_algorithms(
            maze, start, end, ["dfs", "bfs", "astar"], 2
        )
        if comparison["success"]:
            print(comparison["report"])
            for line in comparison["recommendations"]:
                print("  -", line)
        else:
            print(f"[{algorithm}] comparison failed: {comparison['error']}")

        solved = finder.solve("astar", maze, start, end)
        print(f"[{algorithm}] A* path length {solved['path_length']}, "
              f"explored {solved['explored_nodes_count']}")

        reduced = generator.remove_walls(maze, 10)
        print(f"[{algorithm}] walls before {int(maze.sum())}, after {int(reduced.sum())}")


if __name__ == "__main__":
    run_demo()
