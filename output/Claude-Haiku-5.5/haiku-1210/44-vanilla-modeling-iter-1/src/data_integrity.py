"""Data integrity checks for the subway network.

Checks station coverage of the main lines, connection consistency, distance
accuracy and graph connectivity. Used by the ``--check_data`` option.
"""

from collections import deque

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

# Adjacent stations further apart than this are reported as suspicious.
MAX_PLAUSIBLE_DISTANCE_METERS = 5000


class DataIntegrityChecker:
    """Runs integrity checks and produces a textual report.

    Attributes:
        passed: True if no errors were found (warnings do not fail the check).
        report: Human-readable report text.
    """

    def __init__(self):
        self.passed = False
        self.report = ""

    def run(self, network) -> bool:
        """Execute all checks against ``network`` and return ``passed``."""
        errors = []
        warnings = []
        raw = network.raw_data
        self._check_coverage(network, errors, warnings)
        self._check_connections(network, raw, errors, warnings)
        self._check_distances(raw, errors, warnings)
        self._check_connectivity(network, errors, warnings)

        self.passed = not errors
        lines = [
            "Beijing Subway data integrity check",
            f"Stations: {len(network.stations)}, Lines: {len(network.lines)}, "
            f"Connections: {len(raw.get('connections', []))}",
            "",
            f"Errors ({len(errors)}):",
        ]
        lines += [f"  [ERROR] {message}" for message in errors] or ["  none"]
        lines += ["", f"Warnings ({len(warnings)}):"]
        lines += [f"  [WARN] {message}" for message in warnings] or ["  none"]
        lines += ["", f"Result: {'PASSED' if self.passed else 'FAILED'}"]
        self.report = "\n".join(lines)
        return self.passed

    def _check_coverage(self, network, errors, warnings) -> None:
        if not network.stations:
            errors.append("No stations found in the dataset")
        for line in MAIN_LINES:
            if line not in network.lines:
                errors.append(f"Main line '{line}' is missing from the network data")
            elif len(network.lines[line].station_sequence) < 2:
                warnings.append(f"Main line '{line}' has fewer than two stations")

    def _check_connections(self, network, raw, errors, warnings) -> None:
        seen = set()
        for conn in raw.get("connections", []):
            source = conn.get("source")
            dest = conn.get("dest")
            line = conn.get("line")
            if source not in network.stations:
                errors.append(f"Connection references unknown station '{source}'")
                continue
            if dest not in network.stations:
                errors.append(f"Connection references unknown station '{dest}'")
                continue
            if source == dest:
                errors.append(f"Connection links station '{source}' to itself")
                continue
            for name in (source, dest):
                if line not in network.stations[name].lines:
                    warnings.append(f"Line '{line}' is not listed for station '{name}'")
            key = (frozenset((source, dest)), line)
            if key in seen:
                warnings.append(f"Duplicate connection {source} - {dest} on '{line}'")
            seen.add(key)

    def _check_distances(self, raw, errors, warnings) -> None:
        for conn in raw.get("connections", []):
            distance = conn.get("distance")
            label = f"{conn.get('source')} - {conn.get('dest')}"
            if isinstance(distance, bool) or not isinstance(distance, (int, float)):
                errors.append(f"Distance for {label} is not numeric")
            elif distance <= 0:
                errors.append(f"Distance for {label} must be positive, got {distance}")
            elif distance > MAX_PLAUSIBLE_DISTANCE_METERS:
                warnings.append(f"Distance for {label} is unusually large ({distance} m)")

    def _check_connectivity(self, network, errors, warnings) -> None:
        graph = network.graph
        names = list(network.stations)
        if not names:
            return
        isolated = [name for name in names if not graph.adjacent(network.number_of(name))]
        for name in isolated[:10]:
            warnings.append(f"Station '{name}' has no connections")
        if len(isolated) > 10:
            warnings.append(f"{len(isolated) - 10} more stations have no connections")

        start = network.number_of(names[0])
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbour, _ in graph.neighbors(current):
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
        unreachable = [name for name in names if network.number_of(name) not in visited]
        if unreachable:
            warnings.append(
                f"{len(unreachable)} station(s) are not connected to the main network "
                f"(e.g. {', '.join(unreachable[:5])})"
            )
