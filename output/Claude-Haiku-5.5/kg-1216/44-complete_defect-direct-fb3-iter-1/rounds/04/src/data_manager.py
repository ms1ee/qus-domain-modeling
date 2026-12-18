"""Data integrity checks and data update operations on the subway data dictionary."""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from data_loader import DataLoadError, validate_data_structure

# Main lines that must be represented in the dataset (coverage check).
EXPECTED_MAIN_LINES = (
    "Line 1",
    "Line 2",
    "Line 4",
    "Line 5",
    "Line 6",
    "Line 8",
    "Line 10",
    "Line 13",
    "Line 14",
    "Line 15",
    "Changping Line",
    "Yizhuang Line",
    "Fangshan Line",
    "Airport Line",
)

# Distances above this many meters between adjacent stations are suspicious.
MAX_REASONABLE_DISTANCE_M = 10000


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _components(nodes: Set[str], edges: Sequence[Tuple[str, str]]) -> int:
    """Count connected components of an undirected graph given by node set and edges."""
    adjacency: Dict[str, List[str]] = {node: [] for node in nodes}
    for a, b in edges:
        adjacency.setdefault(a, []).append(b)
        adjacency.setdefault(b, []).append(a)
    seen: Set[str] = set()
    count = 0
    for start in adjacency:
        if start in seen:
            continue
        count += 1
        queue = deque([start])
        seen.add(start)
        while queue:
            current = queue.popleft()
            for nxt in adjacency[current]:
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
    return count


