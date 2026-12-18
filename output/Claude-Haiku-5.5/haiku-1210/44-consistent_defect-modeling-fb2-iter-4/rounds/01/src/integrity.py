"""
Data integrity checks for the subway network.

Verifies station coverage of the main lines, connection consistency and
distance accuracy. Triggered by the --check_data command-line argument.
"""

# Representative stations that must exist for each main line.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["Pingguoyuan", "Tiananmen West"],
    "Line 2": ["Xizhimen", "Dongzhimen"],
    "Line 4": ["Beijing Zoo"],
    "Line 5": ["Songjiazhuang"],
    "Line 13": ["Xizhimen"],
}

MIN_REASONABLE_DISTANCE = 100     # meters
MAX_REASONABLE_DISTANCE = 6000    # meters


class IntegrityChecker:
    """Runs integrity checks against a loaded DataManager."""

    def __init__(self, manager):
        self.manager = manager
        self.last_check_passed = False
        self.errors = []
        self.warnings = []

    def run_all_checks(self):
        """Run every check; return True if no errors were found."""
        self.errors = []
        self.warnings = []
        self.check_station_coverage()
        self.check_connections()
        self.check_distances()
        self.check_station_lines()
        self.last_check_passed = not self.errors
        return self.last_check_passed

    def check_station_coverage(self):
        """Verify representative stations of the main lines are present."""
        manager = self.manager
        if not manager.station_to_number:
            self.errors.append("No stations loaded")
            return
        for line, stations in REPRESENTATIVE_STATIONS.items():
            for station in stations:
                if manager.number_of(station) is None:
                    self.errors.append(
                        f"Representative station '{station}' of {line} is missing")

    def check_connections(self):
        """Verify endpoints exist, lines are consistent and reverse links are present."""
        manager = self.manager
        seen = set()
        for record in manager.connection_records:
            src, dst, line = record["source"], record["dest"], record["line"]
            for endpoint in (src, dst):
                if manager.number_of(endpoint) is None:
                    self.errors.append(f"Connection endpoint '{endpoint}' is not a station")
                elif line not in manager.graph.station_lines.get(endpoint, []):
                    self.errors.append(
                        f"Station '{endpoint}' is not listed as serving '{line}'")
            key = (src, dst, line)
            if key in seen:
                self.warnings.append(f"Duplicate connection {src} -> {dst} on {line}")
            seen.add(key)

        for src, dst, line in seen:
            if (dst, src, line) not in seen:
                self.warnings.append(f"One-way connection without reverse: {src} -> {dst} ({line})")

        incident = set()
        for edge in manager.graph.edges():
            incident.add(edge.source)
            incident.add(edge.dest)
        for name, number in manager.station_to_number.items():
            if number not in incident:
                self.errors.append(f"Station '{name}' has no connections")

    def check_distances(self):
        """Verify distances are positive and within a plausible range."""
        for record in self.manager.connection_records:
            distance = record["distance"]
            label = f"{record['source']} -> {record['dest']} ({record['line']})"
            if distance <= 0:
                self.errors.append(f"Non-positive distance {distance} m on {label}")
            elif not MIN_REASONABLE_DISTANCE <= distance <= MAX_REASONABLE_DISTANCE:
                self.warnings.append(f"Unusual distance {distance} m on {label}")

    def check_station_lines(self):
        """Verify every station belongs to at least one line."""
        for name in self.manager.station_to_number:
            if not self.manager.graph.station_lines.get(name):
                self.errors.append(f"Station '{name}' is not assigned to any line")

    def summary_lines(self):
        """Return printable lines describing the check outcome."""
        lines = [f"Data integrity check: {'PASSED' if self.last_check_passed else 'FAILED'}",
                 f"Stations: {len(self.manager.station_to_number)}, "
                 f"connections: {len(self.manager.connection_records)}"]
        for error in self.errors:
            lines.append(f"  ERROR: {error}")
        for warning in self.warnings:
            lines.append(f"  WARNING: {warning}")
        return lines
