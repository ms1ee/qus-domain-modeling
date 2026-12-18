"""Management of the subway network: station mapping, graph construction,
data update operations and data integrity checks."""

import difflib
from collections import deque

from errors import DataError, StationNotFoundError
from models import Edge, Graph, normalize_distance

# Plausible range of inter-station distances used by the accuracy check (meters).
MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 5000

# Representative stations of main lines used by the coverage check.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "天安门东", "国贸"],
    "Line 2": ["西直门", "建国门", "东直门"],
    "Line 4": ["圆明园", "海淀黄庄"],
    "Line 5": ["宋家庄", "北新桥"],
    "Line 6": ["海淀五路居", "北海北"],
    "Line 8": ["朱辛庄", "鼓楼大街"],
    "Line 10": ["巴沟", "十里河"],
    "Line 13": ["回龙观", "立水桥"],
    "Line 14": ["张郭庄", "北京南站"],
    "Line 15": ["望京西"],
    "Changping Line": ["西二旗"],
    "Yizhuang Line": ["亦庄火车站"],
    "Fangshan Line": ["郭公庄"],
    "Airport Line": ["T3航站楼"],
}


def normalize_station_name(name):
    """Return the station name with surrounding whitespace removed.

    Full-width spaces are converted to ordinary spaces before stripping.
    """
    if name is None:
        return ""
    return str(name).replace("\u3000", " ").strip()


