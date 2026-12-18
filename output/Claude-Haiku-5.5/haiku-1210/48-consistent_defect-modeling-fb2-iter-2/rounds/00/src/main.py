"""Command-line demonstration of maze generation, solving and analysis."""
from __future__ import annotations

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def run_demo(size: int = 21, algorithm: str = "prim") -> None:
    """Generate a maze, validate it, solve it and print a comparison."""
    generator = MazeGenerator(seed=42)
    generated = generator.generate(algorithm, size)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return
    matrix = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {algorithm} maze {matrix.shape} in {generated['generation_time']:.6f} s")
    print(f"Start {start}, end {end}")

    validation = MazeValidator().validate(matrix, start, end)
    print(f"Validation: valid={validation['valid']} errors={validation['error_messages']}")

    finder = PathFinder()
    for name in PathFinder.SUPPORTED:
        result = finder.solve(name, matrix, start, end)
        print(
            f"{name:>5}: found={result['found_solution']} "
            f"length={result['path_length']} explored={result['explored_nodes_count']}"
        )

    analyzer = PerformanceAnalyzer(iterations=3)
    report = analyzer.compare_algorithms(matrix, start, end)
    for recommendation in report["recommendations"]:
        print(f"- {recommendation}")

    complexity = analyzer.evaluate_complexity(matrix, start, end)
    print(
        f"Complexity score={complexity['complexity_score']} "
        f"difficulty={complexity['difficulty_level']} "
        f"branches={complexity['branch_points']} dead_ends={complexity['dead_ends']}"
    )

    manager = DataManager()
    saved = manager.save_maze(matrix, "output/maze_demo.json")
    print(f"Save: {saved['save_status']} ({saved['file_size']} bytes)")


if __name__ == "__main__":
    run_demo()
