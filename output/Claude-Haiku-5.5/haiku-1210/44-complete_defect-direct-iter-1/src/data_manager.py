"""Data integrity checks for the subway network."""

from collections import deque

from fare_calculator import Sum_money  # noqa: F401  (kept for consistency of fare rules)

# Main lines that must be represented in the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations expected on some main lines (checked as warnings).
REPRESENTATIVE_STATIONS = {
    "Line 1": ["Pingguoyuan", "Sihui East"],
    "Line 2": ["Xizhimen", "Jianguomen"],
    "Line 4": ["Xizhimen"],
}

# Plausible inter-station distance range in meters (outside => warning).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 5000


class IntegrityResult:
    """Outcome of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.stats = {}

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors


def check_data_integrity(network):
    """Run coverage, connection, distance and connectivity checks.

    Args:
        network: A models.SubwayNetwork instance.

    Returns:
        IntegrityResult: Errors, warnings and summary statistics.
    """
    result = IntegrityResult()
    if network.graph.num_vertices() == 0:
        result.errors.append("network contains no stations")
        return result

    _check_coverage(network, result)
    _check_connections(network, result)
    _check_connectivity(network, result)

    result.stats = {
        "stations": network.graph.num_vertices(),
        "connections": network.graph.num_edges(),
        "lines": len(network.all_lines()),
        "transfer_stations": len(network.transfer_stations()),
    }
    return result


def _check_coverage(network, result):
    """Verify that main lines and representative stations are present."""
    for line in MAIN_LINES:
        count = len(network.stations_on_line(line))
        if count == 0:
            result.warnings.append(f"main line '{line}' has no stations in the network")
        elif count < 2:
            result.warnings.append(f"main line '{line}' has only {count} station")

    for line, representatives in REPRESENTATIVE_STATIONS.items():
        on_line = set(network.stations_on_line(line))
        for name in representatives:
            if name not in network.station_to_number:
                result.warnings.append(f"representative station '{name}' ({line}) is missing")
            elif name not in on_line:
                result.warnings.append(f"representative station '{name}' is not on '{line}'")


def _check_connections(network, result):
    """Verify connection endpoints, line consistency and distance accuracy."""
    seen = set()
    for edge in network.graph.edges():
        src = network.get_name(edge.source)
        dst = network.get_name(edge.dest)
        label = f"{src} - {dst} ({edge.line})"

        for name in (src, dst):
            if edge.line not in network.lines_of(name):
                result.errors.append(f"connection {label}: station '{name}' is not served by {edge.line}")

        distance = edge.weight
        if not isinstance(distance, (int, float)) or distance <= 0:
            result.errors.append(f"connection {label}: distance must be positive, got {distance}")
        elif not MIN_PLAUSIBLE_DISTANCE_M <= distance <= MAX_PLAUSIBLE_DISTANCE_M:
            result.warnings.append(f"connection {label}: distance {distance} m is outside the plausible range")

        key = (frozenset((src, dst)), edge.line)
        if key in seen:
            result.warnings.append(f"duplicate connection {label}")
        seen.add(key)


def _check_connectivity(network, result):
    """Verify every station has a line and the network is a single component."""
    for name in network.number_to_station:
        if not network.lines_of(name):
            result.warnings.append(f"station '{name}' is not assigned to any line")

    vertices = network.graph.vertices()
    if not vertices:
        return
    visited = {vertices[0]}
    queue = deque([vertices[0]])
    while queue:
        current = queue.popleft()
        for edge in network.graph.adj(current):
            nxt = edge.other(current)
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    unreachable = [network.get_name(v) for v in vertices if v not in visited]
    if unreachable:
        preview = ", ".join(unreachable[:5])
        result.errors.append(f"{len(unreachable)} station(s) unreachable from the network: {preview}")


def format_check_report(result):
    """Return a human-readable text report of an IntegrityResult."""
    out = ["Data integrity check", "-" * 40]
    for key, value in result.stats.items():
        out.append(f"{key.replace('_', ' ').capitalize()}: {value}")
    out.append("")
    out.append(f"Errors ({len(result.errors)}):")
    out.extend(f"  - {msg}" for msg in result.errors)
    if not result.errors:
        out.append("  None")
    out.append(f"Warnings ({len(result.warnings)}):")
    out.extend(f"  - {msg}" for msg in result.warnings)
    if not result.warnings:
        out.append("  None")
    out.append("")
    out.append(f"Result: {'PASSED' if result.ok else 'FAILED'}")
    return "\n".join(out)
