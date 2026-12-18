"""Data integrity checks and persistence helpers for the subway dataset."""

from collections import deque

from data_loader import DATA_FILE_PATH, save_subway_data
from subway_network import clean_text, is_valid_distance

# Representative stations used for coverage checks of the main lines.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "西单", "天安门东"],
    "Line 2": ["西直门", "建国门", "东直门"],
    "Line 4": ["安河桥北", "海淀黄庄"],
    "Line 5": ["宋家庄", "天坛东门"],
    "Line 10": ["慈寿寺", "国贸"],
    "Line 13": ["西直门", "回龙观"],
}

# Main lines that should be present in the dataset.
EXPECTED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Distances outside this range (meters) are reported as suspicious.
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


class IntegrityReport:
    """Collects errors, warnings and informational notes from integrity checks."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.notes = []

    def error(self, message):
        self.errors.append(message)

    def warning(self, message):
        self.warnings.append(message)

    def note(self, message):
        self.notes.append(message)

    def is_ok(self):
        """Return True if no errors were recorded (warnings are allowed)."""
        return not self.errors

    def format_text(self):
        """Render the report as human-readable text."""
        lines = ["Data integrity check report", "=" * 40]
        lines.extend(self.notes)
        lines.append(f"Errors: {len(self.errors)}")
        lines.extend(f"  [ERROR] {msg}" for msg in self.errors)
        lines.append(f"Warnings: {len(self.warnings)}")
        lines.extend(f"  [WARN] {msg}" for msg in self.warnings)
        lines.append("Result: PASSED" if self.is_ok() else "Result: FAILED")
        return "\n".join(lines)


def check_data_integrity(network):
    """Run coverage, connection and distance checks on a ``SubwayNetwork``.

    Returns:
        IntegrityReport: The collected findings.
    """
    report = IntegrityReport()
    raw = network.data
    stations = raw.get("stations", [])
    connections = raw.get("connections", [])
    station_names = set(network.station_to_number)

    report.note(f"Stations: {len(station_names)}, connections: {len(connections)}, "
                f"lines: {len(network.lines)}")
    if not station_names:
        report.error("No stations found in the dataset")

    # 1. Station data coverage.
    for line, reps in REPRESENTATIVE_STATIONS.items():
        for name in reps:
            if name not in station_names:
                report.warning(f"Representative station '{name}' of {line} is not in the dataset")
    present_lines = set(network.line_names())
    for line in EXPECTED_LINES:
        if line not in present_lines:
            report.warning(f"Main line '{line}' is not covered by the dataset")
    for index, reason in network.invalid_connections:
        report.error(f"connection #{index} was skipped by the network model: {reason}")

    # 2. Connection integrity and distance accuracy.
    seen = set()
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            report.error(f"connection #{index}: entry is not an object")
            continue
        src = clean_text(conn.get("source"))
        dst = clean_text(conn.get("dest"))
        line = clean_text(conn.get("line"))
        distance = conn.get("distance")
        label = f"connection #{index} ({src} -> {dst}, {line})"

        if not src or not dst or not line:
            report.error(f"{label}: missing source, dest or line")
            continue
        if src not in station_names:
            report.error(f"{label}: unknown source station '{src}'")
        if dst not in station_names:
            report.error(f"{label}: unknown destination station '{dst}'")
        if src == dst:
            report.error(f"{label}: connection links a station to itself")
            continue
        if src in station_names and dst in station_names:
            if line not in network.lines_of_station(src) or line not in network.lines_of_station(dst):
                report.error(f"{label}: line '{line}' is not served by both endpoint stations")

        key = (frozenset((src, dst)), line)
        if key in seen:
            report.error(f"{label}: duplicate connection")
        seen.add(key)

        if not is_valid_distance(distance):
            report.error(f"{label}: distance {distance!r} is not a positive number")
        elif not (MIN_REASONABLE_DISTANCE_M <= distance <= MAX_REASONABLE_DISTANCE_M):
            report.warning(f"{label}: distance {distance} m is outside the expected range "
                           f"[{MIN_REASONABLE_DISTANCE_M}, {MAX_REASONABLE_DISTANCE_M}]")

    # 3. Isolated stations.
    for name in sorted(station_names):
        number = network.station_to_number[name]
        if not network.graph.adj(number):
            report.warning(f"Station '{name}' has no connections")

    # 4. Network connectivity (breadth-first search from the first station).
    vertices = network.graph.vertices()
    if vertices:
        start = vertices[0]
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for edge in network.graph.adj(current):
                nxt = edge.other(current)
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        unreachable = [network.get_station_name(v) for v in vertices if v not in visited]
        if unreachable:
            sample = ", ".join(unreachable[:10])
            report.error(f"{len(unreachable)} station(s) are not connected to the main network: {sample}")
        else:
            report.note("Connectivity: all stations are reachable from each other")

    return report


def export_network(network, path=DATA_FILE_PATH):
    """Persist the current (possibly updated) network data to a JSON file."""
    save_subway_data(network.data, path)
