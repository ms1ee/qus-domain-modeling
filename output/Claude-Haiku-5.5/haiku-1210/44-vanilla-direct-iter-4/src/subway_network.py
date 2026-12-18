"""Subway network model: builds the graph from the dataset and manages station/line data.

Responsibilities:
    * import the station and connection dataset and build the weighted graph;
    * maintain ``station_to_number`` (station name -> number) and related maps;
    * standardize user-provided station and line names;
    * data update operations (add a line, modify a station, update a distance);
    * data integrity checks (coverage, connection consistency, distance accuracy).
"""

import re
import unicodedata
from collections import deque

from data_loader import DATA_FILE_PATH, load_subway_data
from errors import DataUpdateError, StationNotFoundError
from models import Edge, Graph

# Representative stations of the main lines used by the coverage check.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "天安门西", "西单", "建国门", "四惠"],
    "Line 2": ["西直门", "车公庄", "前门", "东直门"],
    "Line 4": ["公益西桥", "北京南站", "安河桥北"],
    "Line 5": ["天通苑北", "宋家庄", "东四"],
    "Line 6": ["草房", "呼家楼", "金台路"],
    "Line 8": ["朱辛庄", "奥林匹克公园", "鼓楼大街"],
    "Line 10": ["劲松", "西局"],
    "Line 13": ["大钟寺", "立水桥"],
    "Line 14": ["张郭庄"],
    "Line 15": ["望京西", "俸伯"],
    "Changping Line": ["西二旗", "昌平西山口"],
    "Yizhuang Line": ["宋家庄", "亦庄桥"],
    "Fangshan Line": ["郭公庄", "苏庄"],
    "Airport Line": ["T3航站楼", "东直门"],
}

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


def normalize_station_key(name: str) -> str:
    """Return a comparison key for a station name (full-width/half-width, spaces, '站' suffix ignored)."""
    text = unicodedata.normalize("NFKC", name).strip().lower()
    text = re.sub(r"\s+", "", text)
    if len(text) > 1 and text.endswith("站"):
        text = text[:-1]
    return text


def normalize_line_key(line: str) -> str:
    """Return a comparison key for a line name.

    'Line 1', 'line1', '1号线' and '1' all map to 'line1'.
    """
    text = unicodedata.normalize("NFKC", line).strip().lower()
    text = re.sub(r"\s+", "", text)
    match = re.search(r"(\d+)", text)
    if match and (text.startswith("line") or "号线" in text or text.isdigit()):
        return "line" + str(int(match.group(1)))
    return text


