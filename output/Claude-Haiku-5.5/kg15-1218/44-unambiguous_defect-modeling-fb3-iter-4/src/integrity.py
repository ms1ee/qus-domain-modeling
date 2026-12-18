"""Data integrity checks for the subway network (``--check_data``)."""

from collections import deque

# Main lines that should be represented in the dataset.
REPRESENTATIVE_LINES = (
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

# Distances above this value (meters) between adjacent stations look suspicious.
SUSPICIOUS_DISTANCE_M = 10000.0


class DataIntegrityChecker:
    """Runs coverage, connectivity and distance checks on a network.

    Attributes:
        last_check_result: Formatted report text from the most recent run.
    """

    def __init__(self, network):
        self.network = network
        self.errors = []
        self.warnings = []
        self.last_check_result = "NOT_CHECKED"

    def run_all(self) -> bool:
        """Run every check. Returns True when no errors were found."""
        self.errors = []
        self.warnings = []
        self.check_station_coverage()
        self.check_connections()
        self.check_distances()
        self.last_check_result = self.format_report()
        return not self.errors

    def check_station_coverage(self) -> None:
        """Verify that stations exist and main lines are represented."""
        net = self.network
        if not net.stations():
            self.errors.append("No stations are loaded")
            return
        available = set(net.lines())
        for line in REPRESENTATIVE_LINES:
            if line not in available:
                self.warnings.append(
                    f"Representative line '{line}' is not covered by the data"
                )
            elif not net.line_stations(line):
                self.warnings.append(f"Line '{line}' has no stations")
        for name in net.stations():
            if not net.lines_of(name):
                self.warnings.append(f"Station '{name}' has no line affiliation")

    def check_connections(self) -> None:
        """Verify connection endpoints, line consistency and graph connectivity."""
        net = self.network
        known = set(net.stations())
        pair_counts = {}
        for conn in net.connections:
            source, dest, line = conn["source"], conn["dest"], conn["line"]
            if source not in known or dest not in known:
                self.errors.append(
                    f"Connection {source} - {dest} references an unknown station"
                )
                continue
            if line not in net.lines_of(source) or line not in net.lines_of(dest):
                self.warnings.append(
                    f"Connection {source} - {dest} on '{line}': line not listed "
                    f"for both endpoints"
                )
            key = (frozenset((source, dest)), line)
            pair_counts[key] = pair_counts.get(key, 0) + 1
        for (pair, line), count in pair_counts.items():
            if count > 1:
                names = " - ".join(sorted(pair))
                self.warnings.append(
                    f"Duplicate connection {names} on '{line}' ({count} entries)"
                )

        graph = net.graph
        visited = set()
        component_sizes = []
        for node in graph.nodes():
            if node in visited:
                continue
            if not graph.adjacent(node):
                visited.add(node)
                self.warnings.append(
                    f"Station '{net.name_of(node)}' has no connections"
                )
                continue
            queue = deque([node])
            visited.add(node)
            size = 0
            while queue:
                current = queue.popleft()
                size += 1
                for edge in graph.adjacent(current):
                    nxt = edge.other(current)
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            component_sizes.append(size)
        if len(component_sizes) > 1:
            self.errors.append(
                f"Network is split into {len(component_sizes)} disconnected "
                f"components (sizes: {component_sizes})"
            )

    def check_distances(self) -> None:
        """Verify that every connection has a plausible positive distance."""
        for conn in self.network.connections:
            distance = conn["distance"]
            label = f"{conn['source']} - {conn['dest']} on '{conn['line']}'"
            if not isinstance(distance, (int, float)) or distance <= 0:
                self.errors.append(f"Invalid distance for {label}: {distance}")
            elif distance > SUSPICIOUS_DISTANCE_M:
                self.warnings.append(
                    f"Unusually long distance for {label}: {distance:.0f} m"
                )

    def format_report(self) -> str:
        """Return a human-readable summary of the last run."""
        lines = ["Data integrity check:"]
        lines.append(f"  Stations: {len(self.network.stations())}")
        lines.append(f"  Connections: {len(self.network.connections)}")
        lines.append(f"  Errors: {len(self.errors)}")
        for message in self.errors:
            lines.append(f"    [ERROR] {message}")
        lines.append(f"  Warnings: {len(self.warnings)}")
        for message in self.warnings:
            lines.append(f"    [WARN] {message}")
        lines.append("  Result: " + ("PASSED" if not self.errors else "FAILED"))
        return "\n".join(lines)
