"""Data integrity checks for the subway network dataset."""
from subway_network import normalize_name

# Representative main lines that must be present in the dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MIN_STATIONS_PER_LINE = 2
MIN_SEGMENT_DISTANCE_M = 100
MAX_SEGMENT_DISTANCE_M = 10000


def _is_connected(graph):
    """True when every station can be reached from every other station."""
    nodes = graph.nodes()
    if not nodes:
        return True
    seen = {nodes[0]}
    stack = [nodes[0]]
    while stack:
        vertex = stack.pop()
        for edge in graph.neighbors(vertex):
            other = edge.other(vertex)
            if other not in seen:
                seen.add(other)
                stack.append(other)
    return len(seen) == len(nodes)


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks.

    Attributes:
        coverage_check_passed, connection_check_passed, distance_check_passed:
            results of the most recent checks.
    """

    def __init__(self, network, raw_data=None):
        self.network = network
        self.raw_data = raw_data
        self.coverage_check_passed = False
        self.connection_check_passed = False
        self.distance_check_passed = False
        self.issues = []

    def check_coverage(self):
        """Verify that the representative main lines and their stations exist."""
        present = {normalize_name(line): line for line in self.network.lines()}
        passed = True
        if not self.network.station_names():
            self.issues.append("Coverage: no stations found in the dataset")
            passed = False
        for line in REQUIRED_MAIN_LINES:
            key = normalize_name(line)
            if key not in present:
                self.issues.append(f"Coverage: main line '{line}' is missing")
                passed = False
                continue
            count = len(self.network.stations_on_line(present[key]))
            if count < MIN_STATIONS_PER_LINE:
                self.issues.append(f"Coverage: line '{line}' has only {count} station(s)")
                passed = False
        self.coverage_check_passed = passed
        return passed

    def check_connections(self):
        """Verify connection endpoints, line membership, duplicates and connectivity."""
        issues_before = len(self.issues)
        if self.raw_data is not None:
            raw_stations = {}
            for item in self.raw_data.get("stations", []):
                if isinstance(item, dict) and item.get("name"):
                    raw_stations[str(item["name"]).strip()] = {
                        normalize_name(line) for line in item.get("lines", []) if str(line).strip()
                    }
            seen_pairs = set()
            for item in self.raw_data.get("connections", []):
                if not isinstance(item, dict):
                    self.issues.append("Connection: entry is not an object")
                    continue
                source = str(item.get("source", "")).strip()
                dest = str(item.get("dest", "")).strip()
                line = str(item.get("line", "")).strip()
                label = f"{source} - {dest} ({line})"
                if source == dest:
                    self.issues.append(f"Connection: self-loop at '{source}'")
                    continue
                for name in (source, dest):
                    if name not in raw_stations:
                        self.issues.append(f"Connection: station '{name}' is not in the station list")
                        continue
                    if normalize_name(line) not in raw_stations[name]:
                        self.issues.append(f"Connection: line '{line}' is not listed for '{name}'")
                key = (frozenset((source, dest)), normalize_name(line))
                if key in seen_pairs:
                    self.issues.append(f"Connection: duplicate connection {label}")
                seen_pairs.add(key)

        if not _is_connected(self.network.graph):
            self.issues.append("Connection: the network graph is not fully connected")
        self.connection_check_passed = len(self.issues) == issues_before
        return self.connection_check_passed

    def check_distances(self):
        """Verify that every connection has a plausible distance in meters."""
        issues_before = len(self.issues)
        records = self.raw_data.get("connections", []) if self.raw_data is not None else self.network.connections()
        for item in records:
            if not isinstance(item, dict):
                continue
            distance = item.get("distance")
            label = f"{item.get('source')} - {item.get('dest')}"
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                self.issues.append(f"Distance: {label} has a non-numeric distance")
                continue
            if distance < MIN_SEGMENT_DISTANCE_M or distance > MAX_SEGMENT_DISTANCE_M:
                self.issues.append(
                    f"Distance: {label} has {distance} m, outside "
                    f"[{MIN_SEGMENT_DISTANCE_M}, {MAX_SEGMENT_DISTANCE_M}] m"
                )
        self.distance_check_passed = len(self.issues) == issues_before
        return self.distance_check_passed

    def run(self):
        """Run all checks and return True when every check passed."""
        self.issues = []
        self.check_coverage()
        self.check_connections()
        self.check_distances()
        return self.coverage_check_passed and self.connection_check_passed and self.distance_check_passed

    def report(self):
        """Return a human readable summary of the most recent run."""
        def status(flag):
            return "PASS" if flag else "FAIL"

        lines = [
            "Data integrity check report",
            f"  Station coverage check : {status(self.coverage_check_passed)}",
            f"  Connection check       : {status(self.connection_check_passed)}",
            f"  Distance check         : {status(self.distance_check_passed)}",
            f"  Stations: {self.network.graph.node_count}, connections: {self.network.graph.edge_count}",
        ]
        if self.issues:
            lines.append("Issues:")
            lines.extend(f"  - {issue}" for issue in self.issues)
        else:
            lines.append("No issues found.")
        return "\n".join(lines)
