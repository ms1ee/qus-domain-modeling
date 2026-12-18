"""Data integrity checks for the subway dataset (triggered by --check_data).

Checks performed on the raw dataset dictionary:
    - station data: names present and unique, lines listed;
    - main line coverage: representative main lines have stations;
    - connection integrity: endpoints exist, lines are consistent, no duplicates;
    - distance accuracy: distances are positive integers in a plausible range;
    - network connectivity: the whole network and each line are connected.
"""

from collections import defaultdict, deque

REQUIRED_MAIN_LINES = (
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

# Plausible range for a single inter-station distance, in meters.
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 6000


class IntegrityReport:
    """Collects errors and warnings produced by the integrity checks."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.checks = []

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self):
        """Return the report as multi-line text."""
        lines = ["Subway data integrity check", "Checks performed: " + ", ".join(self.checks)]
        if not self.errors and not self.warnings:
            lines.append("No problems found.")
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARNING] {message}")
        if self.ok:
            lines.append(f"Result: PASSED ({len(self.warnings)} warning(s))")
        else:
            lines.append(f"Result: FAILED ({len(self.errors)} error(s), {len(self.warnings)} warning(s))")
        return "\n".join(lines)


def _connected_components(nodes, neighbors):
    """Return the connected components of an undirected graph as lists of nodes."""
    seen = set()
    components = []
    for start in nodes:
        if start in seen:
            continue
        component = []
        queue = deque([start])
        seen.add(start)
        while queue:
            current = queue.popleft()
            component.append(current)
            for nxt in neighbors.get(current, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        components.append(component)
    return components


def check_data_integrity(data):
    """Run all integrity checks on the raw dataset.

    Args:
        data: dataset dict with "stations" and "connections" lists.

    Returns:
        IntegrityReport with errors, warnings and the list of checks performed.
    """
    report = IntegrityReport()
    if not isinstance(data, dict):
        report.errors.append("dataset root must be a JSON object")
        return report

    stations_raw = data.get("stations")
    connections_raw = data.get("connections")
    if not isinstance(stations_raw, list):
        report.errors.append("'stations' must be a list")
        stations_raw = []
    if not isinstance(connections_raw, list):
        report.errors.append("'connections' must be a list")
        connections_raw = []

    # --- station data -----------------------------------------------------
    station_lines = {}
    for index, entry in enumerate(stations_raw):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"].strip():
            report.errors.append(f"station entry #{index} has no valid name")
            continue
        name = entry["name"]
        if name in station_lines:
            report.errors.append(f"duplicate station name '{name}'")
            continue
        lines = entry.get("lines", [])
        if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
            report.errors.append(f"station '{name}' has an invalid 'lines' field")
            continue
        if not lines:
            report.warnings.append(f"station '{name}' is not assigned to any line")
        station_lines[name] = set(lines)
    report.checks.append("station data")

    # --- main line coverage -----------------------------------------------
    for line in REQUIRED_MAIN_LINES:
        members = [name for name, lines in station_lines.items() if line in lines]
        if not members:
            report.errors.append(f"main line '{line}' has no stations in the dataset")
        elif len(members) < 2:
            report.warnings.append(f"main line '{line}' has only {len(members)} station(s)")
    report.checks.append("main line coverage")

    # --- connections and distances ----------------------------------------
    neighbors = defaultdict(set)
    line_neighbors = defaultdict(lambda: defaultdict(set))
    seen_links = set()
    for index, conn in enumerate(connections_raw):
        if not isinstance(conn, dict):
            report.errors.append(f"connection #{index} is not an object")
            continue
        src = conn.get("source")
        dst = conn.get("dest")
        dist = conn.get("distance")
        line = conn.get("line")
        label = f"connection #{index} ({src} - {dst}, {line})"
        valid = True

        for endpoint in (src, dst):
            if endpoint not in station_lines:
                report.errors.append(f"{label}: station '{endpoint}' is not defined in stations")
                valid = False
        if src == dst:
            report.errors.append(f"{label}: source and destination are the same station")
            valid = False
        if not isinstance(line, str) or not line:
            report.errors.append(f"{label}: line name is missing")
            valid = False
        if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
            report.errors.append(f"{label}: distance must be a positive integer in meters")
            valid = False
        elif not MIN_PLAUSIBLE_DISTANCE_M <= dist <= MAX_PLAUSIBLE_DISTANCE_M:
            report.warnings.append(
                f"{label}: distance {dist} m is outside the plausible range "
                f"{MIN_PLAUSIBLE_DISTANCE_M}-{MAX_PLAUSIBLE_DISTANCE_M} m"
            )
        if not valid:
            continue

        for endpoint in (src, dst):
            if line not in station_lines[endpoint]:
                report.errors.append(f"{label}: line '{line}' is not listed for station '{endpoint}'")

        link_key = (frozenset((src, dst)), line)
        if link_key in seen_links:
            report.warnings.append(f"{label}: duplicate connection")
        seen_links.add(link_key)

        neighbors[src].add(dst)
        neighbors[dst].add(src)
        line_neighbors[line][src].add(dst)
        line_neighbors[line][dst].add(src)
    report.checks.append("connection integrity")
    report.checks.append("distance accuracy")

    # --- connectivity -----------------------------------------------------
    components = _connected_components(list(station_lines), neighbors)
    if len(components) > 1:
        isolated = [comp[0] for comp in components if len(comp) <= 3]
        report.warnings.append(
            f"network consists of {len(components)} disconnected groups of stations"
            + (f" (small groups include: {', '.join(sorted(isolated)[:5])})" if isolated else "")
        )
    report.checks.append("network connectivity")

    for line in sorted(line_neighbors):
        nodes = list(line_neighbors[line])
        line_components = _connected_components(nodes, line_neighbors[line])
        if len(line_components) > 1:
            report.warnings.append(f"line '{line}' is split into {len(line_components)} unconnected segments")
    report.checks.append("per-line connectivity")

    return report
