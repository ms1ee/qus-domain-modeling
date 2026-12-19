"""Data management: graph construction, station name resolution,
integrity checks and data update operations.

Update functions operate on the raw dataset dictionary (as loaded from
``subway_data.json``); call :func:`build_graph` afterwards to refresh the graph.
"""

import difflib
from typing import Any, Dict, List, Optional, Set, Tuple

from models import Edge, Graph

MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

REPRESENTATIVE_STATIONS: Dict[str, List[str]] = {
    "Line 1": ["Pingguoyuan", "Sihui East"],
    "Line 2": ["Xizhimen", "Qianmen"],
    "Line 5": ["Songjiazhuang"],
    "Line 10": ["Yonghegong Lama Temple"],
}

MAX_ADJACENT_DISTANCE_M = 6000


def _normalize_key(name: str) -> str:
    """Lowercase a name and keep only letters and digits for fuzzy comparison."""
    return "".join(ch for ch in name.lower() if ch.isalnum())


def resolve_station_name(query: str, station_names: List[str]) -> Tuple[str, bool]:
    """Map a user-entered station name to an official station name.

    Exact matches are returned as-is. Otherwise a case- and punctuation-insensitive
    match is tried, and finally the most similar official name is used, so
    unknown names are always matched to the nearest station.

    Args:
        query: The name entered by the user.
        station_names: Official station names.

    Returns:
        ``(official_name, exact)`` where ``exact`` tells whether the query was
        identical to the official name.

    Raises:
        ValueError: If no station names are available.
    """
    if not station_names:
        raise ValueError("no station names available")
    if query in station_names:
        return query, True

    key_map: Dict[str, str] = {}
    for name in station_names:
        key_map.setdefault(_normalize_key(name), name)
    key = _normalize_key(query)
    if key in key_map:
        return key_map[key], False

    best_name = station_names[0]
    best_score = -1.0
    for name in station_names:
        score = difflib.SequenceMatcher(None, key, _normalize_key(name)).ratio()
        if score > best_score:
            best_name, best_score = name, score
    return best_name, False


def build_graph(data: Dict[str, Any]) -> Graph:
    """Build the weighted subway graph from the dataset.

    Every connection is usable in both directions: the reverse edge is added
    automatically unless the dataset already lists it (same endpoints and line).
    Station numbers are assigned in order of first appearance. Connections
    referencing stations not listed in ``stations`` add those stations too.

    Args:
        data: Dataset with ``stations`` and ``connections`` lists.

    Returns:
        The populated :class:`Graph`.

    Raises:
        KeyError, TypeError, ValueError: If entries are malformed.
    """
    station_lines: Dict[str, List[str]] = {}
    order: List[str] = []

    def ensure(name: str, lines: List[str]) -> None:
        if name not in station_lines:
            station_lines[name] = []
            order.append(name)
        for line in lines:
            if line not in station_lines[name]:
                station_lines[name].append(line)

    for station in data["stations"]:
        ensure(station["name"], list(station.get("lines", [])))
    for conn in data["connections"]:
        ensure(conn["source"], [conn["line"]])
        ensure(conn["dest"], [conn["line"]])

    graph = Graph()
    for number, name in enumerate(order):
        graph.register_station(name, number)
        graph.set_station_lines(name, station_lines[name])

    added: Set[Tuple[str, str, str]] = set()
    for conn in data["connections"]:
        src, dst, line = conn["source"], conn["dest"], conn["line"]
        for start, end in ((src, dst), (dst, src)):
            key = (start, end, line)
            if key in added:
                continue
            added.add(key)
            graph.add_edge(
                Edge(
                    graph.station_to_number[start],
                    graph.station_to_number[end],
                    conn["distance"],
                    line,
                )
            )
    return graph