def _coerce_distance(value):
    """Convert a distance value to a rounded int, or None if invalid."""
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return int(round(number))


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        graph: ``Graph`` with station numbers as vertices and connections as edges.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        line_stations: dict line name -> ordered list of station names.
        load_warnings: list of warnings produced while importing the dataset.
    """

    def __init__(self, data=None, data_path=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(data_path)
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.line_stations = {}
        self.load_warnings = []
        self._name_index = {}
        self._next_number = 0
        self._listed_names = set()
        self._build(data)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build(self, data):
        for entry in data.get("stations", []):
            if not isinstance(entry, dict):
                self.load_warnings.append(f"Skipped malformed station entry: {entry!r}")
                continue
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                self.load_warnings.append(f"Skipped station entry without a name: {entry!r}")
                continue
            name = name.strip()
            raw_lines = entry.get("lines", [])
            if not isinstance(raw_lines, list):
                raw_lines = []
            lines = [str(line).strip() for line in raw_lines if str(line).strip()]
            if name in self._listed_names:
                self.load_warnings.append(f"Duplicate station entry '{name}'; lines merged")
            self._register_station(name, lines)
            self._listed_names.add(name)

        for conn in data.get("connections", []):
            if not isinstance(conn, dict):
                self.load_warnings.append(f"Skipped malformed connection entry: {conn!r}")
                continue
            src, dst, line = conn.get("source"), conn.get("dest"), conn.get("line")
            distance = _coerce_distance(conn.get("distance"))
            if not all(isinstance(x, str) and x.strip() for x in (src, dst, line)):
                self.load_warnings.append(f"Skipped connection with invalid names: {conn!r}")
                continue
            if distance is None or distance <= 0:
                self.load_warnings.append(f"Skipped connection with invalid distance: {conn!r}")
                continue
            src, dst, line = src.strip(), dst.strip(), line.strip()
            if src == dst:
                self.load_warnings.append(f"Skipped self-loop connection at '{src}'")
                continue
            for name in (src, dst):
                if name not in self._listed_names:
                    self.load_warnings.append(f"Connection references unlisted station '{name}'")
            if not self._add_connection(src, dst, distance, line):
                self.load_warnings.append(f"Duplicate connection {src} - {dst} on {line} ignored")

    def _register_station(self, name, lines=()):
        """Ensure a station exists in the network and record its lines. Returns its number."""
        if name not in self.station_to_number:
            number = self._next_number
            self._next_number += 1
            self.station_to_number[name] = number
            self.number_to_station[number] = name
            self.graph.add_vertex(number, name)
            self._name_index.setdefault(normalize_station_key(name), name)
        self.graph.station_lines.setdefault(name, [])
        for line in lines:
            self.graph.add_station_line(name, line)
            self._add_to_line(line, name)
        return self.station_to_number[name]

    def _add_to_line(self, line, name):
        stations = self.line_stations.setdefault(line, [])
        if name not in stations:
            stations.append(name)

    def _add_connection(self, src, dst, distance, line) -> bool:
        a = self._register_station(src, [line])
        b = self._register_station(dst, [line])
        return self.graph.add_edge(Edge(a, b, distance, line))

    def _rebuild_name_index(self):
        self._name_index = {}
        for name in self.station_to_number:
            self._name_index.setdefault(normalize_station_key(name), name)

    # ------------------------------------------------------------------
    # Lookup and standardization
    # ------------------------------------------------------------------
    def has_station(self, name) -> bool:
        return name in self.station_to_number

    def get_number(self, name) -> int:
        """Return the station number for an exact station name."""
        if name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def get_name(self, number) -> str:
        """Return the station name for a station number."""
        if number not in self.number_to_station:
            raise StationNotFoundError(f"Station number {number} does not exist")
        return self.number_to_station[number]

    def station_names(self):
        """Return all station names, sorted."""
        return sorted(self.station_to_number)

    def known_lines(self):
        """Return all line names, sorted."""
        return sorted(self.line_stations)

    def lines_of(self, name):
        """Return the sorted list of lines serving a station name."""
        return self.graph.lines_at(self.get_number(name))

    def is_transfer_station(self, name) -> bool:
        return len(self.lines_of(name)) > 1

    def transfer_stations(self):
        """Return sorted names of all multi-line interchange stations."""
        return sorted(name for name in self.station_to_number if self.is_transfer_station(name))

    def standardize_station(self, raw):
        """Map user input to an official station name, or return None if unknown.

        Matching ignores surrounding/inner whitespace, full-/half-width differences,
        letter case and the trailing '站' character.
        """
        if not isinstance(raw, str):
            return None
        text = raw.strip()
        if text in self.station_to_number:
            return text
        return self._name_index.get(normalize_station_key(text))

    def match_line(self, raw):
        """Map user input to an official line name, or return None if unknown."""
        if not isinstance(raw, str) or not raw.strip():
            return None
        key = normalize_line_key(raw)
        for line in self.known_lines():
            if normalize_line_key(line) == key:
                return line
        return None

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name, stations, distances):
        """Add a new line.

        Args:
            line_name: name of the new line.
            stations: ordered list of station names along the line (at least two).
                Unknown names create new stations.
            distances: distances in meters between consecutive stations
                (length ``len(stations) - 1``).

        Raises:
            DataUpdateError: if the input is invalid or the line already exists.
        """
        if not isinstance(line_name, str) or not line_name.strip():
            raise DataUpdateError("Line name must be a non-empty string")
        line_name = line_name.strip()
        if self.match_line(line_name) is not None:
            raise DataUpdateError(f"Line '{line_name}' already exists")
        if len(stations) < 2:
            raise DataUpdateError("A line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise DataUpdateError("Number of distances must equal number of stations minus one")

        names = []
        for raw in stations:
            std = self.standardize_station(raw) or (raw.strip() if isinstance(raw, str) else "")
            if not std:
                raise DataUpdateError("Station names must be non-empty strings")
            if std in names:
                raise DataUpdateError(f"Station '{std}' appears more than once on the line")
            names.append(std)

        dists = []
        for value in distances:
            distance = _coerce_distance(value)
            if distance is None or distance <= 0:
                raise DataUpdateError(f"Invalid distance: {value!r}")
            dists.append(distance)

        for name in names:
            self._register_station(name, [line_name])
        for i in range(len(names) - 1):
            a = self.station_to_number[names[i]]
            b = self.station_to_number[names[i + 1]]
            self.graph.add_edge(Edge(a, b, dists[i], line_name))
        return line_name

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Returns:
            The (possibly new) official name of the station.

        Raises:
            StationNotFoundError: if the station does not exist.
            DataUpdateError: if the new name is taken or the line list is empty.
        """
        current = self.standardize_station(name)
        if current is None:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        number = self.station_to_number[current]
        final = current

        if new_name is not None and new_name.strip() and new_name.strip() != current:
            target = new_name.strip()
            if target in self.station_to_number:
                raise DataUpdateError(f"Station '{target}' already exists")
            del self.station_to_number[current]
            self.station_to_number[target] = number
            self.number_to_station[number] = target
            self.graph.number_to_name[number] = target
            self.graph.rename_station(current, target)
            for station_list in self.line_stations.values():
                for index, station in enumerate(station_list):
                    if station == current:
                        station_list[index] = target
            final = target
            self._rebuild_name_index()

        if lines is not None:
            new_lines = [str(line).strip() for line in lines if str(line).strip()]
            if not new_lines:
                raise DataUpdateError("A station must belong to at least one line")
            self.graph.set_station_lines(final, new_lines)
            for line in new_lines:
                self._add_to_line(line, final)
        return final

    def update_distance(self, name_a, name_b, line, distance) -> bool:
        """Update the distance (meters) of the connection between two adjacent stations.

        Raises:
            StationNotFoundError: if a station does not exist.
            DataUpdateError: if the line or connection is unknown or the distance is invalid.
        """
        a = self.standardize_station(name_a)
        b = self.standardize_station(name_b)
        if a is None:
            raise StationNotFoundError(f"Station '{name_a}' does not exist")
        if b is None:
            raise StationNotFoundError(f"Station '{name_b}' does not exist")
        line_name = self.match_line(line)
        if line_name is None:
            raise DataUpdateError(f"Line '{line}' does not exist")
        value = _coerce_distance(distance)
        if value is None or value <= 0:
            raise DataUpdateError(f"Invalid distance: {distance!r}")
        if not self.graph.update_edge_distance(self.station_to_number[a],
                                               self.station_to_number[b],
                                               line_name, value):
            raise DataUpdateError(f"No connection between '{a}' and '{b}' on {line_name}")
        return True

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run data integrity checks.

        Returns:
            (errors, warnings): two lists of human-readable messages.
        """
        errors = []
        warnings = []

        # 1. Coverage of representative stations of the main lines.
        for line_name, representatives in REPRESENTATIVE_STATIONS.items():
            if self.match_line(line_name) is None:
                warnings.append(f"Main line '{line_name}' is not present in the data")
            for station in representatives:
                if self.standardize_station(station) is None:
                    warnings.append(f"Representative station '{station}' of {line_name} is missing")

        # 2. Connection integrity.
        for edge in self.graph.edges():
            src_name = self.number_to_station.get(edge.source)
            dst_name = self.number_to_station.get(edge.dest)
            if src_name is None or dst_name is None:
                errors.append(f"Connection {edge.source}-{edge.dest} references an unknown station")
                continue
            if edge.line not in self.graph.lines_at(edge.source) or \
                    edge.line not in self.graph.lines_at(edge.dest):
                warnings.append(f"Connection {src_name} - {dst_name} is on {edge.line}, "
                                f"which is not listed for both stations")
            reverse = [e for e in self.graph.neighbors(edge.dest)
                       if e.dest == edge.source and e.line == edge.line]
            if not reverse:
                errors.append(f"Connection {src_name} -> {dst_name} ({edge.line}) "
                              f"has no reverse direction")
            elif reverse[0].distance != edge.distance:
                errors.append(f"Connection {src_name} - {dst_name} has asymmetric distances")

            # 3. Distance accuracy.
            if edge.distance <= 0:
                errors.append(f"Connection {src_name} - {dst_name} has non-positive distance")
            elif not (MIN_REASONABLE_DISTANCE_M <= edge.distance <= MAX_REASONABLE_DISTANCE_M):
                warnings.append(f"Connection {src_name} - {dst_name} distance {edge.distance} m "
                                f"is outside the typical range")

        # 4. Stations without any connection.
        for name, number in self.station_to_number.items():
            if not self.graph.neighbors(number):
                warnings.append(f"Station '{name}' has no connections")

        # 5. Each line should form one connected piece.
        for line_name, station_names in self.line_stations.items():
            numbers = {self.station_to_number[n] for n in station_names if n in self.station_to_number}
            unvisited = set(numbers)
            components = 0
            while unvisited:
                components += 1
                start = unvisited.pop()
                queue = deque([start])
                while queue:
                    current = queue.popleft()
                    for edge in self.graph.neighbors(current):
                        if edge.line == line_name and edge.dest in unvisited:
                            unvisited.discard(edge.dest)
                            queue.append(edge.dest)
            if components > 1:
                warnings.append(f"Line '{line_name}' is split into {components} disconnected pieces")

        warnings = list(self.load_warnings) + warnings
        return errors, warnings
