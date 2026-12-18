"""Data integrity checks for the subway dataset (used by --check_data)."""

from collections import defaultdict, deque

MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

MIN_REPRESENTATIVE_STATIONS = 2
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 20000


def _norm(text):
    """Normalise a name for comparison (case and whitespace insensitive)."""
    return "".join(str(text).split()).lower()


def check_subway_data(data):
    """Run coverage, connection and distance checks on the raw dataset.

    Args:
        data: dict loaded from subway_data.json.

    Returns:
        (bool, str): True if no errors were found, and a human-readable report.
    """
    errors = []
    warnings = []
    infos = []

    stations = data.get("stations", [])
    connections = data.get("connections", [])

    # Collect stations and their lines.
    station_lines = {}
    for station in stations:
        name = station["name"].strip()
        if name in station_lines:
            warnings.append(f"Duplicate station entry: '{name}'")
        station_lines.setdefault(name, set()).update(station.get("lines", []))

    # Collect line membership from both station lists and connections.
    line_members = defaultdict(set)
    for name, lines in station_lines.items():
        for line in lines:
            line_members[line].add(name)
    for conn in connections:
        line_members[conn["line"]].add(conn["source"].strip())
        line_members[conn["line"]].add(conn["dest"].strip())

    infos.append(f"Stations listed: {len(station_lines)}, connections: {len(connections)}, "
                 f"lines: {len(line_members)}")

    # 1. Station data coverage of main lines.
    lines_by_norm = {_norm(line): line for line in line_members}
    for main in MAIN_LINES:
        official = lines_by_norm.get(_norm(main))
        if official is None:
            errors.append(f"Main line '{main}' is missing from the dataset")
            continue
        count = len(line_members[official])
        if count < MIN_REPRESENTATIVE_STATIONS:
            errors.append(f"Main line '{main}' has only {count} representative station(s)")
        else:
            infos.append(f"Main line '{main}' covered by {count} station(s)")

    # 2. Connection integrity.
    directed = {}
    seen = set()
    for index, conn in enumerate(connections):
        src = conn["source"].strip()
        dst = conn["dest"].strip()
        line = conn["line"]
        if src not in station_lines:
            warnings.append(f"Connection #{index} references unlisted station '{src}'")
        if dst not in station_lines:
            warnings.append(f"Connection #{index} references unlisted station '{dst}'")
        if src == dst:
            errors.append(f"Connection #{index} is a self-loop at '{src}'")
        key = (src, dst, line)
        if key in seen:
            warnings.append(f"Duplicate connection {src} -> {dst} ({line})")
        seen.add(key)
        directed.setdefault(key, conn["distance"])
        if line not in station_lines.get(src, set()) and src in station_lines:
            warnings.append(f"Station '{src}' does not list line '{line}'")
        if line not in station_lines.get(dst, set()) and dst in station_lines:
            warnings.append(f"Station '{dst}' does not list line '{line}'")

    for (src, dst, line), dist in directed.items():
        reverse = (dst, src, line)
        if reverse not in directed:
            warnings.append(f"One-way connection {src} -> {dst} ({line}); no reverse link")
        elif directed[reverse] != dist:
            warnings.append(f"Distance mismatch between {src} <-> {dst} ({line}): "
                            f"{dist} m vs {directed[reverse]} m")

    # 3. Distance accuracy.
    for index, conn in enumerate(connections):
        dist = conn["distance"]
        if dist <= 0:
            errors.append(f"Connection #{index} has non-positive distance {dist}")
        elif dist < MIN_PLAUSIBLE_DISTANCE_M or dist > MAX_PLAUSIBLE_DISTANCE_M:
            warnings.append(f"Connection #{index} distance {dist} m is outside the plausible "
                            f"range [{MIN_PLAUSIBLE_DISTANCE_M}, {MAX_PLAUSIBLE_DISTANCE_M}] m")

    # 4. Connectivity.
    adjacency = defaultdict(set)
    for conn in connections:
        adjacency[conn["source"].strip()].add(conn["dest"].strip())
        adjacency[conn["dest"].strip()].add(conn["source"].strip())
    isolated = [name for name in station_lines if name not in adjacency]
    for name in isolated:
        warnings.append(f"Station '{name}' has no connections")
    visited = set()
    components = 0
    for start in adjacency:
        if start in visited:
            continue
        components += 1
        queue = deque([start])
        visited.add(start)
        while queue:
            node = queue.popleft()
            for nxt in adjacency[node]:
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
    if components > 1:
        warnings.append(f"Network is split into {components} disconnected components")
    else:
        infos.append("Network connectivity: single connected component")

    ok = not errors
    lines = ["Data integrity check report", "=" * 40]
    lines.extend(f"[INFO]    {msg}" for msg in infos)
    lines.extend(f"[WARNING] {msg}" for msg in warnings)
    lines.extend(f"[ERROR]   {msg}" for msg in errors)
    lines.append("=" * 40)
    lines.append("Result: PASSED" if ok else "Result: FAILED")
    lines.append(f"Errors: {len(errors)}, warnings: {len(warnings)}")
    return ok, "\n".join(lines)
