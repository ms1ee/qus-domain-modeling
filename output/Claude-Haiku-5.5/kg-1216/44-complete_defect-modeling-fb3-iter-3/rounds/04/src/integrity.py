"""Data integrity checks used by the --check_data command-line option."""

from collections import deque

# Representative main lines that must be present in the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible range for a distance between two adjacent stations, in meters.
MIN_DISTANCE_M = 50
MAX_DISTANCE_M = 10000


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks on a SubwayNetwork.

    Attributes:
        network: the checked SubwayNetwork.
        coverage_check_passed: result of the station/line coverage check.
        connection_check_passed: result of the connection integrity check.
        distance_check_passed: result of the distance accuracy check.
        problems: dict mapping check name -> list of problem descriptions.
    """

    def __init__(self, network):
        self.network = network
        self.coverage_check_passed = False
        self.connection_check_passed = False
        self.distance_check_passed = False
        self.problems = {"coverage": [], "connections": [], "distances": []}

    def check_coverage(self) -> bool:
        """Verify that all representative main lines are present and non-empty."""
        problems = []
        present = set(self.network.line_names())
        for line in MAIN_LINES:
            if line not in present:
                problems.append(f"main line '{line}' is missing from the dataset")
        if self.network.station_count == 0:
            problems.append("dataset contains no stations")
        self.problems["coverage"] = problems
        self.coverage_check_passed = not problems
        return self.coverage_check_passed

    def check_connections(self) -> bool:
        """Verify connection references, self-loops, duplicates, isolation and connectivity."""
        problems = []
        graph = self.network.graph
        for name in self.network.undeclared_stations:
            problems.append(f"connection references undeclared station '{name}'")
        for conn in self.network.invalid_connections:
            problems.append(f"connection {conn.get('source')} -> {conn.get('dest')} "
                            f"({conn.get('line')}) has an invalid distance")
        seen = set()
        for conn in self.network.connections():
            if conn["source"] == conn["dest"]:
                problems.append(f"connection is a self-loop at '{conn['source']}'")
                continue
            key = (frozenset((conn["source"], conn["dest"])), conn["line"])
            if key in seen:
                problems.append(f"duplicate connection {conn['source']} - {conn['dest']} "
                                f"on '{conn['line']}'")
            seen.add(key)

        numbers = graph.vertices()
        for number in numbers:
            if not graph.adjacent(number):
                problems.append(f"station '{self.network.name_of(number)}' has no connections")

        if numbers:
            visited = {numbers[0]}
            queue = deque([numbers[0]])
            while queue:
                current = queue.popleft()
                for edge in graph.adjacent(current):
                    nxt = edge.other(current)
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            if len(visited) != len(numbers):
                problems.append(f"network is disconnected: {len(numbers) - len(visited)} "
                                f"station(s) unreachable from '{self.network.name_of(numbers[0])}'")

        self.problems["connections"] = problems
        self.connection_check_passed = not problems
        return self.connection_check_passed

    def check_distances(self) -> bool:
        """Verify that every distance is numeric and within the plausible range."""
        problems = []
        for conn in self.network.connections():
            d = conn["distance"]
            label = f"{conn['source']} - {conn['dest']} ({conn['line']})"
            if isinstance(d, bool) or not isinstance(d, (int, float)):
                problems.append(f"{label}: distance is not numeric ({d!r})")
                continue
            if d < MIN_DISTANCE_M or d > MAX_DISTANCE_M:
                problems.append(f"{label}: distance {d} m is outside the plausible range "
                                f"[{MIN_DISTANCE_M}, {MAX_DISTANCE_M}]")
        self.problems["distances"] = problems
        self.distance_check_passed = not problems
        return self.distance_check_passed

    def run_all(self) -> bool:
        """Run all checks and return True only if every check passed."""
        coverage = self.check_coverage()
        connections = self.check_connections()
        distances = self.check_distances()
        return coverage and connections and distances

    def report(self) -> str:
        """Return a human-readable summary of the last check run."""
        lines = [
            "Data integrity check",
            f"  Coverage check:   {'PASS' if self.coverage_check_passed else 'FAIL'}",
            f"  Connection check: {'PASS' if self.connection_check_passed else 'FAIL'}",
            f"  Distance check:   {'PASS' if self.distance_check_passed else 'FAIL'}",
        ]
        for section in ("coverage", "connections", "distances"):
            for problem in self.problems.get(section, []):
                lines.append(f"  [{section}] {problem}")
        return "\n".join(lines)
