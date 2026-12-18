"""Data integrity checks for the subway network (triggered by --check_data)."""

from collections import deque

# Main lines that must be present in the dataset.
REQUIRED_MAIN_LINES = (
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

MIN_STATIONS_PER_MAIN_LINE = 2
# Distances outside this range (meters) are reported as suspicious warnings.
MIN_PLAUSIBLE_DISTANCE_M = 100.0
MAX_PLAUSIBLE_DISTANCE_M = 5000.0


class DataIntegrityChecker:
    """Validates station coverage, connection integrity and distance accuracy.

    Attributes:
        is_passed: True when no error was found (warnings do not fail the check).
        error_messages: list of error descriptions.
        warnings: list of warning descriptions.
    """

    def __init__(self, graph, raw_data=None):
        self.graph = graph
        self.raw_data = raw_data
        self.is_passed = True
        self.error_messages = []
        self.warnings = []

    def run(self):
        """Run all checks and return is_passed."""
        self.is_passed = True
        self.error_messages = []
        self.warnings = []
        self._check_station_coverage()
        self._check_line_coverage()
        self._check_connections()
        self._check_distances()
        self._check_connectivity()
        return self.is_passed

    def summary(self):
        """Return a printable summary of the check results."""
        status = "PASSED" if self.is_passed else "FAILED"
        output = [
            f"Data integrity check: {status}",
            f"Stations: {self.graph.station_count}",
            f"Connections: {self.graph.edge_count}",
            f"Lines: {len(self.graph.lines())}",
        ]
        for message in self.error_messages:
            output.append(f"  [ERROR] {message}")
        for message in self.warnings:
            output.append(f"  [WARNING] {message}")
        if not self.error_messages and not self.warnings:
            output.append("  No problems found.")
        return "\n".join(output)

    def _error(self, message):
        self.error_messages.append(message)
        self.is_passed = False

    def _warning(self, message):
        self.warnings.append(message)

    def _check_station_coverage(self):
        """Verify that every main line has a reasonable number of stations."""
        lines_present = set(self.graph.lines())
        for line in REQUIRED_MAIN_LINES:
            if line not in lines_present:
                self._error(f"Main line '{line}' is missing from the dataset")
                continue
            count = sum(1 for name in self.graph.stations() if line in self.graph.lines_of(name))
            if count < MIN_STATIONS_PER_MAIN_LINE:
                self._error(f"Main line '{line}' has only {count} station(s)")

    def _check_line_coverage(self):
        """Verify that every station belongs to at least one line."""
        for name in self.graph.stations():
            if not self.graph.lines_of(name):
                self._warning(f"Station '{name}' does not belong to any line")

    def _check_connections(self):
        """Verify connection integrity: endpoints, self loops, duplicates, raw references."""
        seen = set()
        for edge in self.graph.edges():
            source_name = self.graph.name_of(edge.source)
            dest_name = self.graph.name_of(edge.dest)
            if edge.source == edge.dest:
                self._error(f"Connection loops back to station '{source_name}'")
                continue
            key = (min(source_name, dest_name), max(source_name, dest_name), edge.line)
            if key in seen:
                self._warning(f"Duplicate connection {source_name} - {dest_name} on '{edge.line}'")
            seen.add(key)

        if self.raw_data:
            listed = {str(s.get("name", "")).strip() for s in self.raw_data.get("stations", [])}
            for connection in self.raw_data.get("connections", []):
                for role in ("source", "dest"):
                    name = str(connection.get(role, "")).strip()
                    if name not in listed:
                        self._error(f"Connection references unlisted station '{name}'")

    def _check_distances(self):
        """Verify distance data is positive and plausible."""
        for edge in self.graph.edges():
            label = f"{self.graph.name_of(edge.source)} - {self.graph.name_of(edge.dest)} ({edge.line})"
            if edge.distance <= 0:
                self._error(f"Non-positive distance {edge.distance} m for {label}")
            elif edge.distance < MIN_PLAUSIBLE_DISTANCE_M or edge.distance > MAX_PLAUSIBLE_DISTANCE_M:
                self._warning(f"Suspicious distance {edge.distance} m for {label}")

    def _check_connectivity(self):
        """Verify that all stations form one connected network."""
        numbers = list(self.graph.station_to_number.values())
        if not numbers:
            self._error("The dataset contains no stations")
            return
        visited = {numbers[0]}
        queue = deque([numbers[0]])
        while queue:
            current = queue.popleft()
            for edge in self.graph.neighbors(current):
                nxt = edge.other(current)
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        unreachable = [self.graph.name_of(n) for n in numbers if n not in visited]
        if unreachable:
            sample = ", ".join(unreachable[:5])
            self._error(f"{len(unreachable)} station(s) are not connected to the network, e.g. {sample}")
