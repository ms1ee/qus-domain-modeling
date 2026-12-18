"""Data integrity checks and data update operations for the subway network."""

from data_loader import save_subway_data
from models import SubwayNetwork  # noqa: F401 (documented dependency)

MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations expected to be present for coverage checking.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("Pingguoyuan", "Tiananmen East"),
    "Line 2": ("Xizhimen", "Jianguomen"),
    "Line 4": ("Beijing Zoo", "Xizhimen"),
    "Line 10": ("Guomao", "Sanyuanqiao"),
    "Line 13": ("Dongzhimen", "Xizhimen"),
}

MIN_TYPICAL_DISTANCE_M = 50
MAX_TYPICAL_DISTANCE_M = 5000


class IntegrityReport:
    """Collects errors, warnings and informational messages from a data check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def render(self):
        """Return a human-readable summary of the report."""
        lines = [f"Data integrity check: {'PASSED' if self.ok else 'FAILED'}"]
        for msg in self.info:
            lines.append(f"  [info] {msg}")
        for msg in self.errors:
            lines.append(f"  [error] {msg}")
        for msg in self.warnings:
            lines.append(f"  [warning] {msg}")
        if not self.errors and not self.warnings:
            lines.append("  No problems found.")
        return "\n".join(lines)


def check_integrity(data):
    """Run coverage, connection and distance checks on a network dict.

    The dict has the subway_data.json structure.
    """
    report = IntegrityReport()
    stations = data.get("stations")
    connections = data.get("connections")
    if not isinstance(stations, list) or not isinstance(connections, list):
        report.errors.append("Data must contain 'stations' and 'connections' lists")
        return report

    # --- station data ---
    station_lines = {}
    for idx, station in enumerate(stations):
        name = station.get("name") if isinstance(station, dict) else None
        if not name or not isinstance(name, str):
            report.errors.append(f"Station #{idx} has no valid name")
            continue
        if name in station_lines:
            report.errors.append(f"Duplicate station name '{name}'")
            continue
        lines = station.get("lines", [])
        if not isinstance(lines, list) or not lines:
            report.warnings.append(f"Station '{name}' has no line affiliation")
            station_lines[name] = set()
        else:
            station_lines[name] = set(lines)

    # --- connection data ---
    connected = set()
    line_stations = {}
    valid_pairs = set()
    seen_pairs = set()
    for idx, conn in enumerate(connections):
        if not isinstance(conn, dict):
            report.errors.append(f"Connection #{idx} is not an object")
            continue
        src = conn.get("source")
        dst = conn.get("dest")
        dist = conn.get("distance")
        line = conn.get("line")
        label = f"Connection #{idx} ({src} -> {dst})"
        valid = True

        if src not in station_lines:
            report.errors.append(f"{label}: unknown source station '{src}'")
            valid = False
        if dst not in station_lines:
            report.errors.append(f"{label}: unknown destination station '{dst}'")
            valid = False
        if src == dst:
            report.errors.append(f"{label}: source and destination are the same")
            valid = False
        if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
            report.errors.append(f"{label}: distance must be a positive integer in meters")
            valid = False
        elif dist < MIN_TYPICAL_DISTANCE_M or dist > MAX_TYPICAL_DISTANCE_M:
            report.warnings.append(
                f"{label}: distance {dist} m is outside the typical range "
                f"{MIN_TYPICAL_DISTANCE_M}-{MAX_TYPICAL_DISTANCE_M} m")
        if not line or not isinstance(line, str):
            report.errors.append(f"{label}: missing line name")
            valid = False

        if valid:
            pair = (src, dst)
            if pair in seen_pairs:
                report.warnings.append(f"{label}: duplicate connection")
            seen_pairs.add(pair)
            valid_pairs.add(pair)
            connected.update((src, dst))
            line_stations.setdefault(line, set()).update((src, dst))
            if line not in station_lines.get(src, set()):
                report.warnings.append(f"{label}: line '{line}' not listed for '{src}'")
            if line not in station_lines.get(dst, set()):
                report.warnings.append(f"{label}: line '{line}' not listed for '{dst}'")

    for src, dst in sorted(valid_pairs):
        if (dst, src) not in valid_pairs:
            report.warnings.append(f"No reverse connection from '{dst}' to '{src}'")

    for name in sorted(station_lines):
        if name not in connected:
            report.warnings.append(f"Station '{name}' has no connections")

    # --- coverage of main lines and representative stations ---
    all_listed_lines = set()
    for lines in station_lines.values():
        all_listed_lines.update(lines)
    for line in MAIN_LINES:
        if line not in line_stations and line not in all_listed_lines:
            report.warnings.append(f"Main line '{line}' is not covered by the data")
        for rep in REPRESENTATIVE_STATIONS.get(line, ()):
            if rep not in station_lines:
                report.warnings.append(f"Representative station '{rep}' of {line} is missing")

    report.info.append(f"Checked {len(stations)} stations and {len(connections)} connections")
    return report


class DataManager:
    """Data update operations on a SubwayNetwork."""

    def __init__(self, network):
        self.network = network

    def add_line(self, line_name, station_names, distances, bidirectional=True):
        """Add a new line from an ordered station list and consecutive distances (meters)."""
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.network.lines:
            raise ValueError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("A line cannot list the same station twice")
        if len(distances) != len(station_names) - 1:
            raise ValueError("Expected one distance per pair of consecutive stations")
        for name in station_names:
            self.network.add_station(name)
        for i, distance in enumerate(distances):
            self.network.add_connection(station_names[i], station_names[i + 1],
                                        distance, line_name, bidirectional)
        return line_name

    def modify_station(self, old_name, new_name=None, lines=None):
        """Rename a station and/or replace its line affiliation. Returns the final name."""
        current = old_name
        if new_name is not None and new_name.strip() and new_name != old_name:
            self.network.rename_station(old_name, new_name.strip())
            current = new_name.strip()
        if lines is not None:
            self.network.set_station_lines(current, lines)
        return current

    def update_distance(self, source, dest, distance, bidirectional=True):
        """Update the distance between two connected stations (meters)."""
        return self.network.set_distance(source, dest, distance, bidirectional)

    def check(self):
        """Run the integrity check on the current network state."""
        return check_integrity(self.network.to_dict())

    def save(self, path):
        """Save the current network to a JSON file."""
        save_subway_data(self.network.to_dict(), path)