class SubwayNetwork:
    """Holds the subway graph together with the station name <-> number mapping.

    Station numbers are assigned here (in order of first appearance) and are
    used as vertices of the Graph.

    Attributes:
        graph: The weighted undirected Graph.
        station_to_number: dict mapping official station name -> station number.
        number_to_station: list mapping station number -> station name.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = []
        self._undeclared_stations = set()

    @classmethod
    def from_data(cls, data):
        """Build a network from the dataset dictionary (see data_loader)."""
        network = cls()
        network._load(data)
        return network

    def _load(self, data):
        if not isinstance(data, dict):
            raise DataError("Subway data must be a dictionary")
        stations = data.get("stations", [])
        connections = data.get("connections", [])
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise DataError("'stations' and 'connections' must be lists")

        declared = set()
        for item in stations:
            try:
                name = normalize_station_name(item["name"])
                lines = item.get("lines", [])
            except (KeyError, TypeError, AttributeError) as exc:
                raise DataError(f"Malformed station entry: {item!r}") from exc
            if not isinstance(lines, list):
                raise DataError(f"Station '{name}' has non-list 'lines'")
            if not name:
                raise DataError("Station name must not be empty")
            declared.add(name)
            self._ensure_station(name, lines)

        for conn in connections:
            try:
                source = normalize_station_name(conn["source"])
                dest = normalize_station_name(conn["dest"])
                distance = conn["distance"]
                line = conn["line"]
            except (KeyError, TypeError) as exc:
                raise DataError(f"Malformed connection entry: {conn!r}") from exc
            for name in (source, dest):
                if name not in declared:
                    self._undeclared_stations.add(name)
            self._add_connection(source, dest, distance, line)

    def _ensure_station(self, name, lines=()):
        """Return the number of a station, creating it if necessary, and merge lines."""
        clean = normalize_station_name(name)
        if not clean:
            raise DataError("Station name must not be empty")
        number = self.station_to_number.get(clean)
        if number is None:
            number = len(self.number_to_station)
            self.station_to_number[clean] = number
            self.number_to_station.append(clean)
            self.graph.add_vertex(number)
            self.graph.set_station_lines(clean, [])
        if lines:
            merged = list(self.graph.station_lines.get(clean, []))
            for line in lines:
                line = str(line).strip()
                if line and line not in merged:
                    merged.append(line)
            self.graph.set_station_lines(clean, merged)
        return number

    def _add_connection(self, source, dest, distance, line):
        """Create an edge between two station names and add it to the graph."""
        line = str(line).strip() if line is not None else ""
        if not line:
            raise DataError(f"Connection {source} - {dest} has no line name")
        src = self._ensure_station(source)
        dst = self._ensure_station(dest)
        try:
            value = normalize_distance(distance)
        except ValueError as exc:
            raise DataError(f"Invalid distance for {source} - {dest}: {exc}") from exc
        edge = Edge(src, dst, value, line)
        self.graph.add_edge(edge)
        return edge

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def standardize(self, name):
        """Return the official station name matching ``name``, or None."""
        clean = normalize_station_name(name)
        return clean if clean in self.station_to_number else None

    def suggest(self, name, limit=3):
        """Return up to ``limit`` official station names similar to ``name``."""
        clean = normalize_station_name(name)
        return difflib.get_close_matches(clean, self.number_to_station, n=limit, cutoff=0.5)

    def resolve(self, name, role=None):
        """Return the station number for ``name``.

        Args:
            name: Station name entered by the user.
            role: Optional label such as "Starting" or "Ending" used in messages.

        Raises:
            StationNotFoundError: If the name is not an official station name.
        """
        clean = normalize_station_name(name)
        number = self.station_to_number.get(clean)
        if number is None:
            raise StationNotFoundError(clean, role, self.suggest(clean))
        return number

    def station_name(self, number):
        """Return the official name of a station number."""
        return self.number_to_station[number]

    def line_names(self):
        """Return a sorted list of all line names present in the network."""
        names = set()
        for lines in self.graph.station_lines.values():
            names.update(lines)
        return sorted(names)

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances):
        """Add a new line described by an ordered station list and segment distances.

        Args:
            line_name: Name of the new line.
            station_names: Ordered list of station names on the line. Existing
                stations (e.g. interchange stations) are reused.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Returns:
            int: Number of connections added.

        Raises:
            DataError: If the input is invalid or the line already exists.
        """
        line_name = str(line_name or "").strip()
        if not line_name:
            raise DataError("Line name must not be empty")
        if line_name in self.line_names():
            raise DataError(f"Line '{line_name}' already exists")
        stations = [normalize_station_name(s) for s in station_names]
        if len(stations) < 2:
            raise DataError("A line needs at least two stations")
        if any(not s for s in stations):
            raise DataError("Station names must not be empty")
        if len(distances) != len(stations) - 1:
            raise DataError("Number of distances must equal number of stations minus one")

        for name in stations:
            self._ensure_station(name, [line_name])
        for i, distance in enumerate(distances):
            self._add_connection(stations[i], stations[i + 1], distance, line_name)
        return len(distances)

    def rename_station(self, old_name, new_name):
        """Rename an existing station, keeping its number and connections."""
        number = self.resolve(old_name)
        new_clean = normalize_station_name(new_name)
        if not new_clean:
            raise DataError("New station name must not be empty")
        if new_clean in self.station_to_number and self.station_to_number[new_clean] != number:
            raise DataError(f"Station '{new_clean}' already exists")
        old_clean = self.number_to_station[number]
        del self.station_to_number[old_clean]
        self.station_to_number[new_clean] = number
        self.number_to_station[number] = new_clean
        lines = self.graph.station_lines.pop(old_clean, [])
        self.graph.set_station_lines(new_clean, lines)

    def update_station_lines(self, station_name, lines):
        """Replace the list of lines serving a station."""
        number = self.resolve(station_name)
        clean = self.number_to_station[number]
        self.graph.set_station_lines(clean, [str(l).strip() for l in lines if str(l).strip()])

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            source, dest: Station names.
            distance: New distance in meters.
            line: Optional line name to restrict which connection is updated.

        Returns:
            int: Number of edges updated.

        Raises:
            DataError: If no matching connection exists or the distance is invalid.
        """
        src = self.resolve(source)
        dst = self.resolve(dest)
        try:
            value = normalize_distance(distance)
        except ValueError as exc:
            raise DataError(str(exc)) from exc
        count = 0
        for edge in self.graph.adj(src):
            if edge.other(src) == dst and (line is None or edge.line == line):
                edge.weight = value
                count += 1
        if count == 0:
            raise DataError(f"No connection between '{source}' and '{dest}'" +
                            (f" on line '{line}'" if line else ""))
        return count

    # ------------------------------------------------------------------
    # Data integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            list[tuple[str, str]]: (level, message) pairs where level is
            "ERROR" or "WARNING". An empty list means the data is consistent.
        """
        issues = []

        def add(level, message):
            issues.append((level, message))

        # 1. Station coverage of representative stations of main lines.
        for label, names in REPRESENTATIVE_STATIONS.items():
            missing = [n for n in names if n not in self.station_to_number]
            if missing:
                add("WARNING", f"Coverage: {label} representative station(s) missing: {', '.join(missing)}")

        # 2. Station records.
        for name in sorted(self._undeclared_stations):
            add("WARNING", f"Station '{name}' appears in connections but not in the stations list")
        for name in self.number_to_station:
            if not self.graph.station_lines.get(name):
                add("WARNING", f"Station '{name}' has no line information")

        # 3. Connection integrity and distance accuracy.
        seen = set()
        for edge in self.graph.edges():
            src_name = self.number_to_station[edge.source]
            dst_name = self.number_to_station[edge.dest]
            label = f"{src_name} - {dst_name} ({edge.line})"
            if edge.source == edge.dest:
                add("ERROR", f"Connection {label} is a self-loop")
            if not isinstance(edge.weight, int) or edge.weight <= 0:
                add("ERROR", f"Connection {label} has invalid distance {edge.weight!r}")
            elif not (MIN_PLAUSIBLE_DISTANCE_M <= edge.weight <= MAX_PLAUSIBLE_DISTANCE_M):
                add("WARNING", f"Connection {label} distance {edge.weight} m is outside the plausible range "
                               f"{MIN_PLAUSIBLE_DISTANCE_M}-{MAX_PLAUSIBLE_DISTANCE_M} m")
            for endpoint in (src_name, dst_name):
                if edge.line not in self.graph.station_lines.get(endpoint, []):
                    add("WARNING", f"Connection {label}: line '{edge.line}' is not listed for station '{endpoint}'")
            key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
            if key in seen:
                add("WARNING", f"Duplicate connection {label}")
            seen.add(key)

        # 4. Connectivity of the whole network.
        if self.number_to_station:
            visited = {0}
            queue = deque([0])
            while queue:
                node = queue.popleft()
                for edge in self.graph.adj(node):
                    nxt = edge.other(node)
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            for number, name in enumerate(self.number_to_station):
                if number not in visited:
                    add("ERROR", f"Station '{name}' is not connected to the main network")

        return issues
