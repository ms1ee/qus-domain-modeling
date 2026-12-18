"""Shared helpers for the pathfinding algorithms."""

from maze_validator import normalize_maze, validate_open_point


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs.

    Returns:
        (grid, start, end, error): grid is a nested list, start/end are
        (row, col) tuples. On failure grid/start/end are None and error is a string.
    """
    try:
        maze = normalize_maze(maze_matrix)
        start = validate_open_point(maze, start_point, "start_point")
        end = validate_open_point(maze, end_point, "end_point")
    except (TypeError, ValueError) as exc:
        return None, None, None, str(exc)
    return maze.tolist(), start, end, None


def reconstruct_path(parents, end):
    """Rebuild the start->end path from a parent dictionary (start maps to None)."""
    path = [end]
    node = end
    while parents[node] is not None:
        node = parents[node]
        path.append(node)
    path.reverse()
    return path


def make_result(found, path, explored, elapsed, error=None):
    """Build the standard solver result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path] if found and path else []
    path_length = len(path_list) - 1 if path_list else 0
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": int(path_length),
        "search_time": float(elapsed),
        "error": error,
    }
