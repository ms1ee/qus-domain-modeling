"""Command-line demonstration of the maze generation and solving system."""

import os
import tempfile

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def render(maze, path=None):
    """Return an ASCII rendering of a maze, optionally overlaying a path."""
    marks = {tuple(p) for p in (path or [])}
    lines = []
    for r in range(maze.shape[0]):
        row = []
        for c in range(maze.shape[1]):
            if (r, c) in marks:
                row.append("*")
            else:
                row.append("#" if maze[r, c] == 1 else " ")
        lines.append("".join(row))
    return "\n".join(lines)


def main():
    generator = MazeGenerator()
    result = generator.generate("prim", (15, 25), seed=42)
    if not result["success"]:
        print(f"Generation failed: {result['error']}")
        return 1
    maze = result["maze_matrix"]
    start, end = result["start_point"], result["end_point"]
    print(f"Generated PRIM maze {maze.shape} in {result['generation_time']:.6f}s")
    print(f"start={start} end={end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} {validation['error_message']}")

    finder = PathFinder()
    solved = finder.solve("astar", maze, start, end)
    if solved["error"]:
        print(f"Solve failed: {solved['error']}")
        return 1
    print(render(maze, solved["path"]))
    print(f"A* path length={solved['path_length']} explored={solved['explored_nodes_count']}")

    harder = generator.remove_walls(maze, 8, seed=7)
    print(f"Removed {generator.last_removed_count} walls; validation: "
          f"{MazeValidator().validate(harder, start, end)['valid']}")

    analyzer = PerformanceAnalyzer()
    comparison = analyzer.compare_algorithms(harder, start, end, ["dfs", "bfs", "astar"], iterations=3)
    if comparison["success"]:
        print(comparison["report"])
    else:
        print(f"Comparison failed: {comparison['error']}")

    complexity = analyzer.evaluate_complexity(harder, start, end)
    if complexity["success"]:
        print(f"Complexity score={complexity['complexity_score']} difficulty={complexity['difficulty']}")

    manager = DataManager()
    save_path = os.path.join(tempfile.gettempdir(), "maze_demo.npy")
    saved = manager.save_maze(harder, save_path, {"algorithm": "prim", "seed": 42})
    if saved["success"]:
        loaded = manager.load_maze(saved["path"])
        print(f"Loaded maze success={loaded['success']} metadata keys={sorted(loaded['metadata'])}")
    else:
        print(f"Save failed: {saved['error']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
