"""
Subway network management.

``SubwayNetwork`` builds the weighted graph from the dataset, maps station
names to station numbers, provides name standardisation, data update
operations (add lines, modify stations, update distances) and the data
integrity check.
"""

import re
from collections import deque

from models import Edge, Graph, normalize_line_name

MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations used for the data coverage check.
REPRESENTATIVE_STATIONS = {
    "Line 1": ("苹果园", "国贸"),
    "Line 2": ("西直门", "建国门"),
    "Line 4": ("圆明园", "北京南站"),
    "Line 5": ("天通苑北", "宋家庄"),
    "Line 6": ("海淀五路居", "草房"),
    "Line 8": ("朱辛庄", "鼓楼大街"),
    "Line 10": ("西局", "国贸"),
    "Line 13": ("西直门", "回龙观"),
}

# Plausible range for distances between adjacent stations (meters).
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 5000


class DuplicateConnectionError(ValueError):
    """Raised when a connection already exists between two stations on a line."""


class IntegrityReport:
    """
    Result of a data integrity check.

    Attributes:
        errors: list of error messages (data is unusable for some features).
        warnings: list of warning messages (suspicious or incomplete data).
        stats: dict with counts of stations and connections.
    """

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.stats = {}

    @property
    def is_ok(self):
        """True when no errors were found."""
        return not self.errors

    def format(self):
        """Return a human-readable text version of the report."""
        out = []
        status = "PASSED" if self.is_ok else "FAILED"
        out.append(f"Data integrity check: {status}")
        if self.stats:
            out.append(f"Stations: {self.stats.get('stations', 0)}, "
                       f"connections: {self.stats.get('connections', 0)}")
        out.append(f"Errors ({len(self.errors)}):")
        out.extend(f"  - {msg}" for msg in self.errors)
        out.append(f"Warnings ({len(self.warnings)}):")
        out.extend(f"  - {msg}" for msg in self.warnings)
        return "\n".join(out)


def _merge_lines(existing, new):
    """Merge two line lists, skipping lines that are equivalent by name."""
    result = list(existing)
    keys = {normalize_line_name(line) for line in result}
    for line in new:
        key = normalize_line_name(line)
        if key not in keys:
            result.append(line)
            keys.add(key)
    return result


def _compact(text):
    """Comparison key for station names: no whitespace, case-insensitive."""
    return re.sub(r"\s+", "", str(text)).lower()


