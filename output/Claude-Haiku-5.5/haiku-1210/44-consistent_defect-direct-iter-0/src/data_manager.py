"""Data integrity checking and data update operations for the subway network."""

from subway_network import SubwayNetwork


REQUIRED_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)
MIN_STATIONS_PER_LINE = 2
MAX_REASONABLE_SEGMENT_M = 10000


class IntegrityReport:
    """Collects the outcome of an integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info = []

    @property
    def ok(self):
        """True when no errors were found."""
        return not self.errors

    def format(self):
        """Render the report as text."""
        lines = ["Data integrity check"]
        lines.append(f"  Errors   : {len(self.errors)}")
        for item in self.errors:
            lines.append(f"    [ERROR] {item}")
        lines.append(f"  Warnings : {len(self.warnings)}")
        for item in self.warnings:
            lines.append(f"    [WARN]  {item}")
        for item in self.info:
            lines.append(f"  {item}")
        lines.append("  Result   : " + ("PASSED" if self.ok else "FAILED"))
        return "\n".join(lines)


def validate_distance(distance):
    """Validate a segment distance in meters (positive integer)."""
    if isinstance(distance, bool) or not isinstance(distance, int):
        raise ValueError("distance must be an integer number of meters")
    if distance <= 0:
        raise ValueError("distance must be positive")
    return distance


class DataManager:
    """Integrity checks and updates over a ``SubwayNetwork``.

    After every update the network graph is rebuilt automatically.
    """

    def __init__(self, network):
        self.network = network

    @property
    def data(self):
        return self.network.data

    # ------------------------------------------------------------------ checks
    def check_integrity(self):
        """Run coverage, connection and distance checks.

        Returns:
            IntegrityReport
        """
        report = IntegrityReport()
        stations = self.data["stations"]
        connections = self.data["connections"]

        names = [s["name"] for s in stations]
        station_set = set()
        for name in names:
            if name in station_set:
                report.errors.append(f"Duplicate station name: {name}")
            station_set.add(name)

        lines_of_station = {}
        for station in stations:
            lines_of_station[station["name"]] = set(station.get("lines", []))
            if not station.get("lines"):
                report.warnings.append(f"Station '{station['name']}' has no line")

        all_keys = set()
        for conn in connections:
            all_keys.add((conn["source"], conn["dest"], conn["line"]))

        # Coverage of main lines.
        stations_by_line = {}
        for conn in connections:
            bucket = stations_by_line.setdefault(conn["line"], set())
            bucket.add(conn["source"])
            bucket.add(conn["dest"])
        for station in stations:
            for line in station.get("lines", []):
                stations_by_line.setdefault(line, set()).add(station["name"])
        for line in REQUIRED_LINES:
            count = len(stations_by_line.get(line, ()))
            if count == 0:
                report.errors.append(f"Required line '{line}' is not covered")
            elif count < MIN_STATIONS_PER_LINE:
                report.warnings.append(f"Line '{line}' has only {count} station(s)")
            else:
                report.info.append(f"Line '{line}' covered by {count} stations")

        # Connection integrity and distance accuracy.
        seen = set()
        for index, conn in enumerate(connections):
            label = f"connection #{index} ({conn.get('source')} -> {conn.get('dest')}, {conn.get('line')})"
            missing = False
            for key in ("source", "dest"):
                if conn[key] not in station_set:
                    report.errors.append(f"{label}: unknown station '{conn[key]}'")
                    missing = True
            distance = conn["distance"]
            if isinstance(distance, bool) or not isinstance(distance, int):
                report.errors.append(f"{label}: distance must be an integer")
            elif distance <= 0:
                report.errors.append(f"{label}: distance must be positive")
            elif distance > MAX_REASONABLE_SEGMENT_M:
                report.warnings.append(f"{label}: unusually long segment ({distance} m)")

            key = (conn["source"], conn["dest"], conn["line"])
            if key in seen:
                report.warnings.append(f"{label}: duplicate connection")
            seen.add(key)

            reverse = (conn["dest"], conn["source"], conn["line"])
            if reverse not in all_keys:
                report.warnings.append(f"{label}: reverse direction not listed")

            if not missing:
                for end in (conn["source"], conn["dest"]):
                    if conn["line"] not in lines_of_station.get(end, set()):
                        report.warnings.append(
                            f"{label}: station '{end}' does not list line '{conn['line']}'")

        report.info.append(f"Stations: {len(station_set)}, connections: {len(connections)}")
        return report

    # ----------------------------------------------------------------- updates
    def _find_station(self, name):
        for station in self.data["stations"]:
            if station["name"] == name:
                return station
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line with its ordered stations and segment distances.

        Args:
            line_name: name of the new line.
            station_names: ordered list of station names on the line.
            distances: list of segment distances in meters (one fewer than stations).

        Raises:
            ValueError: on invalid input or if the line already exists.
        """
        if not line_name or not str(line_name).strip():
            raise ValueError("line name must not be empty")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must have one entry fewer than stations")
        for conn in self.data["connections"]:
            if conn["line"] == line_name:
                raise ValueError(f"line '{line_name}' already exists")
        for d in distances:
            validate_distance(d)

        for name in station_names:
            station = self._find_station(name)
            if station is None:
                self.data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in station.setdefault("lines", []):
                station["lines"].append(line_name)

        for i, distance in enumerate(distances):
            a, b = station_names[i], station_names[i + 1]
            self.data["connections"].append(
                {"source": a, "dest": b, "distance": distance, "line": line_name})
            self.data["connections"].append(
                {"source": b, "dest": a, "distance": distance, "line": line_name})
        self.network.rebuild()

    def update_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or its lines.

        Raises:
            KeyError: if the station does not exist.
            ValueError: if the new name is already used.
        """
        station = self._find_station(name)
        if station is None:
            raise KeyError(f"station '{name}' does not exist")
        if lines is not None:
            station["lines"] = list(lines)
        if new_name and new_name != name:
            if self._find_station(new_name) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            station["name"] = new_name
            for conn in self.data["connections"]:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
        self.network.rebuild()

    def _set_or_add(self, source, dest, distance, line):
        matches = [c for c in self.data["connections"]
                   if c["source"] == source and c["dest"] == dest
                   and (line is None or c["line"] == line)]
        if matches:
            for conn in matches:
                conn["distance"] = distance
            return
        if line is None:
            raise KeyError(f"no connection {source} -> {dest} to update")
        self.data["connections"].append(
            {"source": source, "dest": dest, "distance": distance, "line": line})

    def update_distance(self, source, dest, distance, line=None, bidirectional=True):
        """Update (or add, when ``line`` is given) the distance between two stations.

        Raises:
            ValueError: if the distance is invalid.
            KeyError: if no matching connection exists and no line was given.
        """
        validate_distance(distance)
        self._set_or_add(source, dest, distance, line)
        if bidirectional:
            try:
                self._set_or_add(dest, source, distance, line)
            except KeyError:
                pass
        self.network.rebuild()
