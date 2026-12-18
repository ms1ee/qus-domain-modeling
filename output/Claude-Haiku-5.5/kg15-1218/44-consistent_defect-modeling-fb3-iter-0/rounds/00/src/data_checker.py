"""Data integrity checks for the subway network (triggered by --check_data)."""

# Main lines that the dataset is expected to cover.
MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Distance sanity bounds in meters for adjacent stations.
MIN_REASONABLE_DISTANCE_M = 50
MAX_REASONABLE_DISTANCE_M = 8000


def _norm(text):
    return "".join(str(text).split()).lower()


class DataIntegrityChecker:
    """Runs integrity checks against a SubwayNetwork and collects issues.

    Supported rules: 'coverage', 'connections', 'distances'.
    """

    RULES = {
        "coverage": "check_coverage",
        "connections": "check_connections",
        "distances": "check_distances",
    }

    def __init__(self, network, check_rules=None):
        self.network = network
        rules = list(check_rules) if check_rules else list(self.RULES)
        unknown = [rule for rule in rules if rule not in self.RULES]
        if unknown:
            raise ValueError(f"Unknown check rules: {unknown}")
        self.check_rules = rules
        self.issues = []

    def run(self):
        """Run all configured checks and return the list of (level, message) issues."""
        self.issues = []
        for rule in self.check_rules:
            getattr(self, self.RULES[rule])()
        return list(self.issues)

    def _error(self, message):
        self.issues.append(("ERROR", message))

    def _warning(self, message):
        self.issues.append(("WARNING", message))

    def errors(self):
        return [msg for level, msg in self.issues if level == "ERROR"]

    def warnings(self):
        return [msg for level, msg in self.issues if level == "WARNING"]

    def has_errors(self):
        return bool(self.errors())

    def check_coverage(self):
        """Verify that the representative main lines are present and stations are assigned."""
        data = self.network.data
        if not data["stations"]:
            self._error("No stations found in the dataset")
            return
        known_lines = {_norm(line) for line in self.network.lines}
        for line in MAIN_LINES:
            if _norm(line) not in known_lines:
                self._warning(f"Main line '{line}' is not covered by the dataset")
        for station in data["stations"]:
            if not station.get("lines"):
                self._warning(f"Station '{station['name']}' has no line assignment")

    def check_connections(self):
        """Verify connection endpoints, duplicates, reverse links and network connectivity."""
        data = self.network.data
        station_names = {station["name"] for station in data["stations"]}
        station_lines = self.network.graph.station_lines

        seen = set()
        for conn in data["connections"]:
            src, dst, line = conn["source"], conn["dest"], conn["line"]
            if src not in station_names:
                self._error(f"Connection references unknown station '{src}'")
            if dst not in station_names:
                self._error(f"Connection references unknown station '{dst}'")
            if src == dst:
                self._error(f"Self-loop connection at station '{src}'")
            if (src, dst) in seen:
                self._error(f"Duplicate connection '{src}' -> '{dst}'")
            seen.add((src, dst))
            for name in (src, dst):
                if line not in station_lines.get(name, []):
                    self._warning(
                        f"Station '{name}' is not listed as serving line '{line}'"
                    )

        for src, dst in sorted(seen):
            if (dst, src) not in seen:
                self._warning(f"Missing reverse connection '{dst}' -> '{src}'")

        graph = self.network.graph
        numbers = list(self.network.number_to_station)
        if numbers:
            neighbours = {number: set() for number in numbers}
            for number in numbers:
                for edge in graph.adjacent(number):
                    neighbours[number].add(edge.dest)
                    neighbours[edge.dest].add(number)
            start = numbers[0]
            visited = {start}
            stack = [start]
            while stack:
                current = stack.pop()
                for nxt in neighbours[current]:
                    if nxt not in visited:
                        visited.add(nxt)
                        stack.append(nxt)
            for number in numbers:
                if number not in visited:
                    self._error(
                        f"Station '{self.network.number_to_station[number]}' is not connected to the network"
                    )

    def check_distances(self):
        """Verify distance values are positive and plausible, and reverse distances agree."""
        distances = {}
        for conn in self.network.data["connections"]:
            value = conn["distance"]
            src, dst = conn["source"], conn["dest"]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                self._error(f"Invalid distance {value!r} for '{src}' -> '{dst}'")
                continue
            if value < MIN_REASONABLE_DISTANCE_M or value > MAX_REASONABLE_DISTANCE_M:
                self._warning(
                    f"Suspicious distance {value} m for '{src}' -> '{dst}'"
                )
            distances[(src, dst)] = value

        for (src, dst), value in distances.items():
            reverse = distances.get((dst, src))
            if reverse is not None and reverse != value:
                self._warning(
                    f"Distance mismatch between '{src}' -> '{dst}' ({value} m) "
                    f"and '{dst}' -> '{src}' ({reverse} m)"
                )

    def format_report(self):
        """Return a human-readable report of the check results."""
        lines = ["=== Data Integrity Check ==="]
        lines.append(f"Rules: {', '.join(self.check_rules)}")
        if not self.issues:
            lines.append("No issues found.")
        for level, message in self.issues:
            lines.append(f"[{level}] {message}")
        error_count = len(self.errors())
        warning_count = len(self.warnings())
        lines.append(f"Errors: {error_count}, Warnings: {warning_count}")
        lines.append("Result: FAILED" if error_count else "Result: PASSED")
        return "\n".join(lines)