def _validate_distance(distance):
    """Validate a distance value and return it as a positive int in meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
        
    if distance <= 0:
        raise ValueError("Distance must be positive")
    return int(round(distance))


class SubwayNetwork:
    """
    The Beijing Subway network as a weighted graph plus name mappings.

    Attributes:
        graph: models.Graph instance holding stations and connections.
        station_to_number: dict mapping official station name -> station number.
        number_to_station: list mapping station number -> station name.
        load_errors: list of errors found while loading the dataset.
        load_warnings: list of warnings found while loading the dataset.
    """

    def __init__(self, data=None):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = []
        self.load_errors = []
        self.load_warnings = []
        if data is not None:
            self._load(data)

    # ----------------------------------------------------------------- loading

    def _load(self, data):
        """Populate the network from the dataset dictionary."""
        for entry in data.get("stations", []):
            name = entry.get("name") if isinstance(entry, dict) else None
            if not isinstance(name, str) or not name.strip():
                self.load_errors.append(f"Station entry without a valid name: {entry!r}")
                continue
            self.add_station(name, entry.get("lines", []))

        for conn in data.get("connections", []):
            try:
                if not isinstance(conn, dict):
                    raise ValueError(f"Malformed connection entry: {conn!r}")
                self.add_connection(conn.get("source"), conn.get("dest"),
                                    conn.get("distance"), conn.get("line"))
            except DuplicateConnectionError as exc:
                self.load_warnings.append(str(exc))
            except ValueError as exc:
                self.load_errors.append(f"Invalid connection {conn!r}: {exc}")

    # ------------------------------------------------------------- basic info

    def station_names(self):
        """Return all station names ordered by station number."""
        return list(self.number_to_station)

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def standardize_station_name(self, name):
        """
        Map user input to the official station name.

        Matching ignores surrounding whitespace, inner whitespace and letter case.

        Returns:
            str or None: Official name, or None if no station matches.
        """
        if not isinstance(name, str):
            return None
        text = name.strip()
        if text in self.station_to_number:
            return text
        key = _compact(text)
        if not key:
            return None
        for official in self.number_to_station:
            if _compact(official) == key:
                return official
        return None

    def all_lines(self):
        """Return the distinct line names present in the network."""
        seen = {}
        for lines in self.graph.station_lines.values():
            for line in lines:
                seen.setdefault(normalize_line_name(line), line)
        for edge in self.graph.edges():
            seen.setdefault(normalize_line_name(edge.line), edge.line)
        return list(seen.values())

    def has_line(self, line):
        """Return True if a line with the same canonical name exists."""
        key = normalize_line_name(line)
        return any(normalize_line_name(existing) == key for existing in self.all_lines())

    def _require_station(self, name):
        """Return the station number for an exact station name or raise ValueError."""
        text = str(name).strip() if name is not None else ""
        if text not in self.station_to_number:
            raise ValueError(f"Unknown station '{name}'")
        return self.station_to_number[text]

    # ----------------------------------------------------------- construction

    def add_station(self, name, lines=()):
        """
        Add a station, or merge lines into an existing station.

        Returns:
            int: Station number.

        Raises:
            ValueError: If the name is empty.
        """
        text = str(name).strip() if name is not None else ""
        if not text:
            raise ValueError("Station name must not be empty")
        clean = [str(line).strip() for line in lines if str(line).strip()]
        if text in self.station_to_number:
            number = self.station_to_number[text]
            merged = _merge_lines(self.graph.station_lines.get(text, []), clean)
            self.graph.set_station_lines(text, merged)
            return number
        number = len(self.number_to_station)
        self.number_to_station.append(text)
        self.station_to_number[text] = number
        self.graph.add_vertex(number)
        self.graph.set_station_lines(text, _merge_lines([], clean))
        return number

    def add_connection(self, source, dest, distance, line):
        """
        Add a connection between two existing stations.

        Raises:
            DuplicateConnectionError: If the same pair is already connected on this line.
            ValueError: For unknown stations, self loops, or invalid distances.

        Returns:
            Edge: The created edge.
        """
        src_name = str(source).strip() if source is not None else ""
        dst_name = str(dest).strip() if dest is not None else ""
        src = self._require_station(src_name)
        dst = self._require_station(dst_name)
        if src == dst:
            raise ValueError("A station cannot be connected to itself")
        meters = _validate_distance(distance)
        line_text = str(line).strip() if line is not None else ""
        if not line_text:
            raise ValueError("Connection line must not be empty")
        key = normalize_line_name(line_text)
        for existing in self.graph.get_edges_between(src, dst):
            if normalize_line_name(existing.line) == key:
                raise DuplicateConnectionError(
                    f"Duplicate connection {src_name} - {dst_name} on {line_text}")
        edge = Edge(src, dst, meters, line_text)
        self.graph.add_edge(edge)
        return edge

    # ------------------------------------------------------------- data update

    def add_line(self, line_name, station_names, distances):
        """
        Add a new line with an ordered station sequence.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names (new names are created).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the line exists already or the input is invalid.
        """
        text = str(line_name).strip() if line_name is not None else ""
        if not text:
            raise ValueError("Line name must not be empty")
        if self.has_line(text):
            raise ValueError(f"Line '{text}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if any(not n for n in names):
            raise ValueError("Station names must not be empty")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must be one less than number of stations")
        checked = [_validate_distance(d) for d in distances]
        for name in names:
            self.add_station(name, [text])
        for i, meters in enumerate(checked):
            self.add_connection(names[i], names[i + 1], meters, text)

    def modify_station(self, name, new_name=None, lines=None):
        """
        Modify an existing station's name and/or lines.

        Args:
            name: Current official station name.
            new_name: New name (optional).
            lines: Replacement list of lines (optional).

        Raises:
            ValueError: If the station is unknown or the new name is taken.
        """
        number = self._require_station(name)
        current = str(name).strip()
        if lines is not None:
            clean = [str(line).strip() for line in lines if str(line).strip()]
            self.graph.set_station_lines(current, _merge_lines([], clean))
        if new_name is not None:
            target = str(new_name).strip()
            if not target:
                raise ValueError("New station name must not be empty")
            if target != current:
                if target in self.station_to_number:
                    raise ValueError(f"Station '{target}' already exists")
                del self.station_to_number[current]
                self.station_to_number[target] = number
                self.number_to_station[number] = target
                self.graph.station_lines[target] = self.graph.station_lines.pop(current)

    def update_distance(self, source, dest, distance, line=None):
        """
        Update the distance of the connection(s) between two stations.

        Args:
            source: Name of the first station.
            dest: Name of the second station.
            distance: New distance in meters.
            line: Optional line to restrict the update to.

        Returns:
            int: Number of connections updated.

        Raises:
            ValueError: If no matching connection exists or the distance is invalid.
        """
        a = self._require_station(source)
        b = self._require_station(dest)
        meters = _validate_distance(distance)
        key = normalize_line_name(line) if line is not None else None
        edges = [e for e in self.graph.get_edges_between(a, b)
                 if key is None or normalize_line_name(e.line) == key]
        if not edges:
            raise ValueError(f"No connection between '{source}' and '{dest}'")
        for edge in edges:
            edge.distance = meters
        return len(edges)

    def to_dict(self):
        """Export the network in the dataset format (see data_loader)."""
        stations = [
            {"name": name, "lines": list(self.graph.station_lines.get(name, []))}
            for name in self.number_to_station
        ]
        connections = []
        for edge in self.graph.edges():
            connections.append({
                "source": self.number_to_station[edge.source],
                "dest": self.number_to_station[edge.dest],
                "distance": edge.distance,
                "line": edge.line,
            })
        return {"stations": stations, "connections": connections}

    # ---------------------------------------------------------- integrity check

    def check_integrity(self):
        """
        Run data integrity checks.

        Checks performed:
            - Coverage of main lines and representative stations.
            - Connection validity (endpoints exist, positive distances).
            - Consistency between connection lines and station lines.
            - Distance plausibility.
            - Isolated stations and network connectivity.

        Returns:
            IntegrityReport
        """
        report = IntegrityReport()
        report.errors.extend(self.load_errors)
        report.warnings.extend(self.load_warnings)
        report.stats = {
            "stations": len(self.number_to_station),
            "connections": self.graph.num_edges(),
        }

        # Coverage of main lines.
        present = set()
        for lines in self.graph.station_lines.values():
            present.update(normalize_line_name(line) for line in lines)
        for edge in self.graph.edges():
            present.add(normalize_line_name(edge.line))
        for main in MAIN_LINES:
            if normalize_line_name(main) not in present:
                report.warnings.append(f"Main line '{main}' has no stations or connections in the data")

        # Representative stations.
        for line, reps in REPRESENTATIVE_STATIONS.items():
            for rep in reps:
                if rep not in self.station_to_number:
                    report.warnings.append(
                        f"Representative station '{rep}' of {line} is missing")

        # Connection checks.
        for edge in self.graph.edges():
            src_name = self.number_to_station[edge.source]
            dst_name = self.number_to_station[edge.dest]
            label = f"{src_name} - {dst_name} ({edge.line})"
            if edge.distance <= 0:
                report.errors.append(f"Non-positive distance on connection {label}")
            elif not (MIN_PLAUSIBLE_DISTANCE <= edge.distance <= MAX_PLAUSIBLE_DISTANCE):
                report.warnings.append(
                    f"Distance {edge.distance} m on connection {label} is outside the "
                    f"plausible range {MIN_PLAUSIBLE_DISTANCE}-{MAX_PLAUSIBLE_DISTANCE} m")
            key = normalize_line_name(edge.line)
            for endpoint in (src_name, dst_name):
                station_keys = {normalize_line_name(l)
                                for l in self.graph.station_lines.get(endpoint, [])}
                if key not in station_keys:
                    report.warnings.append(
                        f"Station '{endpoint}' is not listed on line '{edge.line}'")

        # Isolated stations.
        for number, name in enumerate(self.number_to_station):
            if not self.graph.adj(number):
                report.warnings.append(f"Station '{name}' has no connections")

        # Connectivity.
        seen = set()
        components = 0
        for number in range(len(self.number_to_station)):
            if number in seen:
                continue
            components += 1
            seen.add(number)
            queue = deque([number])
            while queue:
                v = queue.popleft()
                for edge in self.graph.adj(v):
                    w = edge.other(v)
                    if w not in seen:
                        seen.add(w)
                        queue.append(w)
        if components > 1:
            report.warnings.append(f"Network has {components} disconnected components")

        return report
