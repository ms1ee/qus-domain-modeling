"""Data integrity checks for the subway dataset."""

from collections import deque

# Main lines that must be represented in the dataset.
REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
# Minimum number of stations expected on each main line (below this: warning).
MIN_STATIONS_PER_MAIN_LINE = 2
# Plausible inter-station distance range in meters (outside: warning).
DISTANCE_MIN_M = 100
DISTANCE_MAX_M = 10_000


class IntegrityChecker:
    """Runs data integrity checks against a DataManager.

    Attributes:
        passed: True if no errors were found.
        error_messages: list of error strings.
        warnings: list of warning strings.
    """

    def __init__(self, manager):
        self.manager = manager
        self.passed = True
        self.error_messages = []
        self.warnings = []

    def run(self):
        """Run all checks and return True if the data passed."""
        self.error_messages = []
        self.warnings = []
        data = self.manager.raw
        stations = data.get("stations", [])
        connections = data.get("connections", [])

        self._check_station_records(stations)
        self._check_coverage()
        self._check_connections(stations, connections)
        self._check_distances(connections)
        self._check_connectivity()

        self.passed = not self.error_messages
        return self.passed

    def report_lines(self):
        """Return human-readable lines summarizing the check results."""
        lines = ["Data integrity check: " + ("PASSED" if self.passed else "FAILED")]
        for msg in self.error_messages:
            lines.append(f"  ERROR: {msg}")
        for msg in self.warnings:
            lines.append(f"  WARNING: {msg}")
        lines.append(f"  {len(self.error_messages)} error(s), {len(self.warnings)} warning(s)")
        return lines

    # ----- individual checks -----------------------------------------------
    def _check_station_records(self, stations):
        """Check station records for missing names, duplicates and empty line lists."""
        seen = set()
        for idx, st in enumerate(stations):
            name = st.get("name")
            if not name:
                self.error_messages.append(f"station record #{idx} has no name")
                continue
            if name in seen:
                self.error_messages.append(f"duplicate station name '{name}'")
            seen.add(name)
            if not st.get("lines"):
                self.warnings.append(f"station '{name}' has no line information")

    def _check_coverage(self):
        """Verify that every required main line is covered by stations."""
        counts = {line: 0 for line in REQUIRED_MAIN_LINES}
        for lines in self.manager.graph.station_lines.values():
            for line in lines:
                if line in counts:
                    counts[line] += 1
        for line in REQUIRED_MAIN_LINES:
            if counts[line] == 0:
                self.error_messages.append(f"main line '{line}' has no stations in the dataset")
            elif counts[line] < MIN_STATIONS_PER_MAIN_LINE:
                self.warnings.append(
                    f"main line '{line}' has only {counts[line]} station(s)")

    def _check_connections(self, stations, connections):
        """Check that connections reference known stations and served lines."""
        raw_lines = {st.get("name"): set(st.get("lines", [])) for st in stations}
        seen_pairs = set()
        for idx, conn in enumerate(connections):
            src = conn.get("source")
            dst = conn.get("dest")
            line = conn.get("line")
            if src not in raw_lines:
                self.error_messages.append(
                    f"connection #{idx}: source station '{src}' is not in station data")
            if dst not in raw_lines:
                self.error_messages.append(
                    f"connection #{idx}: destination station '{dst}' is not in station data")
            if src == dst:
                self.error_messages.append(
                    f"connection #{idx}: station '{src}' connects to itself")
            if src in raw_lines and line not in raw_lines[src]:
                self.error_messages.append(
                    f"connection #{idx}: line '{line}' is not served by station '{src}'")
            if dst in raw_lines and line not in raw_lines[dst]:
                self.error_messages.append(
                    f"connection #{idx}: line '{line}' is not served by station '{dst}'")
            key = (frozenset((src, dst)), line)
            if key in seen_pairs:
                self.warnings.append(
                    f"duplicate connection between '{src}' and '{dst}' on '{line}'")
            seen_pairs.add(key)

    def _check_distances(self, connections):
        """Check that distances are positive integers within a plausible range."""
        for idx, conn in enumerate(connections):
            dist = conn.get("distance")
            if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
                self.error_messages.append(
                    f"connection #{idx}: distance {dist!r} is not a positive integer")
                continue
            if dist < DISTANCE_MIN_M or dist > DISTANCE_MAX_M:
                self.warnings.append(
                    f"connection #{idx}: distance {dist} m is outside the expected range "
                    f"[{DISTANCE_MIN_M}, {DISTANCE_MAX_M}] m")

    def _check_connectivity(self):
        """Check that the network is connected and no station is isolated."""
        graph = self.manager.graph
        nodes = graph.nodes()
        if not nodes:
            self.error_messages.append("network contains no stations")
            return
        for node in nodes:
            if not graph.adjacent(node):
                self.warnings.append(
                    f"station '{self.manager.number_to_name[node]}' has no connections")
        visited = {nodes[0]}
        queue = deque([nodes[0]])
        while queue:
            node = queue.popleft()
            for edge in graph.adjacent(node):
                nxt = edge.other(node)
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        unreachable = len(nodes) - len(visited)
        if unreachable:
            self.error_messages.append(
                f"network is disconnected: {unreachable} station(s) unreachable "
                f"from '{self.manager.number_to_name[nodes[0]]}'")
