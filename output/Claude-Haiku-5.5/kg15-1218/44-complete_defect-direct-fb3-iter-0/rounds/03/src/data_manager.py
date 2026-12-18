"""Data integrity checks and data update operations for the subway network."""

from collections import defaultdict, deque

from subway_network import NetworkError

# Main lines that must be represented in the dataset.
REQUIRED_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]
MIN_STATIONS_PER_LINE = 2
MIN_REASONABLE_DISTANCE = 50      # meters
MAX_REASONABLE_DISTANCE = 8000    # meters


class IntegrityReport:
    """Collects errors (data is unusable) and warnings (data is suspicious)."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    def add_error(self, message):
        self.errors.append(message)

    def add_warning(self, message):
        self.warnings.append(message)

    def is_ok(self) -> bool:
        """Return True if no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self) -> str:
        """Return a human-readable summary of the report."""
        lines = ["Data integrity check report", "=" * 27]
        if not self.errors and not self.warnings:
            lines.append("No issues found.")
        for message in self.errors:
            lines.append(f"[ERROR] {message}")
        for message in self.warnings:
            lines.append(f"[WARNING] {message}")
        lines.append(f"Result: {'PASSED' if self.is_ok() else 'FAILED'} "
                     f"({len(self.errors)} error(s), {len(self.warnings)} warning(s))")
        return "\n".join(lines)


def _line_component_count(network, line) -> int:
    """Count connected components formed by the stations of one line."""
    adjacency = defaultdict(set)
    nodes = set()
    for edge in network.graph.edges():
        if edge.line != line:
            continue
        adjacency[edge.source].add(edge.dest)
        adjacency[edge.dest].add(edge.source)
        nodes.add(edge.source)
        nodes.add(edge.dest)
    seen = set()
    components = 0
    for start in nodes:
        if start in seen:
            continue
        components += 1
        queue = deque([start])
        seen.add(start)
        while queue:
            current = queue.popleft()
            for neighbour in adjacency[current]:
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
    return components


def check_data_integrity(network, required_lines=REQUIRED_LINES) -> IntegrityReport:
    """Run coverage, connection and distance checks on the network.

    Args:
        network: The SubwayNetwork to check.
        required_lines: Main lines that must be covered by the dataset.

    Returns:
        An IntegrityReport with all detected errors and warnings.
    """
    report = IntegrityReport()
    known_lines = set(network.all_lines())

    # 1. Station data coverage
    for line in required_lines:
        if line not in known_lines:
            report.add_error(f"Main line '{line}' is missing from the dataset")
            continue
        count = len(network.line_station_names(line))
        if count < MIN_STATIONS_PER_LINE:
            report.add_error(f"Main line '{line}' has only {count} station(s)")

    for name in network.station_names():
        if not network.lines_of(name):
            report.add_warning(f"Station '{name}' is not assigned to any line")

    # 2. Connection relationships
    graph = network.graph
    for name in network.station_names():
        if not graph.adjacent(network.station_number(name)):
            report.add_warning(f"Station '{name}' has no connections")

    for edge in graph.edges():
        source = network.station_name(edge.source)
        dest = network.station_name(edge.dest)
        if edge.line not in network.lines_of(source):
            report.add_warning(f"Connection {source}-{dest} uses line '{edge.line}' "
                               f"not listed for station '{source}'")
        if edge.line not in network.lines_of(dest):
            report.add_warning(f"Connection {source}-{dest} uses line '{edge.line}' "
                               f"not listed for station '{dest}'")

    for line in sorted(known_lines):
        components = _line_component_count(network, line)
        if components > 1:
            report.add_warning(f"Line '{line}' is split into {components} disconnected segments")

    # 3. Distance accuracy
    for edge in graph.edges():
        source = network.station_name(edge.source)
        dest = network.station_name(edge.dest)
        if not isinstance(edge.distance, int) or edge.distance <= 0:
            report.add_error(f"Connection {source}-{dest} has invalid distance {edge.distance!r}")
        elif not (MIN_REASONABLE_DISTANCE <= edge.distance <= MAX_REASONABLE_DISTANCE):
            report.add_warning(f"Connection {source}-{dest} distance {edge.distance} m "
                               f"is outside the expected range")

    return report


class DataManager:
    """Facade for data update operations on a SubwayNetwork."""

    def __init__(self, network):
        self.network = network

    def check_integrity(self) -> IntegrityReport:
        """Run the full data integrity check."""
        return check_data_integrity(self.network)

    def add_line(self, line_name, stations, distances):
        """Add a new line with its ordered stations and distances (meters)."""
        self.network.add_line(line_name, stations, distances)

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or update its lines."""
        self.network.modify_station(old_name, new_name, lines)

    def update_distance(self, name_a, name_b, distance, line=None):
        """Update the distance (meters) between two directly connected stations."""
        self.network.update_distance(name_a, name_b, distance, line)


__all__ = [
    "REQUIRED_LINES",
    "IntegrityReport",
    "check_data_integrity",
    "DataManager",
    "NetworkError",
]
