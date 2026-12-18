"""Command-line demonstration of the maze generation and solving system.

Run with: python src/main.py
"""

import os

from config import DEFAULT_CONFIG
from maze_generator import MazeGenerator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def main():
    size = DEFAULT_CONFIG["default_maze_size"]
    generator = MazeGenerator(seed=DEFAULT_CONFIG["random_seed"])
    finder = PathFinder()
    analyzer = PerformanceAnalyzer()
    manager = DataManager()

    gen = generator.generate("prim", size)
    if not gen["success"]:
        print(f"Generation failed: {gen['error']}")
        return
    maze = gen["maze_matrix"]
    start, end = gen["start_point"], gen["end_point"]
    print(f"Generated {gen['shape'][0]}x{gen['shape'][1]} maze with PRIM "
          f"in {gen['generation_time'] * 1000:.3f} ms")

    for alg in ("dfs", "bfs", "astar"):
        res = finder.solve(alg, maze, start, end)
        if res["success"]:
            print(f"{alg:>5}: found={res['found_solution']} "
                  f"explored={res['explored_nodes_count']} "
                  f"length={res['path_length']}")
        else:
            print(f"{alg:>5}: error: {res['error']}")

    comparison = analyzer.compare_algorithms(maze, start, end,
                                             ["dfs", "bfs", "astar"],
                                             DEFAULT_CONFIG["default_iterations"])
    if comparison["success"]:
        print(comparison["report"])
        for rec in comparison["recommendations"]:
            print(" - " + rec)

    complexity = analyzer.evaluate_complexity(maze)
    if complexity["success"]:
        print(f"Complexity score: {complexity['complexity_score']} "
              f"({complexity['difficulty_level']})")

    save_dir = DEFAULT_CONFIG["default_save_directory"]
    saved = manager.save_maze(maze, os.path.join(save_dir, "demo_maze.npy"),
                              {"generator": "prim", "start_point": start,
                               "end_point": end})
    if saved["success"]:
        loaded = manager.load_maze(saved["path"])
        print(f"Saved to {saved['path']}; reload status: {loaded['message'] or loaded['error']}")
    else:
        print(f"Save failed: {saved['error']}")


if __name__ == "__main__":
    main()
