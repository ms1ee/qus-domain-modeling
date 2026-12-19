"""Data integrity checks for the subway dataset (used by ``--check_data``)."""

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

# Plausible range of a single inter-station distance, in meters.
MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


class IntegrityReport:
    """Collects errors, warnings and informational messages of a check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self):
        """True when no errors were found."""
        return not self.errors

    def render(self):
        """Return a human-readable text report."""
        lines = [f"Data integrity check: {'PASSED' if self.ok else 'FAILED'}"]
        for message in self.info:
            lines.append(f"  [info]    {message}")
        for message in self.warnings:
            lines.append(f"  [warning] {message}")
        for message in self.errors:
            lines.append(f"  [error]   {message}")
        lines.append(
            f"Summary: {len(self.errors)} error(s), {len(self.warnings)} warning(s)"
        )
        return "\n".join(lines)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def check_data(data):
    """Run station coverage, connection integrity and distance accuracy checks.

    Args:
        data: Raw dataset dict with ``stations`` and ``connections`` lists.

    Returns:
        IntegrityReport: The collected findings.
    """
    report = IntegrityReport()
    if not isinstance(data, dict):
        report.errors.append("Dataset must be a JSON object")
        return report

    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        report.errors.append("'stations' must be a list")
        return report
    if not isinstance(connections, list):
        report.errors.append("'connections' must be a list")
        return report

    # --- Station data -------------------------------------------------
    names = set()
    station_lines = {}
    for index, station in enumerate(stations):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str):
            report.errors.append(f"Station #{index} has no valid name")
            continue
        name = station["name"].strip()
        if not name:
            report.errors.append(f"Station #{index} has an empty name")
            continue
        if name in names:
            report.errors.append(f"Duplicate station name '{name}'")
            continue
        names.add(name)
        lines = station.get("lines")
        if not isinstance(lines, list) or not lines:
            report.errors.append(f"Station '{name}' is not assigned to any line")
            station_lines[name] = set()
        else:
            station_lines[name] = {str(line).strip() for line in lines}
    report.info.append(f"{len(names)} station(s) loaded")

    all_lines = set()
    for lines in station_lines.values():
        all_lines.update(lines)

    # --- Connection data ----------------------------------------------
    connected = set()
    conn_keys = set()
    conn_lines = set()
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict):
            report.errors.append(f"Connection #{index} is not an object")
            continue
        src = conn.get("source")
        dst = conn.get("dest")
        dist = conn.get("distance")
        line = conn.get("line")
        if src not in names:
            report.errors.append(f"Connection #{index}: unknown source station '{src}'")
        if dst not in names:
            report.errors.append(f"Connection #{index}: unknown destination station '{dst}'")
        if src == dst:
            report.errors.append(f"Connection #{index}: self-loop at station '{src}'")
        if not _is_int(dist) or dist <= 0:
            report.errors.append(
                f"Connection #{index} ({src} -> {dst}): distance must be a positive integer"
            )
        elif not MIN_REASONABLE_DISTANCE_M <= dist <= MAX_REASONABLE_DISTANCE_M:
            report.warnings.append(
                f"Connection {src} -> {dst} has an unusual distance of {dist} m"
            )
        if src in station_lines and dst in station_lines and line is not None:
            if line not in station_lines[src] or line not in station_lines[dst]:
                report.warnings.append(
                    f"Connection {src} -> {dst} on '{line}' does not match station line lists"
                )
        key = (src, dst, line)
        if key in conn_keys:
            report.warnings.append(f"Duplicate connection {src} -> {dst} on '{line}'")
        conn_keys.add(key)
        conn_lines.add(line)
        if src in names and dst in names:
            connected.add(src)
            connected.add(dst)

    # Bidirectional consistency.
    for src, dst, line in conn_keys:
        if (dst, src, line) not in conn_keys:
            report.warnings.append(f"One-way connection {src} -> {dst} on '{line}' (no reverse)")

    # Isolated stations.
    for name in sorted(names):
        if name not in connected:
            report.warnings.append(f"Station '{name}' has no connections")

    # --- Coverage of main lines ---------------------------------------
    for line in REQUIRED_MAIN_LINES:
        if line not in all_lines:
            report.errors.append(f"Main line '{line}' is not covered by station data")
        elif line not in conn_lines:
            report.errors.append(f"Main line '{line}' has no connections")
        else:
            report.info.append(f"Main line '{line}' covered")

    return report
