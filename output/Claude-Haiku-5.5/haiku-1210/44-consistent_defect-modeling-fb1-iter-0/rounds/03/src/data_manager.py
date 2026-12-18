"""
Data management for the Beijing Subway network.

Responsibilities:
* Load the raw dataset (``subway_data.json``) and build the graph model.
* Assign station numbers and build the ``station_to_number`` mapping.
* Run data integrity checks.
* Provide data update operations (add a line, modify a station, update a distance).
"""

import json

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph

REPRESENTATIVE_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000


class SubwayNetwork:
    """
    In-memory representation of the subway network.

    Attributes:
        graph: Graph with station numbers as vertices.
        station_to_number: station name -> station number.
        number_to_station: station number -> station name.
        line_stations: line name -> ordered list of station names.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}

    def station_names(self):
        """Return all station names in data order."""
        return list(self.station_to_number.keys())

    def lines(self):
        """Return all line names in data order."""
        return list(self.line_stations.keys())

    def transfer_stations(self):
        """Return names of stations served by more than one line."""
        return [name for name in self.station_names()
                if self.graph.is_transfer_station(name)]


def build_network(raw):
    """
    Build a SubwayNetwork from the raw dataset dictionary.

    Station numbers are assigned here (format ``0001``, ``0002``, ...).
    Each listed connection is added in its listed direction. Since subway
    tracks are two-way, the reverse direction is also added when the dataset
    does not list it explicitly. Connections referring to unknown stations are
    skipped; they are reported by ``check_raw_integrity``.
    """
    network = SubwayNetwork()

    for index, station in enumerate(raw.get("stations", [])):
        name = station["name"]
        number = f"{index + 1:04d}"
        if name in network.station_to_number:
            continue  # duplicate names are reported by the integrity check
        network.station_to_number[name] = number
        network.number_to_station[number] = name
        network.graph.add_vertex(number)
        lines = station.get("lines", [])
        network.graph.set_station_lines(name, lines)
        for line in lines:
            network.line_stations.setdefault(line, []).append(name)

    # Collect resolvable connections first, so reverse directions can be detected.
    resolved = []
    for connection in raw.get("connections", []):
        source = network.station_to_number.get(connection.get("source"))
        dest = network.station_to_number.get(connection.get("dest"))
        if source is None or dest is None:
            continue
        resolved.append((source, dest, int(connection["distance"]), connection["line"]))

    listed = {(source, dest) for source, dest, _, _ in resolved}
    added = set()
    for source, dest, distance, line in resolved:
        if (source, dest) not in added:
            network.graph.add_edge(Edge(source, dest, distance, line))
            added.add((source, dest))
        # Subway tracks are two-way: add the reverse direction if not listed.
        if (dest, source) not in listed and (dest, source) not in added:
            network.graph.add_edge(Edge(dest, source, distance, line))
            added.add((dest, source))
    return network


def check_raw_integrity(raw):
    """
    Check the raw dataset for completeness, connection and distance problems.

    Returns:
        list[str]: Human-readable issue descriptions. Empty if no issue was found.
    """
    issues = []
    stations = raw.get("stations", [])
    connections = raw.get("connections", [])

    known = set()
    covered_lines = set()
    for station in stations:
        name = station.get("name")
        if not name:
            issues.append("station entry without a name")
            continue
        if name in known:
            issues.append(f"duplicate station name '{name}'")
        known.add(name)
        lines = station.get("lines", [])
        if not lines:
            issues.append(f"station '{name}' is not served by any line")
        covered_lines.update(lines)

    # Station data coverage of main lines.
    for line in REPRESENTATIVE_LINES:
        if line not in covered_lines:
            issues.append(f"representative line '{line}' is missing from station data")

    # Connection integrity and distance accuracy.
    pairs = set()
    connected = set()
    for connection in connections:
        source = connection.get("source")
        dest = connection.get("dest")
        distance = connection.get("distance")
        line = connection.get("line")
        if source not in known:
            issues.append(f"connection source '{source}' is not a known station")
        if dest not in known:
            issues.append(f"connection destination '{dest}' is not a known station")
        if not isinstance(distance, (int, float)) or distance <= 0:
            issues.append(f"invalid distance {distance} between '{source}' and '{dest}'")
        elif not MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M:
            issues.append(f"suspicious distance {distance} m between '{source}' and '{dest}'")
        if line not in covered_lines:
            issues.append(f"connection '{source}' -> '{dest}' uses unknown line '{line}'")
        pairs.add((source, dest))
        connected.update([source, dest])

    for source, dest in sorted(pairs, key=str):
        if (dest, source) not in pairs:
            issues.append(f"connection '{source}' -> '{dest}' has no reverse direction")

    for name in sorted(known):
        if name not in connected:
            issues.append(f"station '{name}' has no connections")

    return issues


class DataManager:
    """
    Loads, checks and updates the subway dataset.

    Attributes:
        data_source_path: Path of the JSON dataset.
        raw: The raw dataset dictionary (None until loaded).
        network: The built SubwayNetwork (None until loaded).
    """

    def __init__(self, data_source_path=DATA_FILE_PATH):
        self.data_source_path = data_source_path
        self.raw = None
        self.network = None

    def load(self):
        """Load the dataset from disk and build the network model."""
        self.raw = load_subway_data(self.data_source_path)
        self._rebuild()
        return self.network

    def _ensure_loaded(self):
        if self.raw is None:
            self.load()

    def _rebuild(self):
        self.network = build_network(self.raw)

    # ----- integrity ---------------------------------------------------------
    def check_integrity(self):
        """Run the data integrity checks and return a list of issues."""
        self._ensure_loaded()
        return check_raw_integrity(self.raw)

    # ----- updates -----------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """
        Add a new line made of the given ordered stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names of the line. Unknown stations are added.
            distances: Distances in meters between consecutive stations
                       (length = len(station_names) - 1). Connections are bidirectional.
        """
        self._ensure_loaded()
        line_name = line_name.strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("expected one distance per pair of consecutive stations")
        if any(line_name in st.get("lines", []) for st in self.raw["stations"]):
            raise ValueError(f"line '{line_name}' already exists")
        for dist in distances:
            if dist <= 0:
                raise ValueError("distances must be positive")

        existing = {st["name"]: st for st in self.raw["stations"]}
        for name in station_names:
            if name in existing:
                existing[name].setdefault("lines", []).append(line_name)
            else:
                station = {"name": name, "lines": [line_name]}
                self.raw["stations"].append(station)
                existing[name] = station

        for index, dist in enumerate(distances):
            first, second = station_names[index], station_names[index + 1]
            self.raw["connections"].append({"source": first, "dest": second,
                                            "distance": int(dist), "line": line_name})
            self.raw["connections"].append({"source": second, "dest": first,
                                            "distance": int(dist), "line": line_name})
        self._rebuild()

    def modify_station(self, old_name, new_name=None, lines=None):
        """
        Rename a station and/or replace its list of lines.

        Renaming also updates every connection that refers to the station.
        """
        self._ensure_loaded()
        station = next((st for st in self.raw["stations"] if st["name"] == old_name), None)
        if station is None:
            raise ValueError(f"station '{old_name}' does not exist")

        if new_name and new_name != old_name:
            if any(st["name"] == new_name for st in self.raw["stations"]):
                raise ValueError(f"station '{new_name}' already exists")
            station["name"] = new_name
            for connection in self.raw["connections"]:
                if connection["source"] == old_name:
                    connection["source"] = new_name
                if connection["dest"] == old_name:
                    connection["dest"] = new_name

        if lines is not None:
            station["lines"] = list(lines)
        self._rebuild()

    def update_distance(self, source, dest, distance):
        """Update the distance between two adjacent stations in both directions."""
        self._ensure_loaded()
        if distance <= 0:
            raise ValueError("distance must be positive")
        updated = 0
        for connection in self.raw["connections"]:
            pair = {connection["source"], connection["dest"]}
            if pair == {source, dest}:
                connection["distance"] = int(distance)
                updated += 1
        if updated == 0:
            raise ValueError(f"no connection between '{source}' and '{dest}'")
        self._rebuild()

    def save(self, path=None):
        """Write the current dataset to a JSON file."""
        self._ensure_loaded()
        target = path or self.data_source_path
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.raw, handle, ensure_ascii=False, indent=2)
