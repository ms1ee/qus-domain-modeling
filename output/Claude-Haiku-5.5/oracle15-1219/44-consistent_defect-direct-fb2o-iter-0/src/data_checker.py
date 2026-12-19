"""Data integrity checks for the subway network (--check_data).

Checks performed:
  * Station coverage: expected main lines exist, have enough stations,
    representative stations are present, no station is left without a line.
  * Connection integrity: endpoints are registered on the connection's line,
    no self loops or duplicates, one-directional listings, and the network
    forms a single connected component.
  * Distance accuracy: positive values, plausible ranges, and no conflicting
    distances for the same pair of stations on the same line.
"""

from collections import Counter, defaultdict, deque

EXPECTED_LINES = (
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

# Representative stations that should be served by the given main lines.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan", "Tiananmen East"),
    "Line 2": ("Xizhimen", "Dongzhimen"),
}

MIN_STATIONS_PER_LINE = 2
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000


def check_station_coverage(network):
    """Check station and line coverage.

    Returns:
        tuple: (list of error messages, list of warning messages).
    """
    errors = []
    warnings = []

    for line in EXPECTED_LINES:
        if line not in network.line_stations:
            errors.append(f"Expected line '{line}' is missing from the network")
        elif len(network.line_stations[line]) < MIN_STATIONS_PER_LINE:
            errors.append(f"Line '{line}' has fewer than {MIN_STATIONS_PER_LINE} stations")

    for line, names in REPRESENTATIVE_STATIONS.items():
        for name in names:
            if line not in network.line_stations or name not in network.line_stations[line]:
                warnings.append(f"Representative station '{name}' not found on '{line}'")

    for name in network.station_names():
        if not network.lines_of(name):
            errors.append(f"Station '{name}' is not served by any line")

    for name in network.undeclared_stations:
        errors.append(f"Station '{name}' is used by connections but not declared in 'stations'")

    return errors, warnings


def _undirected_components(network):
    """Return the weakly connected components as lists of station numbers."""
    adjacency = defaultdict(set)
    for edge in network.graph.edges():
        adjacency[edge.source].add(edge.dest)
        adjacency[edge.dest].add(edge.source)
    seen = set()
    components = []
    for vertex in network.graph.vertices():
        if vertex in seen:
            continue
        seen.add(vertex)
        component = []
        queue = deque([vertex])
        while queue:
            current = queue.popleft()
            component.append(current)
            for neighbour in adjacency[current]:
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
        components.append(component)
    return components


def check_connection_integrity(network):
    """Check connection relationships and network connectivity.

    Returns:
        tuple: (list of error messages, list of warning messages).
    """
    errors = []
    warnings = []
    counts = Counter()
    listed = set()

    for conn in network.connections:
        source, dest, line = conn["source"], conn["dest"], conn["line"]
        key = (source, dest, line)
        counts[key] += 1
        listed.add(key)
        if source == dest:
            errors.append(f"Connection on '{line}' starts and ends at '{source}'")
        for name in (source, dest):
            if line not in network.lines_of(name):
                errors.append(f"Station '{name}' is not registered on line '{line}'")

    for key, count in counts.items():
        if count > 1:
            errors.append(f"Duplicate connection {key[0]} -> {key[1]} on '{key[2]}' ({count} times)")

    for source, dest, line in listed:
        if (dest, source, line) not in listed:
            warnings.append(
                f"Connection {source} -> {dest} on '{line}' has no listed reverse; "
                "reverse direction assumed"
            )

    components = _undirected_components(network)
    if len(components) > 1:
        sizes = ", ".join(str(len(component)) for component in components)
        errors.append(f"Network is not connected: {len(components)} components (sizes: {sizes})")
    for component in components:
        if len(component) == 1:
            name = network.name_of(component[0])
            errors.append(f"Station '{name}' has no connections")

    return errors, warnings


def check_distance_accuracy(network):
    """Check distance values for validity and consistency.

    Returns:
        tuple: (list of error messages, list of warning messages).
    """
    errors = []
    warnings = []
    pair_distances = defaultdict(set)

    for conn in network.connections:
        source, dest, line = conn["source"], conn["dest"], conn["line"]
        distance = conn["distance"]
        if isinstance(distance, bool) or not isinstance(distance, int):
            errors.append(f"Distance {source} -> {dest} on '{line}' is not an integer")
            continue
        if distance <= 0:
            errors.append(f"Distance {source} -> {dest} on '{line}' must be positive")
        elif distance < MIN_PLAUSIBLE_DISTANCE_M or distance > MAX_PLAUSIBLE_DISTANCE_M:
            warnings.append(
                f"Distance {source} -> {dest} on '{line}' is {distance} m, outside the "
                f"plausible range {MIN_PLAUSIBLE_DISTANCE_M}-{MAX_PLAUSIBLE_DISTANCE_M} m"
            )
        pair_distances[(line, frozenset((source, dest)))].add(distance)

    for (line, pair), values in pair_distances.items():
        if len(values) > 1:
            names = " - ".join(sorted(pair))
            errors.append(f"Conflicting distances {sorted(values)} between {names} on '{line}'")

    return errors, warnings


def run_integrity_checks(network):
    """Run all integrity checks.

    Returns:
        tuple: (list of error messages, list of warning messages).
    """
    errors = []
    warnings = []
    for check in (check_station_coverage, check_connection_integrity, check_distance_accuracy):
        check_errors, check_warnings = check(network)
        errors.extend(check_errors)
        warnings.extend(check_warnings)
    return errors, warnings


def format_check_report(errors, warnings):
    """Format the result of run_integrity_checks as a readable report."""
    lines = ["Data integrity check report", "=" * 40]
    if errors:
        lines.append(f"Errors ({len(errors)}):")
        lines.extend(f"  [ERROR] {message}" for message in errors)
    if warnings:
        lines.append(f"Warnings ({len(warnings)}):")
        lines.extend(f"  [WARN]  {message}" for message in warnings)
    if not errors and not warnings:
        lines.append("All checks passed.")
    status = "FAILED" if errors else ("PASSED with warnings" if warnings else "PASSED")
    lines.append(f"Result: {status}")
    return "\n".join(lines)
