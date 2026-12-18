"""Data integrity checks for the subway dataset (triggered by ``--check_data``)."""

from typing import Dict, List, Set

from subway_network import SubwayNetwork

REQUIRED_MAIN_LINES = [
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
]
MIN_REASONABLE_DISTANCE_M = 200
MAX_REASONABLE_DISTANCE_M = 5000


class IntegrityReport:
    """Collects errors, warnings and informational messages of a data check."""

    def __init__(self) -> None:
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.info: List[str] = []

    @property
    def ok(self) -> bool:
        """True if no errors were found (warnings are allowed)."""
        return not self.errors

    def format(self) -> str:
        """Return a human-readable report."""
        lines = ["Data integrity check"]
        lines.append(f"  Errors:   {len(self.errors)}")
        lines.append(f"  Warnings: {len(self.warnings)}")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARN]  {message}")
        for message in self.info:
            lines.append(f"  [OK]    {message}")
        lines.append("Result: PASSED" if self.ok else "Result: FAILED")
        return "\n".join(lines)


def check_network(network: SubwayNetwork, data: dict) -> IntegrityReport:
    """Run all integrity checks and return the resulting report.

    Checks performed:
        1. Coverage of representative main lines.
        2. Station records and connection integrity (references, duplicates, self-loops).
        3. Connectivity of each line.
        4. Accuracy (plausibility) of distances.
    """
    report = IntegrityReport()
    _check_coverage(network, report)
    _check_raw_records(data, report)
    _check_isolated_stations(network, report)
    _check_line_connectivity(network, report)
    _check_distances(network, data, report)
    return report


def _check_coverage(network: SubwayNetwork, report: IntegrityReport) -> None:
    for line in REQUIRED_MAIN_LINES:
        stations = network.lines.get(line, [])
        if not stations:
            report.warnings.append(f"main line '{line}' has no stations in the dataset")
        else:
            report.info.append(f"main line '{line}' covered by {len(stations)} stations")


def _check_raw_records(data: dict, report: IntegrityReport) -> None:
    raw_stations: Dict[str, Set[str]] = {}
    for entry in data.get("stations", []):
        if not isinstance(entry, dict) or not str(entry.get("name", "")).strip():
            report.errors.append(f"station record without a name: {entry!r}")
            continue
        name = str(entry["name"]).strip()
        if name in raw_stations:
            report.warnings.append(f"duplicate station record '{name}'")
        raw_stations.setdefault(name, set()).update(
            str(line).strip() for line in (entry.get("lines") or [])
        )

    seen_pairs: Set[frozenset] = set()
    for index, conn in enumerate(data.get("connections", [])):
        if not isinstance(conn, dict):
            report.errors.append(f"connection #{index} is not an object")
            continue
        source = str(conn.get("source", "")).strip()
        dest = str(conn.get("dest", "")).strip()
        line = str(conn.get("line", "")).strip()
        if not source or not dest or not line:
            report.errors.append(f"connection #{index} is missing source, dest or line")
            continue
        if source == dest:
            report.errors.append(f"connection #{index} connects '{source}' to itself")
            continue
        for name in (source, dest):
            if name not in raw_stations:
                report.warnings.append(f"connection references unlisted station '{name}'")
            elif line not in raw_stations[name]:
                report.warnings.append(f"station '{name}' is not listed on line '{line}'")
        pair = frozenset((source, dest))
        if pair in seen_pairs:
            report.warnings.append(f"duplicate connection between '{source}' and '{dest}'")
        seen_pairs.add(pair)


def _check_isolated_stations(network: SubwayNetwork, report: IntegrityReport) -> None:
    for name in network.stations():
        number = network.station_to_number[name]
        if not network.graph.adjacent(number):
            report.warnings.append(f"station '{name}' has no connections")


def _check_line_connectivity(network: SubwayNetwork, report: IntegrityReport) -> None:
    for line in network.line_names():
        parent: Dict[int, int] = {}

        def find(x: int) -> int:
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        edges = [edge for edge in network.graph.edges() if edge.line == line]
        for edge in edges:
            ra, rb = find(edge.source), find(edge.dest)
            if ra != rb:
                parent[ra] = rb
        if not edges:
            continue
        components = {find(node) for edge in edges for node in (edge.source, edge.dest)}
        if len(components) > 1:
            report.warnings.append(f"line '{line}' is split into {len(components)} disconnected segments")
        else:
            report.info.append(f"line '{line}' is connected")


def _check_distances(network: SubwayNetwork, data: dict, report: IntegrityReport) -> None:
    for index, conn in enumerate(data.get("connections", [])):
        if not isinstance(conn, dict):
            continue
        raw = conn.get("distance")
        if isinstance(raw, bool) or not isinstance(raw, int):
            report.errors.append(f"connection #{index} has a non-integer distance: {raw!r}")
        elif raw <= 0:
            report.errors.append(f"connection #{index} has a non-positive distance: {raw}")
        elif not MIN_REASONABLE_DISTANCE_M <= raw <= MAX_REASONABLE_DISTANCE_M:
            report.warnings.append(
                f"connection #{index} distance {raw} m is outside the expected range "
                f"{MIN_REASONABLE_DISTANCE_M}-{MAX_REASONABLE_DISTANCE_M} m"
            )
    if not report.errors:
        report.info.append(f"distance data checked for {network.graph.num_edges()} connections")
