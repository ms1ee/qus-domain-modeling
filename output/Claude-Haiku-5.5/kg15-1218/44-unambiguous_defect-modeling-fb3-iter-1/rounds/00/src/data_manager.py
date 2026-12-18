"""
Data update operations for the subway dataset.

These functions modify the dataset dictionary (as returned by
data_loader.load_subway_data) and can persist it back to JSON. After an
update, rebuild the graph with data_loader.build_graph.
"""

import json

from data_loader import DATA_FILE_PATH


def _find_station(data, name):
    for station in data.get("stations", []):
        if station.get("name") == name:
            return station
    return None


def add_line(data, line_name, station_names, distances):
    """Add a new line with an ordered station sequence.

    Args:
        data: dataset dict (modified in place and returned)
        line_name: name of the new line; must not already exist
        station_names: ordered list of station names on the line (>= 2)
        distances: list of distances in meters between consecutive stations
    """
    if not line_name:
        raise ValueError("Line name must not be empty")
    if len(station_names) < 2:
        raise ValueError("A line needs at least two stations")
    if len(distances) != len(station_names) - 1:
        raise ValueError("Number of distances must equal number of station gaps")
    for d in distances:
        if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
            raise ValueError("Distances must be positive numbers")
    for conn in data.get("connections", []):
        if conn.get("line") == line_name:
            raise ValueError(f"Line '{line_name}' already exists")

    stations = data.setdefault("stations", [])
    connections = data.setdefault("connections", [])
    for name in station_names:
        station = _find_station(data, name)
        if station is None:
            stations.append({"name": name, "lines": [line_name]})
        elif line_name not in station.get("lines", []):
            station.setdefault("lines", []).append(line_name)
    for i, distance in enumerate(distances):
        connections.append({
            "source": station_names[i],
            "dest": station_names[i + 1],
            "distance": int(distance),
            "line": line_name,
        })
    return data


def modify_station(data, name, new_name=None, lines=None):
    """Modify a station's name and/or served lines.

    Renaming also updates every connection referring to the station.
    """
    station = _find_station(data, name)
    if station is None:
        raise ValueError(f"Station '{name}' does not exist")
    if lines is not None:
        station["lines"] = list(lines)
    if new_name and new_name != name:
        if _find_station(data, new_name) is not None:
            raise ValueError(f"Station '{new_name}' already exists")
        station["name"] = new_name
        for conn in data.get("connections", []):
            if conn.get("source") == name:
                conn["source"] = new_name
            if conn.get("dest") == name:
                conn["dest"] = new_name
    return data


def update_distance(data, station_a, station_b, distance, line=None):
    """Update the distance of the connection between two adjacent stations.

    Returns the updated connection dict. Raises ValueError if no matching
    connection exists or the distance is invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
        raise ValueError("Distance must be a positive number")
    for conn in data.get("connections", []):
        pair = {conn.get("source"), conn.get("dest")}
        if pair != {station_a, station_b}:
            continue
        if line is not None and conn.get("line") != line:
            continue
        conn["distance"] = int(distance)
        return conn
    raise ValueError(f"No connection found between '{station_a}' and '{station_b}'")


def save_subway_data(data, path=DATA_FILE_PATH):
    """Write the dataset dictionary to a JSON file."""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
