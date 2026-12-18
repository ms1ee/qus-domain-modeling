"""Data integrity checks: station coverage, connection integrity and distance accuracy."""

from collections import defaultdict

REQUIRED_MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations that should be present for the main lines.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan", "Xidan"),
    "Line 2": ("Xizhimen", "Dongzhimen"),
}

# Plausible range for distances between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 10000


class CheckReport:
    """Collects errors and warnings produced by check_data."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_text(self) -> str:
        lines = ["Data integrity check report", "=" * 40]
        lines.extend(f"[INFO]    {m}" for m in self.info)
        lines.extend(f"[WARNING] {m}" for m in self.warnings)
        lines.extend(f"[ERROR]   {m}" for m in self.errors)
        status = "PASSED" if self.ok else "FAILED"
        lines.append("-" * 40)
        lines.append(f"Result: {status} ({len(self.errors)} errors, {len(self.warnings)} warnings)")
        return "\n".join(lines)


def _check_coverage(data, report):
    station_lines = defaultdict(set)
    for st in data["stations"]:
        for line in st.get("lines", []):
            station_lines[line].add(st["name"])
    names = {st["name"] for st in data["stations"]}

    for line in REQUIRED_MAIN_LINES:
        if not station_lines.get(line):
            report.warnings.append(f"Main line '{line}' has no stations in the dataset")
        else:
            report.info.append(f"Line '{line}' covers {len(station_lines[line])} stations")
    for line, reps in REPRESENTATIVE_STATIONS.items():
        for rep in reps:
            if rep not in names:
                report.warnings.append(f"Representative station '{rep}' of {line} is missing")


def _check_connections(data, report):
    names = {st["name"] for st in data["stations"]}
    lines_of = defaultdict(set)
    for st in data["stations"]:
        for line in st.get("lines", []):
            lines_of[st["name"]].add(line)

    seen = set()
    directed = {}
    line_edges = defaultdict(list)
    for idx, conn in enumerate(data["connections"]):
        for key in ("source", "dest", "distance", "line"):
            if key not in conn:
                report.errors.append(f"Connection #{idx} is missing field '{key}'")
                break
        else:
            src, dst, dist, line = conn["source"], conn["dest"], conn["distance"], conn["line"]
            if src not in names:
                report.errors.append(f"Connection #{idx}: unknown source station '{src}'")
            if dst not in names:
                report.errors.append(f"Connection #{idx}: unknown destination station '{dst}'")
            if isinstance(dist, bool) or not isinstance(dist, (int, float)) or dist <= 0:
                report.errors.append(f"Connection {src} -> {dst} has invalid distance {dist!r}")
            elif not (MIN_PLAUSIBLE_DISTANCE <= dist <= MAX_PLAUSIBLE_DISTANCE):
                report.warnings.append(
                    f"Connection {src} -> {dst} ({line}) distance {dist} m is outside the plausible range"
                )
            key = (src, dst, line)
            if key in seen:
                report.errors.append(f"Duplicate connection {src} -> {dst} on {line}")
            seen.add(key)
            directed[(src, dst, line)] = dist
            if src in lines_of and dst in lines_of:
                if line not in lines_of[src] or line not in lines_of[dst]:
                    report.warnings.append(
                        f"Connection {src} -> {dst} on '{line}': endpoints are not both served by this line"
                    )
            if src in names and dst in names:
                line_edges[line].append((src, dst))

    # Bidirectional consistency and distance accuracy.
    for (src, dst, line), dist in directed.items():
        reverse = directed.get((dst, src, line))
        if reverse is None:
            report.warnings.append(f"No reverse connection for {src} -> {dst} on '{line}'")
        elif reverse != dist:
            report.warnings.append(
                f"Distance mismatch for {src} <-> {dst} on '{line}': {dist} m vs {reverse} m"
            )

    # Each line should form a single connected chain.
    for line, pairs in line_edges.items():
        adjacency = defaultdict(set)
        for a, b in pairs:
            adjacency[a].add(b)
            adjacency[b].add(a)
        start = next(iter(adjacency))
        visited = {start}
        stack = [start]
        while stack:
            node = stack.pop()
            for nxt in adjacency[node]:
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        if len(visited) != len(adjacency):
            report.warnings.append(f"Line '{line}' is not a single connected chain of stations")


def check_data(data) -> CheckReport:
    """Run all integrity checks on the dataset and return a CheckReport."""
    report = CheckReport()
    if not isinstance(data, dict) or not isinstance(data.get("stations"), list) \
            or not isinstance(data.get("connections"), list):
        report.errors.append("Dataset must contain 'stations' and 'connections' lists")
        return report

    names = [st.get("name") for st in data["stations"]]
    if len(set(names)) != len(names):
        report.errors.append("Duplicate station names found")
    for st in data["stations"]:
        if not st.get("lines"):
            report.warnings.append(f"Station '{st.get('name')}' has no lines")

    report.info.append(f"{len(names)} stations, {len(data['connections'])} connections")
    _check_coverage(data, report)
    _check_connections(data, report)
    return report