def check_integrity(data: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Run the data integrity checks.

    Returns:
        (errors, warnings): two lists of human-readable messages.
    """
    errors: List[str] = []
    warnings: List[str] = []

    try:
        validate_data_structure(data)
    except DataLoadError as exc:
        errors.append(str(exc))
        return errors, warnings

    # ---- Station data -------------------------------------------------
    station_lines: Dict[str, List[str]] = {}
    for station in data["stations"]:
        name = station["name"]
        if name in station_lines:
            errors.append(f"Duplicate station name: {name!r}")
            continue
        station_lines[name] = list(station.get("lines", []))
        if not station_lines[name]:
            warnings.append(f"Station {name!r} has no line information")

    # ---- Coverage of main lines --------------------------------------
    covered_lines: Set[str] = set()
    for lines in station_lines.values():
        covered_lines.update(lines)
    for conn in data["connections"]:
        covered_lines.add(conn["line"])
    for line in EXPECTED_MAIN_LINES:
        if line not in covered_lines:
            warnings.append(f"Main line not covered by the dataset: {line!r}")

    # ---- Connection integrity and distance accuracy -------------------
    seen_pairs: Dict[Tuple[str, str, str], float] = {}
    all_edges: List[Tuple[str, str]] = []
    line_edges: Dict[str, List[Tuple[str, str]]] = {}
    line_nodes: Dict[str, Set[str]] = {}

    for index, conn in enumerate(data["connections"]):
        src, dst, line = conn["source"], conn["dest"], conn["line"]
        distance = conn["distance"]
        label = f"Connection #{index} ({src!r} - {dst!r}, line {line!r})"

        if src not in station_lines:
            errors.append(f"{label}: source station is not in station data")
        if dst not in station_lines:
            errors.append(f"{label}: destination station is not in station data")
        if src == dst:
            errors.append(f"{label}: source and destination are the same station")

        if not _is_number(distance) or distance <= 0:
            errors.append(f"{label}: distance must be a positive number, got {distance!r}")
        elif distance > MAX_REASONABLE_DISTANCE_M:
            warnings.append(f"{label}: distance {distance} m is unusually large")

        if src in station_lines and line not in station_lines[src]:
            warnings.append(f"{label}: line not listed for source station")
        if dst in station_lines and line not in station_lines[dst]:
            warnings.append(f"{label}: line not listed for destination station")

        key = (min(src, dst), max(src, dst), line)
        if key in seen_pairs:
            if seen_pairs[key] != distance:
                errors.append(
                    f"{label}: conflicting distances {seen_pairs[key]} and {distance} for the same segment"
                )
            else:
                warnings.append(f"{label}: duplicate connection")
        else:
            seen_pairs[key] = distance

        all_edges.append((src, dst))
        line_edges.setdefault(line, []).append((src, dst))
        line_nodes.setdefault(line, set()).update((src, dst))

    # Overall network connectivity.
    all_nodes = set(station_lines.keys())
    for conn in data["connections"]:
        all_nodes.update((conn["source"], conn["dest"]))
    if all_nodes:
        components = _components(all_nodes, all_edges)
        if components > 1:
            warnings.append(f"Network is not fully connected: {components} components found")

    # Per-line connectivity: each line should form a single contiguous route.
    for line, edges in line_edges.items():
        components = _components(line_nodes[line], edges)
        if components > 1:
            warnings.append(f"Line {line!r} is split into {components} disconnected sections")

    return errors, warnings


def _find_station(data: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
    for station in data["stations"]:
        if station["name"] == name:
            return station
    return None


def add_line(
    data: Dict[str, Any],
    line_name: str,
    station_names: Sequence[str],
    distances: Sequence[float],
) -> None:
    """Add a new line as an ordered station sequence with distances between neighbours.

    Unknown stations are created; known stations gain the new line.

    Raises:
        ValueError: on invalid input or if the line already exists.
    """
    validate_data_structure(data)
    if not isinstance(line_name, str) or not line_name.strip():
        raise ValueError("Line name must be a non-empty string")
    if any(conn["line"] == line_name for conn in data["connections"]):
        raise ValueError(f"Line {line_name!r} already exists")
    if len(station_names) < 2:
        raise ValueError("A line needs at least two stations")
    if len(set(station_names)) != len(station_names):
        raise ValueError("Station names on a line must be unique")
    if len(distances) != len(station_names) - 1:
        raise ValueError("Number of distances must equal number of stations minus one")
    for d in distances:
        if not _is_number(d) or d <= 0:
            raise ValueError(f"Invalid distance: {d!r}")

    for name in station_names:
        station = _find_station(data, name)
        if station is None:
            data["stations"].append({"name": name, "lines": [line_name]})
        elif line_name not in station.setdefault("lines", []):
            station["lines"].append(line_name)

    for i, distance in enumerate(distances):
        data["connections"].append(
            {
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": distance,
                "line": line_name,
            }
        )


def update_station(
    data: Dict[str, Any],
    name: str,
    new_name: Optional[str] = None,
    lines: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Modify a station's name and/or its lines.

    Renaming also updates every connection that references the station.

    Returns:
        The updated station dictionary.

    Raises:
        ValueError: if the station does not exist or the new name is taken.
    """
    validate_data_structure(data)
    station = _find_station(data, name)
    if station is None:
        raise ValueError(f"Station {name!r} does not exist")

    if new_name and new_name != name:
        if _find_station(data, new_name) is not None:
            raise ValueError(f"Station {new_name!r} already exists")
        station["name"] = new_name
        for conn in data["connections"]:
            if conn["source"] == name:
                conn["source"] = new_name
            if conn["dest"] == name:
                conn["dest"] = new_name

    if lines is not None:
        if not all(isinstance(x, str) for x in lines):
            raise ValueError("Lines must be a list of strings")
        station["lines"] = list(dict.fromkeys(lines))

    return station


def update_distance(
    data: Dict[str, Any],
    source: str,
    dest: str,
    distance: float,
    line: Optional[str] = None,
) -> int:
    """Update the distance of the connection(s) between two adjacent stations.

    Args:
        line: restrict the update to this line; None updates every matching connection.

    Returns:
        Number of connections updated.

    Raises:
        ValueError: if the distance is invalid or no matching connection exists.
    """
    validate_data_structure(data)
    if not _is_number(distance) or distance <= 0:
        raise ValueError(f"Invalid distance: {distance!r}")
    updated = 0
    for conn in data["connections"]:
        same_pair = {conn["source"], conn["dest"]} == {source, dest}
        if same_pair and (line is None or conn["line"] == line):
            conn["distance"] = distance
            updated += 1
    if updated == 0:
        raise ValueError(f"No connection found between {source!r} and {dest!r}")
    return updated
