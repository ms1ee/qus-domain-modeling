"""Data management: loading, integrity checking and runtime updates of the network."""

import datetime
from collections import deque

from .data_loader import DATA_FILE_PATH, load_subway_data
from .network import SubwayNetwork

# Main lines that must be represented in the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible range for the distance between two adjacent stations (meters).
MIN_SEGMENT_DISTANCE_M = 0
MAX_SEGMENT_DISTANCE_M = 10000


class DataIntegrityChecker:
    """Runs coverage, connectivity and distance checks on a SubwayNetwork."""

    def __init__(self, network):
        self.network = network
        self.coverage_ok = False
        self.connectivity_ok = False
        self.distance_ok = False
        self.messages = []

    def run(self):
        """Run all checks. Returns True if every check passed."""
        self.messages = []
        self.coverage_ok = self.check_coverage()
        self.connectivity_ok = self.check_connectivity()
        self.distance_ok = self.check_distances()
        return self.all_ok()

    def all_ok(self):
        return self.coverage_ok and self.connectivity_ok and self.distance_ok

    def check_coverage(self):
        """Verify that every main line has stations in the network."""
        if self.network.station_count == 0:
            self.messages.append("Coverage: the network contains no stations")
            return False
        ok = True
        for line in MAIN_LINES:
            if not self.network.stations_on_line(line):
                self.messages.append(f"Coverage: main line '{line}' has no stations")
                ok = False
        for name in self.network.station_names():
            if not self.network.lines_of(name):
                self.messages.append(f"Coverage: station '{name}' is not served by any line")
        return ok

    def check_connectivity(self):
        """Verify that every station can be reached from every other station."""
        graph = self.network.graph
        vertices = graph.vertices()
        if not vertices:
            self.messages.append("Connectivity: the graph has no vertices")
            return False
        seen = set()
        components = []
        for vertex in vertices:
            if vertex in seen:
                continue
            component = self._component(vertex)
            seen.update(component)
            components.append(component)
        if len(components) > 1:
            sizes = sorted((len(c) for c in components), reverse=True)
            self.messages.append(
                f"Connectivity: network splits into {len(components)} components (sizes {sizes})"
            )
            return False
        return True

    def _component(self, start):
        """Return the set of vertices reachable from `start`."""
        visited = {start}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for edge in self.network.graph.neighbors(node):
                nxt = edge.other(node)
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        return visited

    def check_distances(self):
        """Verify that every connection has a plausible distance."""
        ok = True
        for edge in self.network.graph.edges():
            if not (MIN_SEGMENT_DISTANCE_M < edge.distance <= MAX_SEGMENT_DISTANCE_M):
                a = self.network.name_of(edge.source)
                b = self.network.name_of(edge.dest)
                self.messages.append(
                    f"Distance: {a} - {b} ({edge.line}) has implausible distance {edge.distance:g} m"
                )
                ok = False
        return ok

    def report(self):
        """Return a human-readable summary of the last check run."""
        def status(flag):
            return "OK" if flag else "FAILED"
        lines = [
            "Data integrity check",
            f"  Station coverage : {status(self.coverage_ok)}",
            f"  Connectivity     : {status(self.connectivity_ok)}",
            f"  Distance accuracy: {status(self.distance_ok)}",
        ]
        if self.messages:
            lines.append("Details:")
            lines.extend(f"  - {message}" for message in self.messages)
        lines.append(f"Overall: {'PASS' if self.all_ok() else 'FAIL'}")
        return "\n".join(lines)


class DataManager:
    """Loads the subway dataset and provides data update operations.

    Attributes:
        source_file: path of the dataset file.
        last_updated: ISO timestamp of the last load or update, or None.
    """

    def __init__(self, source_file=DATA_FILE_PATH):
        self.source_file = source_file
        self.last_updated = None
        self.network = None

    def _touch(self):
        self.last_updated = datetime.datetime.now().isoformat(timespec="seconds")

    def load(self):
        """Load the dataset from disk and build the network."""
        data = load_subway_data(self.source_file)
        network = SubwayNetwork.from_data(data)
        network.data_source = self.source_file
        self.network = network
        self._touch()
        return network

    def get_network(self):
        """Return the loaded network, loading it on first use."""
        if self.network is None:
            self.load()
        return self.network

    def validate(self):
        """Run the data integrity checks and return the checker."""
        checker = DataIntegrityChecker(self.get_network())
        checker.run()
        return checker

    def add_line(self, line_name, station_names, distances):
        """Add a new line; see SubwayNetwork.add_line."""
        self.get_network().add_line(line_name, station_names, distances)
        self._touch()

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change its lines; returns the resulting name."""
        result = self.get_network().modify_station(old_name, new_name, add_lines, remove_lines)
        self._touch()
        return result

    def update_distance(self, a, b, distance, line=None):
        """Update the distance between two stations; returns the number of connections changed."""
        count = self.get_network().update_distance(a, b, distance, line)
        self._touch()
        return count