def check_data(data: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Run data integrity checks.

    Checks performed:
        * coverage of main lines and representative stations (warnings)
        * station name uniqueness and validity (errors)
        * connection endpoints exist, are distinct, and carry valid distances (errors)
        * line consistency, duplicate connections, reverse connections,
          isolated stations and suspicious distances (warnings)

    Returns:
        ``(errors, warnings)`` as lists of human-readable messages.
    """
    errors: List[str] = []
    warnings: List[str] = []

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        errors.append("'stations' must be a list")
        stations = []
    if not isinstance(connections, list):
        errors.append("'connections' must be a list")
        connections = []

    station_lines: Dict[str, Set[str]] = {}
    for index, station in enumerate(stations):
        name = station.get("name") if isinstance(station, dict) else None
        if not isinstance(name, str) or not name.strip():
            errors.append(f"station #{index} has no valid name")
            continue
        if name in station_lines:
            errors.append(f"duplicate station name {name!r}")
        lines = station.get("lines", []) if isinstance(station, dict) else []
        if not isinstance(lines, list):
            errors.append(f"station {name!r}: 'lines' must be a list")
            lines = []
        station_lines.setdefault(name, set()).update(str(line) for line in lines)

    served_lines: Set[str] = set()
    for lines in station_lines.values():
        served_lines |= lines
    for line in MAIN_LINES:
        if line not in served_lines:
            warnings.append(f"main line {line!r} has no stations in the data")
    for line, representatives in REPRESENTATIVE_STATIONS.items():
        for rep in representatives:
            if rep not in station_lines:
                warnings.append(f"representative station {rep!r} of {line!r} is missing")

    pairs: Set[Tuple[str, str, str]] = set()
    connected: Set[str] = set()
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            errors.append(f"connection #{index} is not an object")
            continue
        src = conn.get("source")
        dst = conn.get("dest")
        line = conn.get("line")
        distance = conn.get("distance")
        label = f"connection #{index} ({src} -> {dst}, {line})"

        if not isinstance(src, str) or not isinstance(dst, str) or not isinstance(line, str):
            errors.append(f"{label}: source, dest and line must be strings")
            continue
        for name in (src, dst):
            if name not in station_lines:
                errors.append(f"{label}: station {name!r} is not defined")
        if src == dst:
            errors.append(f"{label}: source and destination are the same station")

        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            errors.append(f"{label}: distance must be a number of meters")
        elif distance <= 0:
            errors.append(f"{label}: distance must be positive")
        elif distance > MAX_ADJACENT_DISTANCE_M:
            warnings.append(f"{label}: distance {distance} m is unusually large for adjacent stations")

        if line not in station_lines.get(src, set()) or line not in station_lines.get(dst, set()):
            warnings.append(f"{label}: line is not served by both endpoints")

        key = (src, dst, line)
        if key in pairs:
            warnings.append(f"{label}: duplicate connection")
        pairs.add(key)
        if src in station_lines:
            connected.add(src)
        if dst in station_lines:
            connected.add(dst)

    for src, dst, line in sorted(pairs):
        if (dst, src, line) not in pairs:
            warnings.append(f"no reverse connection {dst} -> {src} on {line} (added automatically)")

    for name in sorted(station_lines):
        if name not in connected:
            warnings.append(f"station {name!r} has no connections")

    return errors, warnings


def add_line(
    data: Dict[str, Any],
    line_name: str,
    station_names: List[str],
    distances: List[float],
) -> None:
    """Add a new line with its ordered stations and bidirectional connections.

    Args:
        data: The dataset to modify in place.
        line_name: Name of the new line.
        station_names: Ordered station names of the line (at least two).
        distances: Distances in meters between consecutive stations.

    Raises:
        ValueError: On duplicate line, too few stations, or invalid distances.
    """
    if any(line_name in station.get("lines", []) for station in data["stations"]) or any(
        conn["line"] == line_name for conn in data["connections"]
    ):
        raise ValueError(f"line {line_name!r} already exists")
    if len(station_names) < 2:
        raise ValueError("a line needs at least two stations")
    if len(distances) != len(station_names) - 1:
        raise ValueError("one distance is required for each pair of consecutive stations")
    if any(d <= 0 for d in distances):
        raise ValueError("distances must be positive")

    station_map = {station["name"]: station for station in data["stations"]}
    for name in station_names:
        if name in station_map:
            if line_name not in station_map[name].setdefault("lines", []):
                station_map[name]["lines"].append(line_name)
        else:
            new_station = {"name": name, "lines": [line_name]}
            data["stations"].append(new_station)
            station_map[name] = new_station

    for first, second, distance in zip(station_names, station_names[1:], distances):
        data["connections"].append(
            {"source": first, "dest": second, "distance": int(distance), "line": line_name}
        )
        data["connections"].append(
            {"source": second, "dest": first, "distance": int(distance), "line": line_name}
        )


def modify_station(
    data: Dict[str, Any],
    station_name: str,
    new_name: Optional[str] = None,
    lines: Optional[List[str]] = None,
) -> None:
    """Rename a station and/or replace its list of lines.

    Raises:
        KeyError: If the station does not exist.
        ValueError: If the new name is already used.
    """
    station = next((s for s in data["stations"] if s["name"] == station_name), None)
    if station is None:
        raise KeyError(f"station {station_name!r} does not exist")
    if new_name and new_name != station_name:
        if any(s["name"] == new_name for s in data["stations"]):
            raise ValueError(f"station {new_name!r} already exists")
        station["name"] = new_name
        for conn in data["connections"]:
            if conn["source"] == station_name:
                conn["source"] = new_name
            if conn["dest"] == station_name:
                conn["dest"] = new_name
    if lines is not None:
        station["lines"] = list(lines)


def update_distance(
    data: Dict[str, Any],
    source: str,
    dest: str,
    distance: float,
    line: Optional[str] = None,
    both_directions: bool = True,
) -> int:
    """Update the distance of existing connections between two stations.

    Returns:
        Number of connections updated.

    Raises:
        ValueError: If the distance is not positive.
        KeyError: If no matching connection exists.
    """
    if distance <= 0:
        raise ValueError("distance must be positive")
    updated = 0
    for conn in data["connections"]:
        forward = conn["source"] == source and conn["dest"] == dest
        backward = both_directions and conn["source"] == dest and conn["dest"] == source
        if (forward or backward) and (line is None or conn["line"] == line):
            conn["distance"] = int(distance)
            updated += 1
    if updated == 0:
        raise KeyError(f"no connection between {source!r} and {dest!r}")
    return updated
