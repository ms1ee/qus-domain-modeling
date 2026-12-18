"""Data management: integrity checks and data update operations."""

from collections import deque

# Main lines that must be represented in the dataset.
REPRESENTATIVE_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


class IntegrityReport:
    """Collected results of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self):
        """True when no errors were found."""
        return not self.errors


def _check_coverage(network, report):
    if network.num_stations == 0:
        report.errors.append("dataset contains no stations")
        return
    present = set(network.lines())
    for line in REPRESENTATIVE_LINES:
        if line not in present:
            report.warnings.append(f"representative line '{line}' has no stations in the dataset")
        else:
            report.info.append(f"line '{line}': {len(network.stations_on_line(line))} stations")


def _check_station_lines(network, report):
    for name in network.station_names():
        if not network.lines_of(name):
            report.errors.append(f"station '{name}' is not assigned to any line")


def _check_connections(network, report):
    graph = network.graph
    seen = set()
    for number in graph.nodes():
        source_name = network.get_name(number)
        for edge in graph.adj(number):
            dest_name = network.get_name(edge.dest)

            # Reverse connection must exist with the same line and distance.
            reverse_ok = any(
                back.dest == number and back.line == edge.line and back.distance == edge.distance
                for back in graph.adj(edge.dest)
            )
            if not reverse_ok:
                report.errors.append(
                    f"missing reverse connection {dest_name} -> {source_name} on '{edge.line}'")

            # Line of the connection must be listed for both stations.
            for name in (source_name, dest_name):
                if edge.line not in network.lines_of(name):
                    report.errors.append(
                        f"connection line '{edge.line}' not listed for station '{name}'")

            key = (min(number, edge.dest), max(number, edge.dest), edge.line)
            seen.add((key, edge.distance))

    # Duplicate connections with the same stations and line.
    counts = {}
    for number in graph.nodes():
        for edge in graph.adj(number):
            if number < edge.dest:
                key = (number, edge.dest, edge.line)
                counts[key] = counts.get(key, 0) + 1
    for key, count in counts.items():
        if count > 1:
            report.errors.append(
                f"duplicate connection between '{network.get_name(key[0])}' and "
                f"'{network.get_name(key[1])}' on '{key[2]}'")


def _check_isolation_and_connectivity(network, report):
    graph = network.graph
    for number in graph.nodes():
        if not graph.adj(number):
            report.warnings.append(f"station '{network.get_name(number)}' has no connections")

    visited = set()
    components = 0
    for start in graph.nodes():
        if start in visited:
            continue
        components += 1
        queue = deque([start])
        visited.add(start)
        while queue:
            current = queue.popleft()
            for edge in graph.adj(current):
                if edge.dest not in visited:
                    visited.add(edge.dest)
                    queue.append(edge.dest)
    if components > 1:
        report.warnings.append(f"network has {components} disconnected components")


def _check_distances(network, report):
    for number in network.graph.nodes():
        for edge in network.graph.adj(number):
            if edge.distance <= 0:
                report.errors.append(
                    f"non-positive distance {edge.distance} between "
                    f"'{network.get_name(edge.source)}' and '{network.get_name(edge.dest)}'")
            elif not (MIN_REASONABLE_DISTANCE_M <= edge.distance <= MAX_REASONABLE_DISTANCE_M):
                report.warnings.append(
                    f"distance {edge.distance} m between '{network.get_name(edge.source)}' and "
                    f"'{network.get_name(edge.dest)}' on '{edge.line}' is outside the expected range")


def check_data_integrity(network):
    """Run all data integrity checks.

    Returns:
        IntegrityReport: errors, warnings and informational messages.
    """
    report = IntegrityReport()
    _check_coverage(network, report)
    _check_station_lines(network, report)
    _check_connections(network, report)
    _check_isolation_and_connectivity(network, report)
    _check_distances(network, report)
    return report


def format_integrity_report(report):
    """Render an IntegrityReport as human-readable text."""
    lines = ["Data integrity check"]
    lines.append(f"Errors: {len(report.errors)}, Warnings: {len(report.warnings)}")
    for message in report.errors:
        lines.append(f"  [ERROR] {message}")
    for message in report.warnings:
        lines.append(f"  [WARN]  {message}")
    for message in report.info:
        lines.append(f"  [INFO]  {message}")
    lines.append("Result: PASSED" if report.ok else "Result: FAILED")
    return "\n".join(lines)


def add_line(network, line_name, station_names, distances):
    """Add a new line as a chain of stations.

    Args:
        network: ``SubwayNetwork`` instance.
        line_name: Name of the new line (must not exist yet).
        station_names: Ordered station names along the line (at least 2).
        distances: Distances in meters between consecutive stations.

    Raises:
        ValueError: On invalid or conflicting input.
    """
    line_name = (line_name or "").strip()
    if not line_name:
        raise ValueError("line name must be non-empty")
    if line_name in network.lines():
        raise ValueError(f"line '{line_name}' already exists")
    if len(station_names) < 2:
        raise ValueError("a line needs at least two stations")
    if len(set(station_names)) != len(station_names):
        raise ValueError("station names on a line must be unique")
    if len(distances) != len(station_names) - 1:
        raise ValueError("distances must have one entry per consecutive station pair")

    for name in station_names:
        network.add_station(name, [line_name])
    for i, distance in enumerate(distances):
        network.add_connection(station_names[i], station_names[i + 1], distance, line_name)


def update_station(network, name, lines=None, new_name=None):
    """Modify station information.

    Args:
        network: ``SubwayNetwork`` instance.
        name: Current station name.
        lines: Optional new list of lines serving the station.
        new_name: Optional new station name.

    Returns:
        str: The station name after the update.
    """
    if not network.has_station(name):
        raise KeyError(name)
    if lines is not None:
        network.set_station_lines(name, lines)
    current = name
    if new_name and new_name.strip() != name:
        network.rename_station(name, new_name)
        current = new_name.strip()
    return current


def update_distance(network, name_a, name_b, distance, line=None):
    """Update the distance between two directly connected stations.

    Both directions are updated.

    Returns:
        int: Number of directed edges updated.

    Raises:
        ValueError: If the distance is invalid or the stations are not connected.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
        raise ValueError("distance must be a positive number of meters")
    edges = network.connecting_edges(name_a, name_b, line)
    if not edges:
        raise ValueError(f"no connection between '{name_a}' and '{name_b}'")
    for edge in edges:
        edge.distance = distance
    return len(edges)
