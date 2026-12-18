"""Subway network model: stations, lines, connections and the graph.

``SubwayNetwork`` owns the authoritative network data (loaded from
``subway_data.json``), assigns station numbers, builds the ``Graph`` used by
path calculation, and supports data updates (adding lines, modifying
stations, updating distances). Every update rebuilds the graph.
"""

import re

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from models import Edge, Graph, normalize_line


def _clean(value) -> str:
    """Return a stripped string representation of ``value`` ('' for None)."""
    return "" if value is None else str(value).strip()


def normalize_station_name(name) -> str:
    """Return a canonical key for station-name matching.

    Ignores whitespace and case, and an optional trailing '站' suffix
    (e.g. "Xizhimen" / "西直门站" both match "西直门" after normalization).
    """
    text = re.sub(r"\s+", "", _clean(name))
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text.casefold()


def _validate_distance(value) -> int:
    """Validate a distance in meters and return it as a positive integer."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError("Distance must be finite")
    rounded = int(round(value))
    if rounded <= 0:
        raise ValueError("Distance must be positive")
    return rounded


class SubwayNetwork:
    """Beijing Subway network with graph representation and data management.

    Attributes:
        name: Display name of the network.
        data_source: Description of the data source.
        graph: The weighted undirected ``Graph`` (vertices are station numbers).
        station_to_number: Mapping station name -> station number.
        number_to_name: List mapping station number -> station name.
        load_issues: List of ``(severity, message)`` tuples found while loading.
    """

    def __init__(self, data=None, name="Beijing Subway", data_source=None):
        if data is None:
            data = load_subway_data(DATA_FILE_PATH)
            if data_source is None:
                data_source = DATA_FILE_PATH
        if not isinstance(data, dict):
            raise DataLoadError("Network data must be a dictionary")

        self.name = name
        self.data_source = data_source if data_source is not None else "in-memory data"
        self._station_lines = {}   # station name -> list[str] (insertion ordered)
        self._name_index = {}      # normalized name -> canonical name
        self._connections = []     # list of dicts: source, dest, distance, line
        self.load_issues = []      # list of (severity, message)

        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_name = []

        self._load(data)
        self._rebuild()

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    def _register_station(self, name, lines) -> str:
        """Create a station if needed, merge in ``lines``, and return its canonical name."""
        key = normalize_station_name(name)
        canonical = self._name_index.get(key)
        if canonical is None:
            canonical = _clean(name)
            self._name_index[key] = canonical
            self._station_lines[canonical] = []
        existing = self._station_lines[canonical]
        for line in lines:
            line = _clean(line)
            if line and not any(normalize_line(line) == normalize_line(x) for x in existing):
                existing.append(line)
        return canonical

    def _load(self, data):
        """Populate stations and connections from the raw dataset dictionary."""
        stations = data.get("stations")
        connections = data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise DataLoadError("Network data must contain 'stations' and 'connections' lists")

        for item in stations:
            if not isinstance(item, dict) or not _clean(item.get("name")):
                self.load_issues.append(("error", f"invalid station entry: {item!r}"))
                continue
            name = _clean(item.get("name"))
            if normalize_station_name(name) in self._name_index:
                self.load_issues.append(("warning", f"duplicate station entry '{name}' merged"))
            lines = item.get("lines") or []
            if not isinstance(lines, list):
                lines = [lines]
            self._register_station(name, lines)

        seen = set()
        for item in connections:
            try:
                src_raw = _clean(item["source"])
                dst_raw = _clean(item["dest"])
                line = _clean(item["line"])
                distance = _validate_distance(item["distance"])
            except (KeyError, TypeError, ValueError) as exc:
                self.load_issues.append(("error", f"invalid connection entry {item!r}: {exc}"))
                continue
            if not src_raw or not dst_raw or not line:
                self.load_issues.append(("error", f"incomplete connection entry {item!r}"))
                continue

            src = self._name_index.get(normalize_station_name(src_raw))
            if src is None:
                self.load_issues.append(
                    ("error", f"connection references unknown station '{src_raw}'")
                )
                src = self._register_station(src_raw, [])
            dst = self._name_index.get(normalize_station_name(dst_raw))
            if dst is None:
                self.load_issues.append(
                    ("error", f"connection references unknown station '{dst_raw}'")
                )
                dst = self._register_station(dst_raw, [])

            if src == dst:
                self.load_issues.append(("error", f"self-loop connection at '{src}'"))
                continue

            key = (min(src, dst), max(src, dst), normalize_line(line))
            if key in seen:
                self.load_issues.append(
                    ("warning", f"duplicate connection {src} - {dst} on {line} ignored")
                )
                continue
            seen.add(key)
            self._connections.append(
                {"source": src, "dest": dst, "distance": distance, "line": line}
            )

    def _rebuild(self):
        """Rebuild station numbering and the graph from the current data."""
        self.station_to_number = {}
        self.number_to_name = []
        self.graph = Graph()
        for name, lines in self._station_lines.items():
            number = len(self.number_to_name)
            self.number_to_name.append(name)
            self.station_to_number[name] = number
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, lines)
        for conn in self._connections:
            self.graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def resolve_station(self, text):
        """Return the canonical station name matching ``text``, or None if unknown."""
        if text is None:
            return None
        return self._name_index.get(normalize_station_name(text))

    def get_number(self, name) -> int:
        """Return the station number of a canonical station name.

        Raises:
            KeyError: If the station does not exist.
        """
        return self.station_to_number[name]

    def name_of(self, number) -> str:
        """Return the station name for a station number."""
        return self.number_to_name[number]

    def station_names(self) -> list:
        """Return all station names in numbering order."""
        return list(self._station_lines.keys())

    def lines_of(self, name) -> list:
        """Return the lines serving a station.

        Raises:
            KeyError: If the station does not exist.
        """
        canonical = self.resolve_station(name)
        if canonical is None:
            raise KeyError(name)
        return list(self._station_lines[canonical])

    def is_transfer_station(self, name) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def line_names(self) -> list:
        """Return the sorted list of all line names in the network."""
        names = set()
        for lines in self._station_lines.values():
            names.update(lines)
        for conn in self._connections:
            names.add(conn["line"])
        return sorted(names)

    def stations_on_line(self, line) -> list:
        """Return the names of the stations served by ``line``."""
        target = normalize_line(line)
        return [
            name
            for name, lines in self._station_lines.items()
            if any(normalize_line(x) == target for x in lines)
        ]

    def connections(self) -> list:
        """Return copies of all connection records."""
        return [dict(conn) for conn in self._connections]

    def find_connection(self, a, b, line=None):
        """Return the connection record between stations ``a`` and ``b`` or None."""
        ca = self.resolve_station(a)
        cb = self.resolve_station(b)
        if ca is None or cb is None:
            return None
        target_line = normalize_line(line) if line is not None else None
        for conn in self._connections:
            pair_ok = {conn["source"], conn["dest"]} == {ca, cb}
            line_ok = target_line is None or normalize_line(conn["line"]) == target_line
            if pair_ok and line_ok:
                return conn
        return None

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_line(self, line_name, station_names, distances_m):
        """Add a new line through an ordered list of stations.

        Existing stations are reused (and gain the new line); unknown names
        create new stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line (at least two).
            distances_m: Distances in meters between consecutive stations.

        Raises:
            ValueError: On invalid or conflicting input (nothing is changed).
        """
        line = _clean(line_name)
        if not line:
            raise ValueError("Line name must not be empty")
        if normalize_line(line) in {normalize_line(x) for x in self.line_names()}:
            raise ValueError(f"Line '{line}' already exists")
        names = [_clean(n) for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if any(not n for n in names):
            raise ValueError("Station names must not be empty")
        keys = [normalize_station_name(n) for n in names]
        if len(set(keys)) != len(keys):
            raise ValueError("Station names on a line must be unique")
        if len(distances_m) != len(names) - 1:
            raise ValueError("Number of distances must equal stations minus one")
        distances = [_validate_distance(d) for d in distances_m]

        canonical = [self._register_station(n, [line]) for n in names]
        for i, distance in enumerate(distances):
            self._connections.append(
                {"source": canonical[i], "dest": canonical[i + 1],
                 "distance": distance, "line": line}
            )
        self._rebuild()

    def modify_station(self, name, new_name=None, add_lines=None, remove_lines=None) -> str:
        """Modify a station's name and/or its lines.

        Returns:
            The canonical name of the station after modification.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is empty or already used by another station.
        """
        canonical = self.resolve_station(name)
        if canonical is None:
            raise KeyError(name)

        if new_name is not None:
            new = _clean(new_name)
            if not new:
                raise ValueError("New station name must not be empty")
            new_key = normalize_station_name(new)
            existing = self._name_index.get(new_key)
            if existing is not None and existing != canonical:
                raise ValueError(f"Station '{new}' already exists")
            self._station_lines = {
                (new if key == canonical else key): value
                for key, value in self._station_lines.items()
            }
            for conn in self._connections:
                if conn["source"] == canonical:
                    conn["source"] = new
                if conn["dest"] == canonical:
                    conn["dest"] = new
            del self._name_index[normalize_station_name(canonical)]
            self._name_index[new_key] = new
            canonical = new

        for line in add_lines or []:
            self._register_station(canonical, [line])

        for line in remove_lines or []:
            target = normalize_line(line)
            self._station_lines[canonical] = [
                x for x in self._station_lines[canonical] if normalize_line(x) != target
            ]

        self._rebuild()
        return canonical

    def update_distance(self, a, b, distance_m, line=None):
        """Update the distance of the connection between two stations.

        Raises:
            KeyError: If no matching connection exists.
            ValueError: If the distance is invalid.
        """
        conn = self.find_connection(a, b, line)
        if conn is None:
            raise KeyError(f"No connection between '{a}' and '{b}'")
        conn["distance"] = _validate_distance(distance_m)
        self._rebuild()
