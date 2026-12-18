"""Command-line entry point for the maze project."""

import argparse
import json
import sys

from config import (
    DEFAULT_ITERATIONS,
    DEFAULT_MAZE_SIZE,
    DEFAULT_START_POINT,
    GENERATION_ALGORITHMS,
    SOLVING_ALGORITHMS,
)
from maze_generator import MazeGenerator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def _print_json(obj) -> None:
    print(json.dumps(obj, indent=2, default=str))


def _load(path: str) -> dict:
    loaded = DataManager().load_maze(path)
    if not loaded["success"]:
        raise ValueError(loaded["error"])
    return loaded


def cmd_generate(args) -> int:
    gen = MazeGenerator(seed=args.seed)
    res = gen.generate(args.algorithm, args.size, start_point=args.start)
    if not res["success"]:
        print(f"error: {res['error']}", file=sys.stderr)
        return 1
    maze = res["maze_matrix"]
    if args.wall_count:
        maze = gen.remove_walls(maze, args.wall_count, seed=args.seed)
    summary = {
        "algorithm": res["algorithm"],
        "shape": list(maze.shape),
        "generation_time": res["generation_time"],
        "start_point": res["start_point"],
        "end_point": res["end_point"],
        "walls_removed": args.wall_count,
    }
    if args.output:
        saved = DataManager().save_maze(
            maze, args.output,
            metadata={"algorithm": res["algorithm"], "start_point": res["start_point"],
                      "end_point": res["end_point"]},
        )
        summary["save"] = saved
        if not saved["success"]:
            print(f"error: {saved['error']}", file=sys.stderr)
            return 1
    _print_json(summary)
    return 0


def cmd_solve(args) -> int:
    loaded = _load(args.maze)
    end = args.end if args.end is not None else loaded["metadata"].get("end_point")
    if end is None:
        raise ValueError("--end is required when the maze file has no end_point metadata")
    res = PathFinder().solve(args.algorithm, loaded["maze_matrix"], args.start, end)
    _print_json(res)
    return 0 if res["error"] is None else 1


def cmd_compare(args) -> int:
    loaded = _load(args.maze)
    end = args.end if args.end is not None else loaded["metadata"].get("end_point")
    if end is None:
        raise ValueError("--end is required when the maze file has no end_point metadata")
    report = PerformanceAnalyzer(iterations=args.iterations).compare_algorithms(
        loaded["maze_matrix"], args.start, end
    )
    _print_json(report)
    return 0 if report["success"] else 1


def cmd_validate(args) -> int:
    loaded = DataManager().load_maze(args.maze)
    if not loaded["success"]:
        print(f"error: {loaded['error']}", file=sys.stderr)
        return 1
    _print_json(loaded["validation"])
    return 0 if loaded["validation"]["valid"] else 2


def cmd_complexity(args) -> int:
    loaded = _load(args.maze)
    res = PerformanceAnalyzer().evaluate_complexity(loaded["maze_matrix"])
    _print_json(res)
    return 0 if res["success"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="maze", description="Maze generation, solving and analysis.")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="generate a maze")
    gen.add_argument("--algorithm", default="dfs", choices=GENERATION_ALGORITHMS)
    gen.add_argument("--size", type=int, default=DEFAULT_MAZE_SIZE)
    gen.add_argument("--start", type=int, nargs=2, default=list(DEFAULT_START_POINT),
                     metavar=("ROW", "COL"))
    gen.add_argument("--seed", type=int, default=None)
    gen.add_argument("--wall-count", type=int, default=0)
    gen.add_argument("--output", default=None, help="path of the .npy file to write")
    gen.set_defaults(handler=cmd_generate)

    solve = sub.add_parser("solve", help="solve a saved maze")
    solve.add_argument("--maze", required=True)
    solve.add_argument("--algorithm", default="astar", choices=SOLVING_ALGORITHMS)
    solve.add_argument("--start", type=int, nargs=2, default=list(DEFAULT_START_POINT),
                       metavar=("ROW", "COL"))
    solve.add_argument("--end", type=int, nargs=2, default=None, metavar=("ROW", "COL"))
    solve.set_defaults(handler=cmd_solve)

    compare = sub.add_parser("compare", help="compare all pathfinding algorithms")
    compare.add_argument("--maze", required=True)
    compare.add_argument("--start", type=int, nargs=2, default=list(DEFAULT_START_POINT),
                         metavar=("ROW", "COL"))
    compare.add_argument("--end", type=int, nargs=2, default=None, metavar=("ROW", "COL"))
    compare.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS)
    compare.set_defaults(handler=cmd_compare)

    validate = sub.add_parser("validate", help="validate a saved maze")
    validate.add_argument("--maze", required=True)
    validate.set_defaults(handler=cmd_validate)

    complexity = sub.add_parser("complexity", help="evaluate maze complexity")
    complexity.add_argument("--maze", required=True)
    complexity.set_defaults(handler=cmd_complexity)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
