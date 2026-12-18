"""Data integrity checks for the subway network.

Checks performed:
    - Coverage: representative main lines are present in the dataset.
    - Connectivity: the network forms a single connected component.
    - Distance accuracy: distances are positive, plausible, and there are no duplicates.
"""

from typing import List

MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Alternative (official Chinese) names accepted for each main line.
LINE_ALIASES = {
    "Line 1": ("1号线",),
    "Line 2": ("2号线",),
    "Line 4": ("4号线", "4号线大兴"),
    "Line 5": ("5号线",),
    "Line 6": ("6号线",),
    "Line 8": ("8号线",),
    "Line 10": ("10号线",),
    "Line 13": ("13号线",),
    "Line 14": ("14号线",),
    "Line 15": ("15号线",),
    "Changping Line": ("昌平线",),
    "Yizhuang Line": ("亦庄线",),
    "Fangshan Line": ("房山线",),
    "Airport Line": ("机场线",),
}

MIN_DISTANCE_M = 50.0
MAX_DISTANCE_M = 10000.0
MAX_REPORTED_ITEMS = 10


class IntegrityChecker:
    """Runs integrity checks on a loaded DataManager.

    Attributes:
        coverage_ok: Result of the coverage check.
        connectivity_ok: Result of the connectivity check.
        distance_accuracy_ok: Result of the distance accuracy check.
        messages: Human-readable findings.
    """

    def __init__(self, manager) -> None:
        self.manager = manager
        self.coverage_ok = False
        self.connectivity_ok = False
        self.distance_accuracy_ok = False
        self.messages: List[str] = []

    @property
    def all_ok(self) -> bool:
        """True when all checks passed."""
        return self.coverage_ok and self.connectivity_ok and self.distance_accuracy_ok

    def run(self) -> bool:
        """Execute all checks and return True if every check passed."""
        self.messages = []
        self.coverage_ok = self._check_coverage()
        self.connectivity_ok = self._check_connectivity()
        self.distance_accuracy_ok = self._check_distance_accuracy()
        return self.all_ok

    def format(self) -> str:
        """Return a printable summary of the integrity check."""
        def flag(ok: bool) -> str:
            return "PASS" if ok else "FAIL"

        lines = [
            "Data integrity check",
            f"  Station coverage (main lines): {flag(self.coverage_ok)}",
            f"  Connectivity:                  {flag(self.connectivity_ok)}",
            f"  Distance accuracy:             {flag(self.distance_accuracy_ok)}",
        ]
        if self.messages:
            lines.append("Findings:")
            lines.extend(f"  - {message}" for message in self.messages)
        lines.append("Overall: " + ("PASS" if self.all_ok else "FAIL"))
        return "\n".join(lines)

    def _has_line(self, main_line: str) -> bool:
        if self.manager.find_line(main_line) is not None:
            return True
        return any(self.manager.find_line(alias) is not None
                   for alias in LINE_ALIASES.get(main_line, ()))

    def _check_coverage(self) -> bool:
        ok = True
        if not self.manager.station_to_number:
            self.messages.append("no stations are loaded")
            return False
        for main_line in MAIN_LINES:
            if not self._has_line(main_line):
                self.messages.append(f"main line '{main_line}' is missing from the dataset")
                ok = False
        for name, lines in self.manager.graph.station_lines.items():
            if not lines:
                self.messages.append(f"station '{name}' is not served by any line")
                ok = False
        return ok

    def _check_connectivity(self) -> bool:
        graph = self.manager.graph
        seen = set()
        components = []
        for start in graph.vertices():
            if start in seen:
                continue
            seen.add(start)
            stack = [start]
            count = 0
            while stack:
                vertex = stack.pop()
                count += 1
                for edge in graph.neighbors(vertex):
                    other = edge.other(vertex)
                    if other not in seen:
                        seen.add(other)
                        stack.append(other)
            components.append(count)
        if len(components) > 1:
            self.messages.append(
                f"network is split into {len(components)} disconnected components "
                f"(sizes: {sorted(components, reverse=True)[:MAX_REPORTED_ITEMS]})"
            )
            return False
        return True

    def _check_distance_accuracy(self) -> bool:
        ok = True
        problems = []
        seen_pairs = set()
        for edge in self.manager.graph.edges():
            name_a = self.manager.station_name(edge.source)
            name_b = self.manager.station_name(edge.dest)
            label = f"{name_a} - {name_b} ({edge.line})"
            if edge.distance != edge.distance or edge.distance <= 0:
                problems.append(f"non-positive distance on {label}: {edge.distance}")
                ok = False
            elif not (MIN_DISTANCE_M <= edge.distance <= MAX_DISTANCE_M):
                problems.append(f"implausible distance on {label}: {edge.distance} m")
                ok = False
            key = (frozenset((edge.source, edge.dest)), edge.line)
            if key in seen_pairs:
                problems.append(f"duplicate connection {label}")
                ok = False
            seen_pairs.add(key)
        for problem in problems[:MAX_REPORTED_ITEMS]:
            self.messages.append(problem)
        if len(problems) > MAX_REPORTED_ITEMS:
            self.messages.append(f"... and {len(problems) - MAX_REPORTED_ITEMS} more distance issues")
        return ok
