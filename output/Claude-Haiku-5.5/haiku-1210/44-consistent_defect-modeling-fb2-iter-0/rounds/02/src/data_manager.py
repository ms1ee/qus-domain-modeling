"""Data management: loading, integrity checks and update operations."""
import json
import os

from data_loader import DATA_FILE_PATH, load_subway_data
from models import SubwayNetwork

REQUIRED_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 10000


class DataManager:
    """Owns the subway network instance and provides maintenance operations.

    Attributes:
        data_file_path: Path of the dataset file.
        integrity_status: Result of the last integrity check.
        network: The loaded ``SubwayNetwork`` (None until loaded).
    """

    def __init__(self, data_file_path=DATA_FILE_PATH):
        self.data_file_path = data_file_path
        self.integrity_status = "unknown"
        self.network = None
        self.raw_data = None

    def load(self):
        """Load the dataset file and build the network model."""
        self.raw_data = load_subway_data(self.data_file_path)
        self.network = SubwayNetwork(
            name="Beijing Subway", data_source=self.data_file_path, data=self.raw_data
        )
        self.integrity_status = "unknown"
        return self.network

    def get_network(self):
        if self.network is None:
            self.load()
        return self.network

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            tuple[bool, list[str], list[str]]: (ok, errors, warnings). ``ok``
            is False if any error was found; warnings never fail the check.
        """
        network = self.get_network()
        data = self.raw_data or {}
        errors = []
        warnings = []

        # Station data coverage: main lines must be present with stations.
        present = set(network.line_names())
        for line in REQUIRED_LINES:
            if line not in present:
                errors.append(f"Coverage: main line '{line}' is missing")
            elif len(network.stations_on_line(line)) < 2:
                errors.append(f"Coverage: main line '{line}' has fewer than 2 stations")

        # Every station must belong to at least one line.
        for name in network.station_names():
            if not network.lines_of(name):
                errors.append(f"Station {name!r} is not assigned to any line")

        # Connection endpoints should be declared stations.
        declared = {s.get("name") for s in data.get("stations", []) if isinstance(s, dict)}
        for conn in data.get("connections", []):
            for key in ("source", "dest"):
                if conn.get(key) not in declared:
                    warnings.append(
                        f"Connection endpoint {conn.get(key)!r} is not in the station list"
                    )

        # Connection integrity and distance accuracy.
        edges = network.graph.edges()
        edge_pairs = {(e.source, e.dest) for e in edges}
        for edge in edges:
            src_name = network.name_of(edge.source)
            dst_name = network.name_of(edge.dest)
            label = f"{src_name} -> {dst_name} ({edge.line})"
            if edge.distance <= 0:
                errors.append(f"Connection {label} has non-positive distance {edge.distance}")
            elif not (MIN_PLAUSIBLE_DISTANCE <= edge.distance <= MAX_PLAUSIBLE_DISTANCE):
                warnings.append(f"Connection {label} has unusual distance {edge.distance} m")
            if edge.line not in network.lines_of(src_name) or edge.line not in network.lines_of(dst_name):
                warnings.append(f"Connection {label} line is not served by both stations")
            if (edge.dest, edge.source) not in edge_pairs:
                warnings.append(f"Connection {label} has no reverse direction")

        # Isolated stations.
        incident = set()
        for edge in edges:
            incident.add(edge.source)
            incident.add(edge.dest)
        for number in network.graph.vertices():
            if number not in incident:
                warnings.append(f"Station {network.name_of(number)!r} has no connections")

        ok = not errors
        if not ok:
            self.integrity_status = "failed"
        elif warnings:
            self.integrity_status = "passed with warnings"
        else:
            self.integrity_status = "passed"
        return ok, errors, warnings

    # ------------------------------------------------------------------
    # Update operations
    # ------------------------------------------------------------------
    def add_line(self, line_id, station_names, distances):
        """Add a new line through an ordered list of stations.

        Args:
            line_id: Name of the new line.
            station_names: Ordered station names along the line.
            distances: Distances in meters between consecutive stations.

        Returns:
            int: Number of stations on the new line.
        """
        network = self.get_network()
        line_id = str(line_id).strip()
        if not line_id:
            raise ValueError("Line name must not be empty")
        if line_id in network.line_names():
            raise ValueError(f"Line {line_id!r} already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        for distance in distances:
            if distance <= 0:
                raise ValueError("Distances must be positive")
        for name in names:
            network.add_station(name, [line_id])
        for i, distance in enumerate(distances):
            network.add_connection(names[i], names[i + 1], distance, line_id)
            network.add_connection(names[i + 1], names[i], distance, line_id)
        self.integrity_status = "unknown"
        return len(names)

    def update_station(self, old_name, new_name=None, lines=None):
        """Modify a station's name and/or lines. Returns the resulting name."""
        network = self.get_network()
        name = old_name
        if new_name is not None and str(new_name).strip() != old_name:
            network.rename_station(old_name, new_name)
            name = str(new_name).strip()
        if lines is not None:
            network.set_station_lines(name, lines)
        self.integrity_status = "unknown"
        return name

    def update_distance(self, source, dest, distance):
        """Update the distance between two adjacent stations (both directions)."""
        network = self.get_network()
        count = network.update_distance(source, dest, distance)
        if count == 0:
            raise KeyError(f"No connection between {source!r} and {dest!r}")
        self.integrity_status = "unknown"
        return count

    def save(self, path=None):
        """Write the current network to a JSON file in the dataset format."""
        network = self.get_network()
        target = path or self.data_file_path
        stations = [
            {"name": name, "lines": network.lines_of(name)} for name in network.station_names()
        ]
        connections = [
            {
                "source": network.name_of(e.source),
                "dest": network.name_of(e.dest),
                "distance": e.distance,
                "line": e.line,
            }
            for e in network.graph.edges()
        ]
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            json.dump({"stations": stations, "connections": connections}, fh,
                      ensure_ascii=False, indent=2)
        return target
