"""Subway network management: builds the graph from data and supports updates."""
import copy
from typing import Any, Dict, Iterable, List, Optional

from data_loader import load_subway_data
from models import Edge, Graph


class UnknownStationError(ValueError):
    """Raised when a station name cannot be matched to an official station."""


class NetworkUpdateError(ValueError):
    """Raised when a data update request is invalid."""


def _normalize_name(name: str) -> str:
    """Normalize a name for loose comparison (ignores spaces and case)."""
    return "".join(str(name).split()).casefold()


class SubwayNetwork:
    """Subway network model built from the raw data dictionary.

    Station numbers are assigned here (in data order) and are used as the
    vertex identifiers of the ``Graph``.
    """

    def __init__(self, data: Optional[Dict[str, Any]] = None, name: str = "Beijing Subway"):
        if data is None:
            data = load_subway_data()
        self.name = name
        self._data = self._normalize_data(data)
        self.version = str(self._data["version"])
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.graph = Graph()
        self.build_warnings: List[str] = []
        self._build()

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _normalize_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate the raw structure and deep-copy it so callers cannot alias it."""
        if not isinstance(data, dict):
            raise ValueError("network data must be a dictionary")
        stations = data.get("stations")
        connections = data.get("connections")
        if not isinstance(stations, list) or not isinstance(connections, list):
            raise ValueError("network data must contain 'stations' and 'connections' lists")
        return {
            "version": data.get("version", "1.0"),
            "stations": copy.deepcopy(stations),
            "connections": copy.deepcopy(connections),
        }

    def _build(self) -> None:
        """(Re)build station numbering and the weighted graph from the data."""
        station_to_number: Dict[str, int] = {}
        number_to_station: Dict[int, str] = {}
        graph = Graph()
        warnings: List[str] = []

        for station in self._data["stations"]:
            name = station["name"]
            if name in station_to_number:
                warnings.append(f"duplicate station '{name}' ignored")
                continue
            number = len(station_to_number)
            station_to_number[name] = number
            number_to_station[number] = name
            graph.add_vertex(number)
            graph.set_station_lines(name, station.get("lines", []))

        for conn in self._data["connections"]:
            src, dst = conn["source"], conn["dest"]
            if src not in station_to_number or dst not in station_to_number:
                warnings.append(f"connection {src} - {dst} references an unknown station")
                continue
            graph.add_edge(Edge(station_to_number[src], station_to_number[dst],
                                int(conn["distance"]), conn["line"]))

        self.station_to_number = station_to_number
        self.number_to_station = number_to_station
        self.graph = graph
        self.build_warnings = warnings

    # ---------------------------------------------------------------- queries
    def station_names(self) -> List[str]:
        """All official station names in data order."""
        return list(self.station_to_number.keys())

    def has_station(self, name: str) -> bool:
        """Exact match check for an official station name."""
        return name in self.station_to_number

    def standardize_station(self, name: Optional[str]) -> Optional[str]:
        """Map user input to an official station name, or None if unknown."""
        if name is None:
            return None
        cleaned = str(name).strip()
        if cleaned in self.station_to_number:
            return cleaned
        key = _normalize_name(cleaned)
        for official in self.station_to_number:
            if _normalize_name(official) == key:
                return official
        return None

    def get_number(self, name: str) -> int:
        """Return the station number for a station name (case/space tolerant)."""
        official = self.standardize_station(name)
        if official is None:
            raise UnknownStationError(f"unknown station '{name}'")
        return self.station_to_number[official]

    def get_name(self, number: int) -> str:
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def lines_of_station(self, name: str) -> List[str]:
        """Lines serving the given (official) station name."""
        return self.graph.lines_of_station(name)

    def line_names(self) -> List[str]:
        """All distinct line names known to the network, sorted."""
        names = set()
        for station in self._data["stations"]:
            names.update(station.get("lines", []))
        for conn in self._data["connections"]:
            names.add(conn["line"])
        return sorted(names)

    def standardize_line(self, name: Optional[str]) -> Optional[str]:
        """Map user input to an official line name, or None if unknown."""
        if name is None:
            return None
        key = _normalize_name(name)
        for line in self.line_names():
            if _normalize_name(line) == key:
                return line
        return None

    def raw_data(self) -> Dict[str, Any]:
        """Return a deep copy of the raw network data."""
        return copy.deepcopy(self._data)

    # ---------------------------------------------------------------- updates
    def add_line(self, line_name: str, station_names: Iterable[str], distances: Iterable[int]) -> None:
        """Add a new line described by an ordered station list and segment distances.

        New stations are created on demand; existing stations gain the new line.
        """
        line_name = str(line_name).strip()
        stations = [str(s).strip() for s in station_names]
        dists = list(distances)
        if not line_name:
            raise NetworkUpdateError("line name must not be empty")
        if self.standardize_line(line_name) is not None:
            raise NetworkUpdateError(f"line '{line_name}' already exists")
        if len(stations) < 2:
            raise NetworkUpdateError("a line needs at least two stations")
        if len(dists) != len(stations) - 1:
            raise NetworkUpdateError("number of distances must equal number of stations minus one")
        if len(set(stations)) != len(stations):
            raise NetworkUpdateError("a line cannot list the same station twice")
        if any(int(d) <= 0 for d in dists):
            raise NetworkUpdateError("distances must be positive")

        index = {st["name"]: st for st in self._data["stations"]}
        for name in stations:
            if name not in index:
                new_station = {"name": name, "lines": [line_name]}
                self._data["stations"].append(new_station)
                index[name] = new_station
            elif line_name not in index[name].setdefault("lines", []):
                index[name]["lines"].append(line_name)

        for i, dist in enumerate(dists):
            self._data["connections"].append({
                "source": stations[i],
                "dest": stations[i + 1],
                "distance": int(dist),
                "line": line_name,
            })
        self._build()

    def modify_station(self, old_name: str, new_name: Optional[str] = None,
                       lines: Optional[Iterable[str]] = None) -> None:
        """Rename a station and/or replace the lines serving it."""
        target = self.standardize_station(old_name)
        if target is None:
            raise UnknownStationError(f"unknown station '{old_name}'")
        final_name = target
        if new_name is not None and str(new_name).strip():
            final_name = str(new_name).strip()
            if final_name != target and final_name in self.station_to_number:
                raise NetworkUpdateError(f"station '{final_name}' already exists")

        station = next(st for st in self._data["stations"] if st["name"] == target)
        if final_name != target:
            station["name"] = final_name
            for conn in self._data["connections"]:
                if conn["source"] == target:
                    conn["source"] = final_name
                if conn["dest"] == target:
                    conn["dest"] = final_name
        if lines is not None:
            station["lines"] = [str(l) for l in lines]
        self._build()

    def update_distance(self, a: str, b: str, distance: int, line: Optional[str] = None) -> None:
        """Update the distance of the connection(s) between two adjacent stations."""
        sa = self.standardize_station(a)
        sb = self.standardize_station(b)
        if sa is None or sb is None:
            raise UnknownStationError(f"unknown station in '{a}' / '{b}'")
        if int(distance) <= 0:
            raise NetworkUpdateError("distance must be positive")
        matched = 0
        for conn in self._data["connections"]:
            if {conn["source"], conn["dest"]} == {sa, sb} and (line is None or conn["line"] == line):
                conn["distance"] = int(distance)
                matched += 1
        if matched == 0:
            raise NetworkUpdateError(f"no connection between '{sa}' and '{sb}'")
        self._build()
