"""Data update operations: adding lines, modifying stations and updating distances.

All functions operate on the in-memory dataset dict (same structure as
subway_data.json). Call data_loader.save_subway_data to persist the changes.
"""


def _find_station(data, name):
    for st in data["stations"]:
        if st["name"] == name:
            return st
    return None


def _ensure_station(data, name):
    st = _find_station(data, name)
    if st is None:
        st = {"name": name, "lines": []}
        data["stations"].append(st)
    return st


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
        raise ValueError("Distance must be a positive number of meters")
    return int(round(distance))


def add_connection(data, source, dest, distance, line, bidirectional=True):
    """Add a connection (and optionally its reverse) to the dataset."""
    distance = _validate_distance(distance)
    pairs = [(source, dest)]
    if bidirectional and source != dest:
        pairs.append((dest, source))
    for src, dst in pairs:
        for conn in data["connections"]:
            if conn["source"] == src and conn["dest"] == dst and conn["line"] == line:
                raise ValueError(f"Connection {src} -> {dst} on {line} already exists")
        data["connections"].append({"source": src, "dest": dst, "distance": distance, "line": line})
    return data


def add_line(data, line_name, station_names, distances, bidirectional=True):
    """Add a new subway line.

    Args:
        line_name: name of the new line (must not exist yet).
        station_names: ordered list of station names on the line.
        distances: distances in meters between consecutive stations
            (length must be len(station_names) - 1).
    """
    line_name = (line_name or "").strip()
    if not line_name:
        raise ValueError("Line name cannot be empty")
    for st in data["stations"]:
        if line_name in st.get("lines", []):
            raise ValueError(f"Line '{line_name}' already exists")
    if any(conn["line"] == line_name for conn in data["connections"]):
        raise ValueError(f"Line '{line_name}' already exists")
    if len(station_names) < 2:
        raise ValueError("A line needs at least two stations")
    if len(set(station_names)) != len(station_names):
        raise ValueError("Station names on a line must be unique")
    if len(distances) != len(station_names) - 1:
        raise ValueError("Number of distances must equal number of stations minus one")

    for name in station_names:
        st = _ensure_station(data, name)
        st.setdefault("lines", []).append(line_name)
    for i, distance in enumerate(distances):
        add_connection(data, station_names[i], station_names[i + 1], distance, line_name, bidirectional)
    return data


def modify_station(data, old_name, new_name=None, add_lines=(), remove_lines=()):
    """Rename a station and/or change the lines serving it.

    Renaming also updates all connections referencing the station.
    """
    st = _find_station(data, old_name)
    if st is None:
        raise KeyError(f"Station '{old_name}' not found")
    if new_name and new_name != old_name:
        if _find_station(data, new_name) is not None:
            raise ValueError(f"Station '{new_name}' already exists")
        st["name"] = new_name
        for conn in data["connections"]:
            if conn["source"] == old_name:
                conn["source"] = new_name
            if conn["dest"] == old_name:
                conn["dest"] = new_name
    lines = st.setdefault("lines", [])
    for line in add_lines:
        if line not in lines:
            lines.append(line)
    for line in remove_lines:
        if line in lines:
            lines.remove(line)
    return st


def update_distance(data, source, dest, distance, line=None, bidirectional=True):
    """Update the distance of an existing connection.

    Returns the number of connections updated. Raises KeyError if none matched.
    """
    distance = _validate_distance(distance)
    pairs = {(source, dest)}
    if bidirectional:
        pairs.add((dest, source))
    count = 0
    for conn in data["connections"]:
        if (conn["source"], conn["dest"]) in pairs and (line is None or conn["line"] == line):
            conn["distance"] = distance
            count += 1
    if count == 0:
        raise KeyError(f"No connection found between '{source}' and '{dest}'")
    return count
