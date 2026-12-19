"""Data integrity checks for the subway network.

The checks cover three areas required by the PRD:
    * coverage of the main lines,
    * consistency of stations and connections,
    * accuracy (plausibility) of distance data.
"""

from collections import Counter, defaultdict, deque

MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Plausible range of distances between adjacent stations (meters).
DISTANCE_MIN_M = 100
DISTANCE_MAX_M = 10000


def _count_components(nodes, adjacency):
    """Count connected components among ``nodes`` using BFS."""
    seen = set()
    count = 0
    for start in nodes:
        if start in seen:
            continue
        count += 1
        seen.add(start)
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for nxt in adjacency.get(current, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
    return count


def check_data_integrity(network):
    """Run all integrity checks on a ``SubwayNetwork``.

    Returns:
        tuple: ``(ok, messages)`` where ``ok`` is True when no errors were
        found, and ``messages`` is a list of strings prefixed with ``[ERROR]``
        or ``[WARN]``.
    """
    errors = []
    warnings = []

    stations = network.stations_data()
    connections = network.connections_data()
    station_names = [s.get("name") for s in stations]
    station_set = set(station_names)

    # 1. Station data coverage and consistency -------------------------
    for name, count in Counter(station_names).items():
        if count > 1:
            errors.append(f"Station '{name}' is listed {count} times in station data")
    for station in stations:
        if not station.get("lines"):
            warnings.append(f"Station '{station.get('name')}' has no line affiliation")

    available_lines = set(network.lines())
    for line in MAIN_LINES:
        if line not in available_lines:
            errors.append(f"Main line '{line}' is missing from the network data")

    # 2. Connection integrity ------------------------------------------
    pair_distances = defaultdict(set)
    for idx, connection in enumerate(connections):
        src = connection.get("source")
        dst = connection.get("dest")
        line = connection.get("line")
        label = f"connection #{idx + 1} ({src} - {dst}, {line})"
        if src not in station_set:
            errors.append(f"{label}: source station is not in station data")
        if dst not in station_set:
            errors.append(f"{label}: destination station is not in station data")
        if src == dst:
            errors.append(f"{label}: source and destination are the same station")
        for end in (src, dst):
            if end in station_set:
                entry = next(s for s in stations if s.get("name") == end)
                if line not in entry.get("lines", []):
                    errors.append(f"{label}: line '{line}' does not serve station '{end}'")

        # 3. Distance accuracy -----------------------------------------
        dist = connection.get("distance")
        if isinstance(dist, bool) or not isinstance(dist, int):
            errors.append(f"{label}: distance must be an integer number of meters")
        elif dist <= 0:
            errors.append(f"{label}: distance must be positive")
        elif not (DISTANCE_MIN_M <= dist <= DISTANCE_MAX_M):
            warnings.append(f"{label}: distance {dist} m is outside the plausible range "
                            f"{DISTANCE_MIN_M}-{DISTANCE_MAX_M} m")
        if src is not None and dst is not None:
            key = (tuple(sorted((str(src), str(dst)))), line)
            pair_distances[key].add(dist)

    for (pair, line), distances in pair_distances.items():
        if len(distances) > 1:
            errors.append(f"Conflicting distances {sorted(map(str, distances))} between "
                          f"{pair[0]} and {pair[1]} on '{line}'")

    # 4. Graph connectivity --------------------------------------------
    graph = network.graph
    numbers = graph.nodes()
    for number in numbers:
        if not graph.adj(number):
            warnings.append(f"Station '{network.name_of(number)}' is not connected to any other station")
    all_adj = defaultdict(set)
    line_adj = defaultdict(lambda: defaultdict(set))
    line_nodes = defaultdict(set)
    for edge in graph.edges():
        all_adj[edge.source].add(edge.dest)
        all_adj[edge.dest].add(edge.source)
        line_adj[edge.line][edge.source].add(edge.dest)
        line_adj[edge.line][edge.dest].add(edge.source)
        line_nodes[edge.line].update((edge.source, edge.dest))

    if numbers and _count_components(numbers, all_adj) > 1:
        warnings.append("The network is not fully connected (multiple separate components)")
    for line in sorted(line_nodes):
        if _count_components(sorted(line_nodes[line]), line_adj[line]) > 1:
            warnings.append(f"Line '{line}' is split into several disconnected sections")

    ok = not errors
    messages = [f"[ERROR] {msg}" for msg in errors] + [f"[WARN] {msg}" for msg in warnings]
    if ok and not warnings:
        messages.append("No problems found.")
    return ok, messages
