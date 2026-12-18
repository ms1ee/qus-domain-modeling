"""Data integrity checks for the subway network.

The checker verifies station coverage of the main lines, the consistency of
connection relationships, and the plausibility of distance data.
"""

from network import SubwayNetwork  # noqa: F401  (documented dependency)

MAIN_LINES = (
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

# Plausible range for the distance between two adjacent stations, in meters.
MIN_REASONABLE_DISTANCE_METERS = 100
MAX_REASONABLE_DISTANCE_METERS = 10000


class DataIntegrityChecker:
    """Runs data integrity checks against a ``SubwayNetwork``.

    Attributes:
        last_check_result: True/False after ``run``; None before any run.
        error_messages: Errors found by the last run.
        warning_messages: Warnings found by the last run.
    """

    def __init__(self, network):
        self.network = network
        self.last_check_result = None
        self.error_messages = []
        self.warning_messages = []

    def run(self):
        """Execute all checks.

        Returns:
            bool: True if no errors were found (warnings do not fail the check).
        """
        self.error_messages = []
        self.warning_messages = []
        self._check_station_coverage()
        self._check_connection_integrity()
        self._check_distance_accuracy()
        self.last_check_result = not self.error_messages
        return self.last_check_result

    def format_report(self):
        """Return a human-readable report of the last check run."""
        if self.last_check_result is None:
            self.run()
        lines = [f"Data source: {self.network.data_source}"]
        lines.append(f"Stations: {len(self.network.station_names)}, "
                     f"directed edges: {self.network.graph.edge_count}")
        lines.append(f"Lines: {len(self.network.line_names())}")
        for message in self.error_messages:
            lines.append(f"[ERROR] {message}")
        for message in self.warning_messages:
            lines.append(f"[WARNING] {message}")
        lines.append("Data integrity check: " + ("PASSED" if self.last_check_result else "FAILED"))
        return "\n".join(lines)

    # --------------------------------------------------------------- coverage

    def _check_station_coverage(self):
        """Verify that stations exist and that the main lines are represented."""
        if not self.network.station_names:
            self.error_messages.append("no stations are defined")
            return
        for line in MAIN_LINES:
            stations = self.network.line_stations.get(line, [])
            if len(stations) < 2:
                self.error_messages.append(f"main line '{line}' is not adequately covered")
        for name in sorted(self.network.undeclared_stations):
            self.error_messages.append(
                f"station '{name}' is used by connections but missing from the station list"
            )
        for name in self.network.station_names:
            if not self.network.station_lines.get(name):
                self.warning_messages.append(f"station '{name}' has no line affiliation")

    # ------------------------------------------------------------ connections

    def _check_connection_integrity(self):
        """Verify connection endpoints, line membership and direction consistency."""
        connected = set()
        listed = {}
        for conn in self.network.connections:
            source, dest, line = conn["source"], conn["dest"], conn["line"]
            connected.add(source)
            connected.add(dest)
            if source == dest:
                self.error_messages.append(f"connection on '{line}' starts and ends at '{source}'")
                continue
            for name in (source, dest):
                if line not in self.network.station_lines.get(name, []):
                    self.error_messages.append(
                        f"station '{name}' is connected on '{line}' but does not serve that line"
                    )
            key = (source, dest, line)
            if key in listed and listed[key] != conn["distance"]:
                self.error_messages.append(
                    f"conflicting distances listed for {source} -> {dest} on '{line}'"
                )
            listed[key] = conn["distance"]

        for (source, dest, line), distance in listed.items():
            reverse = listed.get((dest, source, line))
            if reverse is None:
                self.warning_messages.append(
                    f"no reverse connection listed for {source} -> {dest} on '{line}'"
                )
            elif reverse != distance:
                self.error_messages.append(
                    f"asymmetric distance between '{source}' and '{dest}' on '{line}': "
                    f"{distance} vs {reverse}"
                )

        for name in self.network.station_names:
            if name not in connected:
                self.warning_messages.append(f"station '{name}' has no connections")

    # ----------------------------------------------------------- distances

    def _check_distance_accuracy(self):
        """Verify that distances are positive and plausible."""
        for conn in self.network.connections:
            distance = conn["distance"]
            label = f"{conn['source']} -> {conn['dest']} on '{conn['line']}'"
            if distance <= 0:
                self.error_messages.append(f"non-positive distance {distance} m for {label}")
            elif distance < MIN_REASONABLE_DISTANCE_METERS or distance > MAX_REASONABLE_DISTANCE_METERS:
                self.warning_messages.append(f"unusual distance {distance} m for {label}")
