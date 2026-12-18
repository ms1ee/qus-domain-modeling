"""Command-line demonstration of the maze generation and solving system."""

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.performance import PerformanceAnalyzer


def main():
    generator = MazeGenerator()
    finder = PathFinder()
    validator = MazeValidator()
    analyzer = PerformanceAnalyzer()

    generated = generator.generate("prim", 21, seed=7)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return

    maze = generated["maze_matrix"]
    start = generated["start_point"]
    end = generated["end_point"]
    print("Generated maze:")
    print(maze)

    check = validator.validate(maze, start, end)
    print(f"Validation: {check['message']} {check['error_message']}")

    for algorithm in PathFinder.supported_algorithms():
        result = finder.solve(algorithm, maze, start, end)
        print(
            f"{algorithm}: found={result['found_solution']} length={result['path_length']} "
            f"explored={result['explored_nodes_count']} time={result['search_time']:.6f}s"
        )

    comparison = analyzer.compare_algorithms(maze, start, end, iterations=2)
    print(comparison["report"])
    for rec in comparison["recommendations"]:
        print(f"- {rec}")

    complexity = analyzer.evaluate_complexity(maze)
    print(f"Complexity: {complexity['complexity_score']} ({complexity['difficulty_level']})")


if __name__ == "__main__":
    main()
