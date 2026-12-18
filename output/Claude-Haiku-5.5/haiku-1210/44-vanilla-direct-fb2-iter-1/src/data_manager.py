"""Data integrity checks for the subway network."""
from collections import deque

from data_loader import save_subway_data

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

# Alternative names under which the same line may appear in the data.
LINE_ALIASES = {
    "Changping Line": ("昌平线",),
    "Yizhuang Line": ("亦庄线",),
    "Fangshan Line": ("房山线",),
    "Airport Line": ("机场线",),
}

MIN_PLAUSIBLE_DISTANCE = 50       # meters between adjacent stations
MAX_PLAUSIBLE_DISTANCE = 10000    # meters between adjacent stations


def _key(text):
    return "".join(str(text).split()).lower()


def _line_candidates(line):
    """Set of normalised names under which a required line may be stored."""
    names = [line] + list(LINE_ALIASES.get(line, ()))
    if line.startswith("Line ") and line[5:].isdigit():
        names.append(f"{line[5:]}号线")
    return {_key(name) for name in names}


class IntegrityReport:
    """Collects errors, warnings and informational messages of a check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def is_ok(self):
        """True if no errors were found."""
        return not self.errors

    def format(self):
        """Render the report as text."""
        lines = ["Data integrity check"]
        lines.append("-" * 60)
        for message in self.info:
            lines.append(f"[INFO]    {message}")
        for message in self.warnings:
            lines.append(f"[WARNING] {message}")
        for message in self.errors:
            lines.append(f"[ERROR]   {message}")
        if not (self.info or self.warnings or self.errors):
            lines.append("No issues found.")
        lines.append("-" * 60)
        lines.append(f"Result: {'PASSED' if self.is_ok else 'FAILED'} "
                     f"({len(self.errors)} error(s), {len(self.warnings)} warning(s))")
        return "\n".join(lines)


class DataManager:
    """Runs integrity checks and persists the network data."""

    def __init__(self, network):
        self.network = network

    def check_integrity(self) -> IntegrityReport:
        """Run all checks and return the resulting report."""
        report = IntegrityReport()
        self._check_coverage(report)
        self._check_connections(report)
        self._check_graph(report)
        report.info.append(
            f"Stations: {len(self.network.all_station_names())}, "
            f"lines: {len(self.network.all_lines())}, "
            f"connections: {len(self.network.connections)}, "
            f"transfer stations: {len(self.network.transfer_stations())}"
        )
        return report

    def save(self, path):
        """Write the current network data to a JSON file."""
        save_subway_data(self.network.to_dict(), path)

    def _check_coverage(self, report):
        """Verify that representative main lines are present and not empty."""
        if not self.network.all_station_names():
            report.errors.append("No stations are defined in the system")
            return
        available = {_key(line) for line in self.network.all_lines()}
        for required in REQUIRED_LINES:
            if not (_line_candidates(required) & available):
                report.warnings.append(f"Main line '{required}' is not present in the data")
        for line in self.network.all_lines():
            if len(self.network.line_station_names(line)) < 2:
                report.warnings.append(f"Line '{line}' has fewer than two stations")

    def _check_connections(self, report):
        """Verify endpoints, distances, line membership and duplicate consistency."""
        seen = {}
        for index, record in enumerate(self.network.connections, 1):
            src = record.get("source")
            dst = record.get("dest")
            line = record.get("line")
            distance = record.get("distance")
            label = f"connection #{index} ({src} - {dst}, {line})"

            if src == dst:
                report.errors.append(f"{label}: station connects to itself")

            for name in (src, dst):
                if not self.network.has_station(name):
                    report.errors.append(f"{label}: station '{name}' is not defined")
                elif line not in self.network.station_lines(name):
                    report.errors.append(
                        f"{label}: station '{name}' does not list line '{line}'"
                    )

            if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
                report.errors.append(f"{label}: distance {distance!r} is not a positive integer")
            elif distance < MIN_PLAUSIBLE_DISTANCE or distance > MAX_PLAUSIBLE_DISTANCE:
                report.warnings.append(
                    f"{label}: distance {distance} m is outside the plausible range "
                    f"[{MIN_PLAUSIBLE_DISTANCE}, {MAX_PLAUSIBLE_DISTANCE}] m"
                )

            if src is not None and dst is not None:
                key = (tuple(sorted((src, dst))), line)
                if key in seen and seen[key] != distance:
                    report.errors.append(
                        f"{label}: duplicated connection with inconsistent distances "
                        f"({seen[key]} m vs {distance} m)"
                    )
                seen.setdefault(key, distance)

    def _check_graph(self, report):
        """Verify adjacency symmetry, isolated stations, connectivity and name format."""
        graph = self.network.graph

        for u in graph.nodes():
            for edge in graph.adjacent(u):
                v = edge.other(u)
                if not any(other is edge for other in graph.adjacent(v)):
                    report.errors.append(
                        f"adjacency asymmetry between stations {u} and {v} on line {edge.line}"
                    )

        isolated = [
            name for name in self.network.all_station_names()
            if not graph.adjacent(self.network.number_of(name))
        ]
        if isolated:
            report.warnings.append(f"Stations without any connection: {', '.join(isolated[:10])}")

        nodes = graph.nodes()
        if nodes:
            start = nodes[0]
            seen = {start}
            queue = deque([start])
            while queue:
                u = queue.popleft()
                for edge in graph.adjacent(u):
                    v = edge.other(u)
                    if v not in seen:
                        seen.add(v)
                        queue.append(v)
            unreachable = [self.network.name_of(n) for n in nodes if n not in seen]
            if unreachable:
                report.warnings.append(
                    f"Network is not fully connected; {len(unreachable)} station(s) unreachable "
                    f"from '{self.network.name_of(start)}', e.g. {', '.join(unreachable[:5])}"
                )

        for name in self.network.all_station_names():
            if name != " ".join(name.split()):
                report.warnings.append(f"Station name '{name}' has irregular whitespace")
