"""Command-line demo: generate a maze, solve it, compare algorithms and assess complexity."""

import argparse

from config import WALL
from maze_generator import MazeGenerator
from path_finder import PathFinder
from utils.performance import PerformanceAnalyzer, format_comparison_report


def render_maze(maze, path=None):
    """Return an ASCII rendering: '#' wall, ' ' open, '*' solution path."""
    cells = {tuple(p) for p in path} if path else set()
    lines = []
    for row in range(maze.shape[0]):
        chars = []
        for col in range(maze.shape[1]):
            if (row, col) in cells:
                chars.append("*")
            elif int(maze[row, col]) == WALL:
                chars.append("#")
            else:
                chars.append(" ")
        lines.append("".join(chars))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Maze generation and solving demo.")
    parser.add_argument("--algorithm", default="dfs", help="generator: dfs or prim")
    parser.add_argument("--size", type=int, default=21, help="maze size (square)")
    parser.add_argument("--seed", type=int, default=None, help="random seed")
    parser.add_argument("--iterations", type=int, default=3, help="benchmark iterations")
    args = parser.parse_args(argv)

    generated = MazeGenerator().generate(args.algorithm, args.size, seed=args.seed)
    if not generated["success"]:
        print(f"Error: {generated['error']}")
        return 1

    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {args.algorithm} maze {generated['size']} in "
          f"{generated['generation_time']:.6f}s; start={start} end={end}")

    solution = PathFinder().solve("astar", maze, start, end)
    if not solution["found_solution"]:
        print(f"Solve failed: {solution['error']}")
    else:
        print(f"A* path length {solution['path_length']}, explored {solution['explored_nodes_count']}")
    print(render_maze(maze, solution["path"]))

    analyzer = PerformanceAnalyzer()
    report = analyzer.compare_algorithms(
        maze, start, end, ["dfs", "bfs", "astar"], args.iterations
    )
    print(format_comparison_report(report))

    complexity = analyzer.evaluate_complexity(maze, start, end)
    if complexity["success"]:
        print(
            f"Complexity: score={complexity['complexity_score']} "
            f"level={complexity['difficulty_level']} "
            f"path={complexity['path_length']} branches={complexity['branch_point_count']} "
            f"dead_ends={complexity['dead_end_count']}"
        )
    else:
        print(f"Complexity evaluation failed: {complexity['error']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
