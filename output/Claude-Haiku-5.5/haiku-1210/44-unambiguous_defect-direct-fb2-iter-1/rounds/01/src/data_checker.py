"""Integrity checks for the raw subway dataset (used by the --check_data option)."""

from models import normalize_line_name

# Main lines that must be represented in the dataset.
CANONICAL_LINES = (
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

# Distances outside this range (meters) are reported as suspicious.
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000
MIN_STATIONS_PER_LINE = 2

ERROR_PREFIX = "[ERROR]"
WARNING_PREFIX = "[WARNING]"


def check_data(data):
    """Run integrity checks on the raw dataset dict.

    Returns:
        list of issue strings, each starting with "[ERROR]" or "[WARNING]".
        An empty list means the data passed all checks.
    """
    if not isinstance(data, dict):
        return [f"{ERROR_PREFIX} dataset must be a JSON object"]

    issues = []
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list):
        issues.append(f"{ERROR_PREFIX} 'stations' must be a list")
        stations = []
    if not isinstance(connections, list):
        issues.append(f"{ERROR_PREFIX} 'connections' must be a list")
        connections = []

    # 1. Station data: names, uniqueness, lines.
    station_lines = {}
    for index, station in enumerate(stations):
        if not isinstance(station, dict) or not isinstance(station.get("name"), str) \
                or not station["name"].strip():
            issues.append(f"{ERROR_PREFIX} station #{index} has no valid name")
            continue
        name = station["name"].strip()
        if name in station_lines:
            issues.append(f"{ERROR_PREFIX} duplicate station name '{name}'")
            continue
        lines = station.get("lines")
        if not isinstance(lines, list) or not lines:
            issues.append(f"{ERROR_PREFIX} station '{name}' has no lines")
            lines = []
        station_lines[name] = {str(line).strip() for line in lines if str(line).strip()}

    # 2. Connection integrity and distance accuracy.
    neighbors = {name: set() for name in station_lines}
    lines_with_edges = set()
    seen = set()
    for index, conn in enumerate(connections):
        if not isinstance(conn, dict) or any(
            key not in conn for key in ("source", "dest", "distance", "line")
        ):
            issues.append(f"{ERROR_PREFIX} connection #{index} is missing required fields")
            continue
        src = str(conn["source"]).strip()
        dst = str(conn["dest"]).strip()
        line = str(conn["line"]).strip()
        dist = conn["distance"]
        label = f"{src} -> {dst} ({line})"
        valid = True

        for endpoint in (src, dst):
            if endpoint not in station_lines:
                issues.append(f"{ERROR_PREFIX} connection {label} references unknown station '{endpoint}'")
                valid = False
        if src == dst:
            issues.append(f"{ERROR_PREFIX} connection {label} links a station to itself")
            valid = False
        if isinstance(dist, bool) or not isinstance(dist, (int, float)) or dist <= 0:
            issues.append(f"{ERROR_PREFIX} connection {label} has invalid distance {dist!r}")
            valid = False
        elif not MIN_PLAUSIBLE_DISTANCE_M <= dist <= MAX_PLAUSIBLE_DISTANCE_M:
            issues.append(f"{WARNING_PREFIX} connection {label} has suspicious distance {dist} m")
        for endpoint in (src, dst):
            if endpoint in station_lines and line not in station_lines[endpoint]:
                issues.append(
                    f"{ERROR_PREFIX} line '{line}' is not listed for station '{endpoint}'"
                )
                valid = False
        key = (frozenset((src, dst)), line)
        if key in seen:
            issues.append(f"{ERROR_PREFIX} duplicate connection {label}")
            valid = False
        seen.add(key)
        if not valid:
            continue
        lines_with_edges.add(line)
        neighbors[src].add(dst)
        neighbors[dst].add(src)

    # 3. Per-station and per-line consistency.
    for name, lines in station_lines.items():
        if not neighbors[name]:
            issues.append(f"{WARNING_PREFIX} station '{name}' has no connections")
        for line in lines:
            if line not in lines_with_edges:
                issues.append(
                    f"{WARNING_PREFIX} line '{line}' of station '{name}' has no connections"
                )

    # 4. Coverage of the main lines.
    known_lines = set()
    for lines in station_lines.values():
        known_lines |= lines
    known_lines |= lines_with_edges
    for canonical in CANONICAL_LINES:
        key = normalize_line_name(canonical)
        actual = {line for line in known_lines if normalize_line_name(line) == key}
        if not actual:
            issues.append(f"{ERROR_PREFIX} main line '{canonical}' is missing from the dataset")
            continue
        station_count = sum(1 for lines in station_lines.values() if lines & actual)
        if station_count < MIN_STATIONS_PER_LINE:
            issues.append(
                f"{ERROR_PREFIX} main line '{canonical}' has only {station_count} station(s)"
            )
        if not (lines_with_edges & actual):
            issues.append(f"{ERROR_PREFIX} main line '{canonical}' has no connection data")

    # 5. Network connectivity.
    if station_lines:
        visited = set()
        components = 0
        for start in station_lines:
            if start in visited:
                continue
            components += 1
            visited.add(start)
            stack = [start]
            while stack:
                node = stack.pop()
                for nbr in neighbors[node]:
                    if nbr not in visited:
                        visited.add(nbr)
                        stack.append(nbr)
        if components > 1:
            issues.append(
                f"{WARNING_PREFIX} the network consists of {components} disconnected station groups"
            )
    return issues


def format_check_report(issues):
    """Return a human-readable summary of the integrity check results."""
    if not issues:
        return "Data integrity check passed: no issues found."
    errors = sum(1 for issue in issues if issue.startswith(ERROR_PREFIX))
    warnings = len(issues) - errors
    lines = [f"Data integrity check finished: {errors} error(s), {warnings} warning(s)."]
    lines.extend("  " + issue for issue in issues)
    return "\n".join(lines)
