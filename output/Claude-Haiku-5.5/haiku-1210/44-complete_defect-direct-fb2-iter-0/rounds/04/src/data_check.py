"""Data integrity checks for the subway network (triggered by --check_data)."""

from collections import deque

# Representative stations of the main lines used for coverage validation.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "国贸"],
    "Line 2": ["西直门", "东直门"],
    "Line 4": ["圆明园"],
    "Line 5": ["宋家庄"],
    "Line 6": ["北海北"],
    "Line 8": ["鼓楼大街"],
    "Line 10": ["芍药居"],
    "Line 13": ["回龙观"],
    "Line 14": ["大望路"],
    "Line 15": ["望京东"],
    "Airport Line": ["T3航站楼"],
}

MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 8000


def check_integrity(network):
    """Run all data integrity checks.

    Returns:
        (errors, warnings): two lists of human-readable messages.
    """
    errors = []
    warnings = []
    graph = network.graph

    # 1. Station coverage of representative stations.
    for line, stations in REPRESENTATIVE_STATIONS.items():
        for name in stations:
            if network.find_station(name) is None:
                warnings.append(f"coverage: representative station '{name}' of {line} is missing")

    # 2. Every line must serve at least one station.
    for line in network.line_names:
        if not network.line_stations.get(line):
            errors.append(f"coverage: line '{line}' has no stations")

    # 3. Connection integrity and distance accuracy.
    seen = set()
    for edge in graph.edges:
        a = network.get_name(edge.source)
        b = network.get_name(edge.dest)
        if not isinstance(edge.distance, int) or edge.distance <= 0:
            errors.append(f"distance: connection {a}-{b} ({edge.line}) has invalid distance {edge.distance!r}")
        elif not (MIN_PLAUSIBLE_DISTANCE_M <= edge.distance <= MAX_PLAUSIBLE_DISTANCE_M):
            warnings.append(f"distance: connection {a}-{b} ({edge.line}) has suspicious distance {edge.distance} m")
        for name in (a, b):
            if edge.line not in graph.station_lines.get(name, []):
                warnings.append(f"consistency: station '{name}' does not list line '{edge.line}'")
        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in seen:
            warnings.append(f"duplicate: connection {a}-{b} on {edge.line} is defined more than once")
        seen.add(key)

    # 4. Isolated stations.
    for number in range(len(network.number_to_station)):
        if not graph.adjacent(number):
            warnings.append(f"connectivity: station '{network.get_name(number)}' has no connections")

    # 5. Connectivity of the whole network.
    total = len(network.number_to_station)
    visited = [False] * total
    components = 0
    for start in range(total):
        if visited[start]:
            continue
        components += 1
        queue = deque([start])
        visited[start] = True
        while queue:
            v = queue.popleft()
            for edge in graph.adjacent(v):
                u = edge.other(v)
                if not visited[u]:
                    visited[u] = True
                    queue.append(u)
    if components > 1:
        warnings.append(f"connectivity: network consists of {components} disconnected components")

    return errors, warnings
