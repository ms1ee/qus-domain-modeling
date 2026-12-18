"""Command-line demonstration of maze generation, solving, validation and analysis."""

from maze_generator import MazeGenerator
from path_finder import PathFinder
from maze_validator import MazeValidator
from utils.performance import PerformanceAnalyzer


def main():
    generator = MazeGenerator()
    result = generator.generate("dfs", (21, 21), seed=7)
    if not result["success"]:
        print(f"Generation failed: {result['error']}")
        return

    maze = result["maze_matrix"]
    start = result["start_point"]
    end = result["end_point"]
    print(f"Generated {maze.shape} DFS maze in {result['generation_time']:.6f} s")
    print(f"Start: {start}  End: {end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} errors={validation['error_messages']}")

    finder = PathFinder()
    for algorithm in ("dfs", "bfs", "astar"):
        solved = finder.solve(algorithm, maze, start, end)
        if solved["error"]:
            print(f"{algorithm}: error: {solved['error']}")
            continue
        print(f"{algorithm.upper():>6}: found={solved['found_solution']} "
              f"length={solved['path_length']} explored={solved['explored_nodes_count']} "
              f"time={solved['search_time']:.6f}s")

    analyzer = PerformanceAnalyzer(iterations=3)
    report = analyzer.compare_algorithms(maze, start, end)
    if report["success"]:
        for recommendation in report["recommendations"]:
            print(f"- {recommendation}")

    complexity = analyzer.evaluate_complexity(maze)
    if complexity["success"]:
        print(f"Complexity score: {complexity['complexity_score']} "
              f"({complexity['difficulty_level']}), path length {complexity['path_length']}, "
              f"branch points {complexity['branch_point_count']}, "
              f"dead ends {complexity['dead_end_count']}")


if __name__ == "__main__":
    main()
