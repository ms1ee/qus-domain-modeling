"""Data integrity checks for the subway dataset."""
from network import NetworkError, SubwayNetwork

# Representative stations of the main lines used for coverage checks.
MAIN_LINE_REPRESENTATIVES = {
    "Line 1": ["苹果园", "四惠"],
    "Line 2": ["西直门", "建国门", "东直门"],
    "Line 4": ["圆明园", "北京大学东门"],
    "Line 5": ["宋家庄", "天坛东门"],
    "Line 6": ["海淀五路居", "北海北"],
    "Line 8": ["朱辛庄", "珠市口"],
    "Line 10": ["劲松", "巴沟"],
    "Line 13": ["西直门", "回龙观"],
    "Line 14": ["张郭庄"],
    "Line 15": ["俸伯", "望京东"],
    "Changping Line": ["西二旗"],
    "Yizhuang Line": ["亦庄火车站"],
    "Fangshan Line": ["郭公庄"],
    "Airport Line": ["T3航站楼"],
}

# Distances (meters) above this value are reported as suspicious.
MAX_REASONABLE_DISTANCE = 8000


class CheckReport:
    """Collects errors and warnings found by the integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, message):
        self.errors.append(message)

    def warning(self, message):
        self.warnings.append(message)

    @property
    def is_ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors


def check_data(data):
    """Run coverage, connection and distance checks on the raw dataset dict.

    Returns:
        CheckReport with errors and warnings.
    """
    report = CheckReport()
    if not isinstance(data, dict):
        report.error("dataset must be a JSON object")
        return report
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        report.error("dataset must contain 'stations' and 'connections' lists")
        return report

    # ----- station data -----
    station_lines = {}
    for index, station in enumerate(stations):
        if not isinstance(station, dict) or not str(station.get("name", "")).strip():
            report.error("station #%d has no valid name" % index)
            continue
        name = str(station["name"]).strip()
        if name in station_lines:
            report.warning("station '%s' is listed more than once" % name)
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not lines:
            report.error("station '%s' is not served by any line" % name)
            lines = []
        station_lines.setdefault(name, set()).update(str(line).strip() for line in lines)

    # ----- coverage of main lines -----
    for line, reps in MAIN_LINE_REPRESENTATIVES.items():
        for rep in reps:
            if rep not in station_lines:
                report.warning("representative station '%s' of %s is missing" % (rep, line))

    # ----- connection data -----
    valid_pairs = []
    pair_seen = set()
    connection_lines = set()
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            report.error("connection #%d is not an object" % index)
            continue
        src = str(conn.get("source", "")).strip()
        dst = str(conn.get("dest", "")).strip()
        line = str(conn.get("line", "")).strip()
        label = "connection #%d (%s - %s, %s)" % (index, src, dst, line)
        if src not in station_lines or dst not in station_lines:
            report.error("%s references an unknown station" % label)
            continue
        if src == dst:
            report.error("%s is a self-loop" % label)
            continue
        if line not in station_lines[src] or line not in station_lines[dst]:
            report.error("%s: line is not served by both endpoints" % label)
        dist = conn.get("distance")
        if isinstance(dist, bool) or not isinstance(dist, (int, float)):
            report.error("%s has a non-numeric distance" % label)
            continue
        if dist <= 0:
            report.error("%s has a non-positive distance (%s)" % (label, dist))
            continue
        if not isinstance(dist, int):
            report.warning("%s has a non-integer distance (%s)" % (label, dist))
        if dist > MAX_REASONABLE_DISTANCE:
            report.warning("%s has an unusually long distance (%s m)" % (label, dist))
        key = (frozenset((src, dst)), line)
        if key in pair_seen:
            report.warning("%s is duplicated" % label)
        pair_seen.add(key)
        valid_pairs.append((src, dst))
        connection_lines.add(line)
        station_lines[src].add(line)  # keep for line-coverage check below
        station_lines[dst].add(line)

    # Restore the set of lines actually declared by the stations for line checks.
    declared = {}
    for station in stations:
        if isinstance(station, dict) and station.get("name"):
            declared.setdefault(str(station["name"]).strip(), set()).update(
                str(x).strip() for x in station.get("lines", []))

    # ----- connectivity and isolated stations -----
    adjacency = {}
    for src, dst in valid_pairs:
        adjacency.setdefault(src, set()).add(dst)
        adjacency.setdefault(dst, set()).add(src)
    for name in declared:
        if name not in adjacency:
            report.warning("station '%s' has no connections" % name)
    if adjacency:
        start = sorted(adjacency)[0]
        seen = {start}
        stack = [start]
        while stack:
            node = stack.pop()
            for nxt in adjacency[node]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        unreachable = sorted(set(adjacency) - seen)
        if unreachable:
            report.warning("%d connected stations are not reachable from '%s', e.g. %s"
                           % (len(unreachable), start, ", ".join(unreachable[:5])))

    # ----- lines declared but without connections -----
    declared_lines = set()
    for lines in declared.values():
        declared_lines.update(lines)
    for line in sorted(declared_lines - connection_lines):
        report.warning("line '%s' has no connections" % line)

    # ----- graph-level consistency -----
    try:
        network = SubwayNetwork.from_data(data)
    except (NetworkError, KeyError, TypeError, ValueError) as exc:
        report.error("network cannot be built from the dataset: %s" % exc)
        return report
    for edge in network.graph.edges():
        if edge not in network.graph.adj(edge.source) or edge not in network.graph.adj(edge.dest):
            report.error("edge %r is not bidirectionally registered" % (edge,))
    return report


def format_check_report(report):
    """Return a human-readable text version of a CheckReport."""
    lines = ["Data integrity check"]
    lines.append("-" * 40)
    if not report.errors and not report.warnings:
        lines.append("No problems found.")
    for message in report.errors:
        lines.append("[ERROR] " + message)
    for message in report.warnings:
        lines.append("[WARN]  " + message)
    lines.append("-" * 40)
    status = "PASSED" if report.is_ok else "FAILED"
    lines.append("Result: %s (%d errors, %d warnings)"
                 % (status, len(report.errors), len(report.warnings)))
    return "\n".join(lines)
