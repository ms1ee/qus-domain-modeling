"""Data integrity checks for the subway network (triggered by --check_data)."""

# Representative stations of the main lines that must be present in the data.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "国贸"],
    "Line 2": ["西直门", "东直门"],
    "Line 4": ["圆明园", "北京南站"],
    "Line 5": ["天通苑北", "宋家庄"],
    "Line 6": ["海淀五路居", "北海北"],
    "Line 8": ["鼓楼大街"],
    "Line 10": ["西局", "国贸"],
    "Line 13": ["西二旗", "回龙观"],
    "Line 14": ["张郭庄"],
    "Line 15": ["望京东"],
    "Changping Line": ["昌平"],
    "Yizhuang Line": ["亦庄火车站"],
    "Fangshan Line": ["郭公庄"],
    "Airport Line": ["首都机场"],
}

MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 8000


def run_integrity_check(network):
    """Run coverage, connection and distance checks on a SubwayNetwork.

    Returns:
        (ok, messages): ok is False if any ERROR was found; messages is a list
        of strings prefixed with "ERROR:" or "WARNING:".
    """
    messages = []

    # 1. Station data coverage
    names = set(network.station_names())
    if not names:
        messages.append("ERROR: no stations are defined in the network")
    for line_label, stations in REPRESENTATIVE_STATIONS.items():
        for station in stations:
            if network.standardize_name(station) is None:
                messages.append(f"WARNING: representative station '{station}' of {line_label} is missing")
    for name in network.undeclared_stations:
        messages.append(f"WARNING: station '{name}' appears in connections but not in the station list")
    for name, lines in network.station_lines().items():
        if not lines:
            messages.append(f"WARNING: station '{name}' is not assigned to any line")

    # 2. Connection integrity
    seen = {}
    for conn in network.connections():
        src, dst, line = conn["source"], conn["dest"], conn["line"]
        label = f"connection {src} -> {dst} ({line})"
        if src not in names or dst not in names:
            messages.append(f"ERROR: {label} references an unknown station")
            continue
        if src == dst:
            messages.append(f"ERROR: {label} is a self-loop")
            continue
        if line not in network.get_lines(src) or line not in network.get_lines(dst):
            messages.append(f"WARNING: {label} is not listed in the lines of both endpoints")

        # 3. Distance accuracy
        distance = conn["distance"]
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            messages.append(f"ERROR: {label} has an invalid distance {distance!r}")
            continue
        if not MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M:
            messages.append(f"WARNING: {label} distance {distance} m is outside the plausible range")

        key = (min(src, dst), max(src, dst), line)
        if key in seen:
            if seen[key] != distance:
                messages.append(f"ERROR: conflicting distances for {label}: {seen[key]} m vs {distance} m")
            else:
                messages.append(f"WARNING: duplicate connection {label}")
        else:
            seen[key] = distance

    # 4. Connectivity of the network graph
    components = network.connected_components()
    if len(components) > 1:
        messages.append(f"WARNING: network is split into {len(components)} disconnected components")

    ok = not any(message.startswith("ERROR") for message in messages)
    if not messages:
        messages.append("INFO: no issues found")
    return ok, messages
