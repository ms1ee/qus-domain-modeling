"""Data management: loading, integrity checks and data update operations."""

import json
from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data
from network import SubwayNetwork, validate_distance

LEVEL_ERROR = "ERROR"
LEVEL_WARNING = "WARNING"

# Representative stations of main lines used for coverage checks.
MAIN_LINE_REPRESENTATIVES = {
    "Line 1": ["Pingguoyuan", "Sihui East"],
    "Line 2": ["Xizhimen", "Dongzhimen"],
    "Line 4": ["Beijing Zoo"],
    "Line 5": ["Songjiazhuang"],
}

PLAUSIBLE_MIN_DISTANCE = 50
PLAUSIBLE_MAX_DISTANCE = 10000


class DataManager:
    """Loads the subway dataset and provides integrity checks and updates.

    Attributes:
        data_file: Path of the dataset JSON file.
        network: The loaded SubwayNetwork (None before load()).
        last_check_passed: Result of the most recent integrity check.
        last_check_report: List of (level, message) tuples of the most recent check.
    """

    def __init__(self, data_file=DATA_FILE_PATH):
        self.data_file = data_file
        self.network = None
        self.last_check_passed = False
        self.last_check_report = []

    def load(self):
        """Load the dataset file and build the network.

        Returns:
            SubwayNetwork: The loaded network.

        Raises:
            OSError, ValueError: If the file cannot be read or is invalid.
        """
        data = load_subway_data(self.data_file)
        self.network = SubwayNetwork.from_data(data)
        return self.network

    def _require_network(self):
        if self.network is None:
            raise RuntimeError("Data has not been loaded; call load() first")
        return self.network

    # ----- integrity checks ----------------------------------------------------

    def check_integrity(self):
        """Run coverage, connection and distance checks.

        Returns:
            list of (level, message) tuples. The check passes if no ERROR is present.
        """
        net = self._require_network()
        issues = []

        # Data loading problems.
        for warning in net.load_warnings:
            issues.append((LEVEL_ERROR, warning))

        # Coverage of main lines.
        present_lines = set(net.all_lines())
        for line, representatives in MAIN_LINE_REPRESENTATIVES.items():
            if line not in present_lines:
                issues.append((LEVEL_ERROR, f"Main line '{line}' is missing from the network"))
                continue
            for station in representatives:
                if not net.has_station(station):
                    issues.append((LEVEL_ERROR,
                                   f"Representative station '{station}' of {line} is missing"))
                elif line not in net.station_lines(station):
                    issues.append((LEVEL_WARNING,
                                   f"Station '{station}' is not registered on {line}"))

        # Station-level checks.
        connected = net.connected_station_names()
        for name in net.station_order:
            if not net.station_lines(name):
                issues.append((LEVEL_WARNING, f"Station '{name}' has no line information"))
            if name not in connected:
                issues.append((LEVEL_WARNING, f"Station '{name}' has no connections"))

        # Connection-level checks.
        seen = set()
        for record in net.connections:
            source, dest, line = record["source"], record["dest"], record["line"]
            key = (min(source, dest), max(source, dest), line)
            if key in seen:
                issues.append((LEVEL_ERROR,
                               f"Duplicate connection {source} - {dest} on {line}"))
            seen.add(key)

            if source == dest:
                issues.append((LEVEL_ERROR, f"Self-loop connection at '{source}'"))
            for station in (source, dest):
                if line not in net.station_lines(station):
                    issues.append((LEVEL_WARNING,
                                   f"Connection {source} - {dest} uses {line}, "
                                   f"but '{station}' is not registered on it"))

            distance = record["distance"]
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) \
                    or distance <= 0:
                issues.append((LEVEL_ERROR,
                               f"Invalid distance {distance!r} between {source} and {dest}"))
            elif not (PLAUSIBLE_MIN_DISTANCE <= distance <= PLAUSIBLE_MAX_DISTANCE):
                issues.append((LEVEL_WARNING,
                               f"Distance {distance} m between {source} and {dest} "
                               "is outside the plausible range"))

        # Connectivity of the network.
        components = self._connected_components(net)
        if len(components) > 1:
            sizes = sorted((len(c) for c in components), reverse=True)
            issues.append((LEVEL_WARNING,
                           f"Network has {len(components)} disconnected components "
                           f"(sizes {sizes})"))

        self.last_check_report = issues
        self.last_check_passed = not any(level == LEVEL_ERROR for level, _ in issues)
        return issues

    @staticmethod
    def _connected_components(net):
        """Return the connected components as lists of station names."""
        graph = net.graph
        visited = set()
        components = []
        for node in graph.nodes():
            if node in visited:
                continue
            component = []
            queue = deque([node])
            visited.add(node)
            while queue:
                current = queue.popleft()
                component.append(net.station_name(current))
                for edge in graph.adjacent(current):
                    if edge.dest not in visited:
                        visited.add(edge.dest)
                        queue.append(edge.dest)
            components.append(component)
        return components

    # ----- data updates --------------------------------------------------------

    def add_line(self, line_name, station_names, distances):
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered station names; unknown stations are created.
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the input is inconsistent.
        """
        net = self._require_network()
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in net.all_lines():
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(SubwayNetwork.normalize(n) for n in names)) != len(names):
            raise ValueError("A line cannot contain the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal stations minus one")
        for distance in distances:
            validate_distance(distance)

        for name in names:
            net.add_station(name, [line_name])
        for index, distance in enumerate(distances):
            net.add_connection(names[index], names[index + 1], distance, line_name)

    def update_station_lines(self, station_name, lines):
        """Modify the lines serving an existing station."""
        net = self._require_network()
        net.update_station_lines(station_name, lines)

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance between two adjacent stations.

        Returns:
            int: Number of connections updated.
        """
        net = self._require_network()
        return net.update_distance(source, dest, distance, line)

    def save(self, path=None):
        """Write the current network back to a JSON dataset file."""
        net = self._require_network()
        target = path or self.data_file
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(net.to_data(), handle, indent=2, ensure_ascii=False)
