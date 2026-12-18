"""Data management: loads the network, builds the graph, and supports updates.

Station numbers are assigned here (the graph does not assign them). The
``station_to_number`` dictionary maps official station names to numbers.
"""

import re
from typing import Dict, Iterator, List, Optional, Sequence

from data_loader import DATA_FILE_PATH, load_subway_data
from models import DataError, Edge, Graph, InputValidationError, Line, Station


def _normalize(text: str) -> str:
    """Normalize a name for loose matching: remove whitespace and lowercase."""
    return re.sub(r"\s+", "", str(text)).lower()


class DataManager:
    """Owns the subway network data and the graph built from it.

    Attributes:
        sourceFile: Path of the dataset file.
        graph: Weighted undirected graph of stations.
        station_to_number: Official station name -> station number.
        number_to_station: Station number -> official station name.
        lines: Line name -> Line object.
        line_stations: Line name -> list of station names on that line.
        load_errors: Problems that prevented an entry from being loaded.
        load_warnings: Non-fatal problems found while loading.
    """

    def __init__(self, source_file: str = DATA_FILE_PATH) -> None:
        self.sourceFile = source_file
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.lines: Dict[str, Line] = {}
        self.line_stations: Dict[str, List[str]] = {}
        self.load_errors: List[str] = []
        self.load_warnings: List[str] = []
        self.raw_data: dict = {}
        self._next_id: int = 0
        self._station_index: Dict[str, str] = {}
        self._line_index: Dict[str, str] = {}
        self._load()

    # -- loading -------------------------------------------------------------

    def _load(self) -> None:
        """Read the dataset and build the graph and lookup tables."""
        self.raw_data = load_subway_data(self.sourceFile)

        for item in self.raw_data.get("stations", []):
            if not isinstance(item, dict):
                self.load_errors.append(f"Invalid station entry: {item!r}")
                continue
            name = str(item.get("name", "")).strip()
            lines = [str(x).strip() for x in item.get("lines", []) if str(x).strip()]
            if not name:
                self.load_errors.append("Station entry without a name was skipped")
                continue
            if name in self.station_to_number:
                self.load_warnings.append(f"Duplicate station '{name}' was skipped")
                continue
            self._register_station(name, lines)

        for connection in self.raw_data.get("connections", []):
            self._load_connection(connection)

    def _register_line(self, line_name: str) -> None:
        """Create the Line entry if it does not exist yet."""
        if line_name not in self.lines:
            self.lines[line_name] = Line(lineId=line_name, name=line_name)
            self.line_stations[line_name] = []
            self._line_index[_normalize(line_name)] = line_name

    def _register_station(self, name: str, lines: Sequence[str]) -> int:
        """Create a station node with the given lines and return its number."""
        number = self._next_id
        self._next_id += 1
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_node(number)
        self.graph.set_station_lines(name, list(lines))
        self._station_index[_normalize(name)] = name
        for line in lines:
            self._register_line(line)
            if name not in self.line_stations[line]:
                self.line_stations[line].append(name)
        return number

    def _load_connection(self, connection: object) -> None:
        """Validate one connection record and add it to the graph."""
        try:
            source = str(connection["source"]).strip()  # type: ignore[index]
            dest = str(connection["dest"]).strip()  # type: ignore[index]
            line = str(connection["line"]).strip()  # type: ignore[index]
            distance = float(connection["distance"])  # type: ignore[index]
        except (KeyError, TypeError, ValueError):
            self.load_errors.append(f"Malformed connection entry: {connection!r}")
            return

        a = self.station_to_number.get(source)
        b = self.station_to_number.get(dest)
        if a is None or b is None:
            self.load_errors.append(
                f"Connection {source} - {dest} references an unknown station"
            )
            return
        if a == b:
            self.load_errors.append(f"Connection from {source} to itself was skipped")
            return
        if distance <= 0:
            self.load_errors.append(
                f"Connection {source} - {dest} has non-positive distance {distance}"
            )
            return

        self._register_line(line)
        for name in (source, dest):
            if name not in self.line_stations[line]:
                self.line_stations[line].append(name)
        self.graph.add_edge(Edge(a, b, distance, line))

    # -- lookups -------------------------------------------------------------

    def station_names(self) -> List[str]:
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def line_names(self) -> List[str]:
        """Return all line names, sorted."""
        return sorted(self.lines)

    def has_station(self, name: str) -> bool:
        """Return True if the exact official station name exists."""
        return name in self.station_to_number

    def standardize_station_name(self, raw: Optional[str]) -> Optional[str]:
        """Map user input to the official station name (case/space insensitive).

        Returns:
            The official name, or None if no station matches.
        """
        if raw is None:
            return None
        text = str(raw).strip()
        if text in self.station_to_number:
            return text
        return self._station_index.get(_normalize(text))

    def standardize_line_name(self, raw: Optional[str]) -> Optional[str]:
        """Map user input to an official line name.

        A bare number such as ``"1"`` is interpreted as ``"Line 1"``.
        """
        if raw is None:
            return None
        text = str(raw).strip()
        if text in self.lines:
            return text
        key = _normalize(text)
        if key in self._line_index:
            return self._line_index[key]
        if key.isdigit():
            return self._line_index.get(_normalize(f"Line {text}"))
        return None

    def get_station_number(self, name: str) -> int:
        """Return the number of an official station name."""
        number = self.station_to_number.get(name)
        if number is None:
            raise InputValidationError(f"Station '{name}' does not exist")
        return number

    def get_station_name(self, number: int) -> str:
        """Return the official name of a station number."""
        name = self.number_to_station.get(number)
        if name is None:
            raise InputValidationError(f"Station number {number} does not exist")
        return name

    def get_station_lines(self, name: str) -> List[str]:
        """Return the lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.get_station_lines(name)) > 1

    def get_station(self, name: str) -> Station:
        """Return a Station model for an official station name."""
        number = self.get_station_number(name)
        return Station(stationId=number, name=name, isTransfer=self.is_transfer_station(name))

    def get_line_stations(self, line: str) -> List[str]:
        """Return the station names on a line."""
        return list(self.line_stations.get(line, []))

    def iter_edges(self) -> Iterator[Edge]:
        """Iterate over every undirected connection once."""
        return self.graph.undirected_edges()

    # -- updates -------------------------------------------------------------

    def add_line(self, line_name: str, station_names: Sequence[str], distances: Sequence[float]) -> None:
        """Add a new line made of consecutive stations.

        Existing stations are reused (and gain the new line); unknown station
        names create new stations. ``distances[i]`` is the distance in meters
        between ``station_names[i]`` and ``station_names[i + 1]``.

        Raises:
            InputValidationError: If the input is inconsistent. The data is
                left unchanged in that case.
        """
        name = str(line_name).strip()
        if not name:
            raise InputValidationError("Line name cannot be empty")
        if self.standardize_line_name(name) is not None:
            raise InputValidationError(f"Line '{name}' already exists")

        stations = [str(s).strip() for s in station_names]
        if len(stations) < 2:
            raise InputValidationError("A line needs at least two stations")
        if len({_normalize(s) for s in stations}) != len(stations):
            raise InputValidationError("A line cannot repeat a station")
        if len(distances) != len(stations) - 1:
            raise InputValidationError("Number of distances must be one less than stations")

        parsed: List[float] = []
        for value in distances:
            try:
                number = float(value)
            except (TypeError, ValueError) as exc:
                raise InputValidationError(f"Invalid distance {value!r}") from exc
            if number <= 0:
                raise InputValidationError("Distances must be positive")
            parsed.append(number)

        resolved = [self.standardize_station_name(s) or s for s in stations]

        self._register_line(name)
        ids: List[int] = []
        for station in resolved:
            if station in self.station_to_number:
                lines = self.graph.station_lines.setdefault(station, [])
                if name not in lines:
                    lines.append(name)
                if station not in self.line_stations[name]:
                    self.line_stations[name].append(station)
                ids.append(self.station_to_number[station])
            else:
                ids.append(self._register_station(station, [name]))

        for a, b, distance in zip(ids, ids[1:], parsed):
            self.graph.add_edge(Edge(a, b, distance, name))

    def modify_station(
        self,
        old_name: str,
        new_name: Optional[str] = None,
        lines: Optional[Sequence[str]] = None,
    ) -> str:
        """Rename a station and/or replace the lines serving it.

        Returns:
            The station's official name after the modification.

        Raises:
            InputValidationError: If the station is unknown, the new name is
                taken, or the new line list is empty.
        """
        current = self.standardize_station_name(old_name)
        if current is None:
            raise InputValidationError(f"Station '{old_name}' does not exist")

        if new_name is not None and str(new_name).strip() and str(new_name).strip() != current:
            target = str(new_name).strip()
            if self.standardize_station_name(target) is not None:
                raise InputValidationError(f"Station '{target}' already exists")
            number = self.station_to_number.pop(current)
            self.station_to_number[target] = number
            self.number_to_station[number] = target
            self.graph.station_lines[target] = self.graph.station_lines.pop(current, [])
            self._station_index.pop(_normalize(current), None)
            self._station_index[_normalize(target)] = target
            for line in self.graph.station_lines[target]:
                stations = self.line_stations.get(line, [])
                if current in stations:
                    stations[stations.index(current)] = target
            current = target

        if lines is not None:
            new_lines = [str(x).strip() for x in lines if str(x).strip()]
            if not new_lines:
                raise InputValidationError("A station must belong to at least one line")
            for line in new_lines:
                self._register_line(line)
            for line in self.graph.station_lines.get(current, []):
                if line not in new_lines and current in self.line_stations.get(line, []):
                    self.line_stations[line].remove(current)
            for line in new_lines:
                if current not in self.line_stations[line]:
                    self.line_stations[line].append(current)
            self.graph.set_station_lines(current, new_lines)

        return current

    def update_distance(
        self,
        station_a: str,
        station_b: str,
        distance: float,
        line: Optional[str] = None,
    ) -> int:
        """Update the distance of the connection(s) between two stations.

        Returns:
            Number of connections updated.

        Raises:
            InputValidationError: If a station is unknown, the distance is not
                positive, or no connection exists.
        """
        a_name = self.standardize_station_name(station_a)
        b_name = self.standardize_station_name(station_b)
        if a_name is None or b_name is None:
            raise InputValidationError("Both stations must exist")
        try:
            value = float(distance)
        except (TypeError, ValueError) as exc:
            raise InputValidationError(f"Invalid distance {distance!r}") from exc
        if value <= 0:
            raise InputValidationError("Distance must be positive")
        count = self.graph.update_edge_distance(
            self.station_to_number[a_name], self.station_to_number[b_name], value, line
        )
        if count == 0:
            raise InputValidationError(f"No connection between '{a_name}' and '{b_name}'")
        return count
