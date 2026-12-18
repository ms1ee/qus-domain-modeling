"""Data integrity checks for the subway network (triggered by --check_data)."""

from subway_network import is_valid_distance

# Main lines that must be represented in the network.
REQUIRED_LINES = (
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

# Plausible range for a single inter-station distance, in meters.
MIN_PLAUSIBLE_DISTANCE_M = 50.0
MAX_PLAUSIBLE_DISTANCE_M = 10000.0


class DataChecker:
    """Runs coverage, connection and distance checks on a SubwayNetwork.

    Attributes:
        is_passed: True when no problems were found.
        error_messages: List of human-readable problem descriptions.
    """

    def __init__(self, network):
        self.network = network
        self.is_passed = True
        self.error_messages = []

    def run(self):
        """Execute all checks and return True if the data passed."""
        self.error_messages = []
        self._check_station_coverage()
        self._check_connection_integrity()
        self._check_distance_accuracy()
        self.is_passed = not self.error_messages
        return self.is_passed

    def _error(self, message):
        self.error_messages.append(message)

    def _check_station_coverage(self):
        """Verify main lines are present and every station has a line."""
        network = self.network
        stations = network.station_names()
        if not stations:
            self._error("Network contains no stations")
            return
        present = set()
        for name in stations:
            station_lines = network.lines_of(name)
            if not station_lines:
                self._error(f"Station '{name}' has no line affiliation")
            present.update(station_lines)
        for line in REQUIRED_LINES:
            if line not in present:
                self._error(f"Main line '{line}' is not covered by any station")

    def _check_connection_integrity(self):
        """Verify endpoints exist, lines are consistent, and no duplicates exist."""
        network = self.network
        connections = network.connections()
        if not connections:
            self._error("Network contains no connections")
            return
        seen = set()
        connected = set()
        for idx, conn in enumerate(connections, start=1):
            source = conn["source"]
            dest = conn["dest"]
            line = conn["line"]
            label = f"Connection #{idx} ({source} - {dest})"
            endpoints_ok = True
            for endpoint in (source, dest):
                if not network.has_station(endpoint):
                    self._error(f"{label}: unknown station '{endpoint}'")
                    endpoints_ok = False
            if not line:
                self._error(f"{label}: missing line name")
            if source == dest:
                self._error(f"{label}: connection links a station to itself")
            if endpoints_ok:
                connected.add(network.standardize_station_name(source))
                connected.add(network.standardize_station_name(dest))
                if line:
                    for endpoint in (source, dest):
                        if line not in network.lines_of(endpoint):
                            self._error(f"{label}: line '{line}' does not serve station '{endpoint}'")
                key = (min(source, dest), max(source, dest), line)
                if key in seen:
                    self._error(f"{label}: duplicate connection on line '{line}'")
                seen.add(key)
        for name in network.station_names():
            if name not in connected:
                self._error(f"Station '{name}' has no connections")

    def _check_distance_accuracy(self):
        """Verify distances are valid, positive and within a plausible range."""
        for idx, conn in enumerate(self.network.connections(), start=1):
            label = f"Connection #{idx} ({conn['source']} - {conn['dest']})"
            distance = conn["distance"]
            if not is_valid_distance(distance):
                self._error(f"{label}: invalid distance {distance!r}")
                continue
            if not (MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M):
                self._error(f"{label}: distance {distance} m is outside the plausible range")

    def format_report(self):
        """Return a console-friendly summary of the check results."""
        status = "PASSED" if self.is_passed else "FAILED"
        lines = [
            f"Data integrity check: {status}",
            f"Stations: {len(self.network.station_names())}",
            f"Connections: {len(self.network.connections())}",
            f"Lines: {len(self.network.lines())}",
        ]
        if self.error_messages:
            lines.append("Problems found:")
            lines.extend(f"  - {message}" for message in self.error_messages)
        return "\n".join(lines)
