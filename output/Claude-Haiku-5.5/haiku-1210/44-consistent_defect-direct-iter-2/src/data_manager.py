"""Data integrity checks for the subway dataset.

The checks cover station coverage of the main lines, connection integrity
(references, duplicates, reverse connections) and distance accuracy
(plausible range and consistency between directions).
"""

from network import SubwayNetwork

MAIN_LINES = (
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

MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 10000


class IntegrityReport:
    """Collected errors and warnings from an integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self):
        """Render the report as text."""
        out = ["=== Data Integrity Check ==="]
        for message in self.errors:
            out.append(f"[ERROR] {message}")
        for message in self.warnings:
            out.append(f"[WARN]  {message}")
        if not self.errors and not self.warnings:
            out.append("No problems found.")
        out.append(
            f"Result: {'PASSED' if self.ok else 'FAILED'} "
            f"({len(self.errors)} error(s), {len(self.warnings)} warning(s))"
        )
        return "\n".join(out)


def check_integrity(data, network=None):
    """Run all integrity checks.

    Args:
        data: The raw dataset dict.
        network: Optional prebuilt ``SubwayNetwork``.

    Returns:
        IntegrityReport
    """
    report = IntegrityReport()
    try:
        if network is None:
            network = SubwayNetwork(data)
    except (KeyError, TypeError, ValueError) as exc:
        report.errors.append(f"malformed dataset: {exc}")
        return report
    _check_coverage(network, report)
    _check_connections(data, report)
    _check_station_lines(data, network, report)
    return report


def _check_coverage(network, report):
    if not network.station_names():
        report.errors.append("the dataset contains no stations")
        return
    lines = set(network.line_names())
    for line in MAIN_LINES:
        if line not in lines:
            report.warnings.append(f"main line '{line}' is not covered by the dataset")
        elif len(network.stations_on_line(line)) < 2:
            report.errors.append(f"main line '{line}' has fewer than two stations")
    for name in network.station_names():
        if not network.lines_of(name):
            report.errors.append(f"station '{name}' has no line affiliation")


def _check_connections(data, report):
    declared = {station.get("name") for station in data.get("stations", [])}
    seen = set()
    distances = {}
    for index, conn in enumerate(data.get("connections", [])):
        try:
            source = conn["source"]
            dest = conn["dest"]
            distance = conn["distance"]
            line = conn["line"]
        except (KeyError, TypeError) as exc:
            report.errors.append(f"connection #{index} is missing field {exc}")
            continue
        tag = f"{source} -> {dest} ({line})"
        if source == dest:
            report.errors.append(f"connection {tag} joins a station to itself")
        if isinstance(distance, bool) or not isinstance(distance, int):
            report.errors.append(f"connection {tag} has a non-integer distance {distance!r}")
            continue
        if distance <= 0:
            report.errors.append(f"connection {tag} has a non-positive distance {distance}")
        elif distance < MIN_PLAUSIBLE_DISTANCE_M or distance > MAX_PLAUSIBLE_DISTANCE_M:
            report.warnings.append(f"connection {tag} has an unusual distance of {distance} m")
        key = (source, dest, line)
        if key in seen:
            report.errors.append(f"duplicate connection {tag}")
        seen.add(key)
        distances[key] = distance
        for name in (source, dest):
            if name not in declared:
                report.warnings.append(f"station '{name}' is used by a connection but not declared")

    for (source, dest, line), distance in distances.items():
        reverse = (dest, source, line)
        if reverse not in distances:
            report.warnings.append(
                f"no reverse connection {dest} -> {source} ({line}); travel is one-way only"
            )
        elif distances[reverse] != distance:
            report.warnings.append(
                f"distance mismatch between {source} -> {dest} ({distance} m) "
                f"and {dest} -> {source} ({distances[reverse]} m) on {line}"
            )


def _check_station_lines(data, network, report):
    for station in data.get("stations", []):
        name = station.get("name")
        if not name or not network.has_station(name):
            continue
        connected_lines = {
            conn["line"]
            for conn in network.connections
            if conn["source"] == name or conn["dest"] == name
        }
        for line in station.get("lines", []):
            if line not in connected_lines:
                report.warnings.append(
                    f"station '{name}' declares line '{line}' but no connection uses it"
                )
