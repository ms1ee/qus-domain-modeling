"""Command line demonstration of the maze system."""

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer


def main():
    generator = MazeGenerator(seed=42)
    result = generator.generate("dfs", 10, [0, 0])
    if not result["success"]:
        print(f"Generation failed: {result['error']}")
        return
    maze = result["maze_matrix"]
    start, end = result["start_point"], result["end_point"]
    print(f"Maze shape {maze.shape}, start {start}, end {end}, "
          f"time {result['generation_time']:.6f}s")

    validation = MazeValidator().validate(maze, start, end)
    print("Validation:", "passed" if validation["valid"] else validation["error_messages"])

    solved = PathFinder().solve("astar", maze, start, end)
    print(f"A* found={solved['found_solution']} length={solved['path_length']} "
          f"explored={solved['explored_nodes_count']}")

    comparison = PerformanceAnalyzer().compare_algorithms(maze, start, end, iterations=2)
    if comparison["success"]:
        print(comparison["report"])

    complexity = ComplexityEvaluator().evaluate(maze, start, end)
    if complexity["success"]:
        print(f"Complexity score {complexity['complexity_score']} "
              f"({complexity['difficulty_level']})")


if __name__ == "__main__":
    main()
