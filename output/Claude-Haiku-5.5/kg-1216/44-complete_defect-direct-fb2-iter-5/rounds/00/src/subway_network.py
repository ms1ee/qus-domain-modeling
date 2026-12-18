"""Subway network management.

Responsibilities:
    * Build the station-number mapping (station_to_number) and the weighted graph
      from the raw dataset.
    * Answer station and line queries (canonical names, transfer stations, ...).
    * Maintain the data: add lines, modify stations, update distances, save.
"""

import copy
from typing import Any, Dict, List, Optional

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data, validate_subway_data
from models import Edge, Graph


class SubwayNetworkError(Exception):
    """Base class for subway network data errors."""


class StationNotFoundError(SubwayNetworkError):
    """Raised when a station name is not part of the network."""


class SubwayNetwork:
    """In-memory model of the Beijing Subway network.

    Attributes:
        station_to_number: Mapping from station name to station number.
        number_to_station: Reverse mapping from station number to station name.
        line_stations: Mapping from line name to the stations it serves.
        graph: Weighted undirected graph (Graph) of the network.
    """

    def __init__(self, data: Dict[str, Any]) -> None:
        validate_subway_data(data)
        self._data: Dict[str, Any] = copy.deepcopy(data)
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.line_stations: Dict[str, List[str]] = {}
        self.graph = Graph()
        self._rebuild()

    @classmethod
    def from_file(cls, path: str = DATA_FILE_PATH) -> "SubwayNetwork":
        """Create a network from a subway data JSON file."""
        return cls(load_subway_data(path))

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _rebuild(self) -> None:
        """Rebuild the station mapping, graph and line index from the raw data."""
        station_lines: Dict[str, List[str]] = {}
        for station in self._data["stations"]:
            lines = station_lines.setdefault(station["name"], [])
            for line in station.get("lines", []):
                if line not in lines:
                    lines.append(line)
        for conn in self._data["connections"]:
            for name in (conn["source"], conn["dest"]):
                lines = station_lines.setdefault(name, [])
                if conn["line"] not in lines:
                    lines.append(conn["line"])

        graph = Graph()
        station_to_number: Dict[str, int] = {}
        number_to_station: Dict[int, str] = {}
        for name, lines in station_lines.items():
            number = len(station_to_number)
            station_to_number[name] = number
            number_to_station[number] = name
            graph.add_vertex(number)
            graph.set_station_lines(name, lines)

        for conn in self._data["connections"]:
            graph.add_edge(Edge(
                station_to_number[conn["source"]],
                station_to_number[conn["dest"]],
                int(round(conn["distance"])),
                conn["line"],
            ))

        line_stations: Dict[str, List[str]] = {}
        for name, lines in station_lines.items():
            for line in lines:
                line_stations.setdefault(line, []).append(name)

        self.graph = graph
        self.station_to_number = station_to_number
        self.number_to_station = number_to_station
        self.line_stations = line_stations

    def _find_station_entry(self, name: str) -> Optional[Dict[str, Any]]:
        """Return the raw station entry with the given name, if present."""
        for station in self._data["stations"]:
            if station["name"] == name:
                return station
        return None

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def has_station(self, name: str) -> bool:
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def canonical_station_name(self, name: Any) -> Optional[str]:
        """Standardize a user supplied station name.

        Whitespace is normalized and matching is case-insensitive. Returns the
        official name, or None if no unique match exists.
        """
        if not isinstance(name, str):
            return None
        cleaned = " ".join(name.split())
        if not cleaned:
            return None
        if cleaned in self.station_to_number:
            return cleaned
        folded = cleaned.casefold()
        matches = [n for n in self.station_to_number if n.casefold() == folded]
        return matches[0] if len(matches) == 1 else None

    def get_station_number(self, name: str) -> int:
        """Return the station number for a name.

        Raises:
            StationNotFoundError: if the station does not exist.
        """
        if name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def get_station_name(self, number: int) -> str:
        """Return the station name for a station number."""
        if number not in self.number_to_station:
            raise StationNotFoundError(f"No station with number {number}")
        return self.number_to_station[number]

    def station_names(self) -> List[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number.keys())

    def lines(self) -> List[str]:
        """Return all line names sorted alphabetically."""
        return sorted(self.line_stations.keys())

    def stations_on_line(self, line: str) -> List[str]:
        """Return the stations served by a line (empty list if unknown)."""
        return list(self.line_stations.get(line, []))

    def lines_of(self, name: str) -> List[str]:
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.graph.station_lines.get(name, []))

    def is_transfer_station(self, name: str) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self.lines_of(name)) > 1

    def transfer_stations(self) -> List[str]:
        """Return the names of all multi-line interchange stations, sorted."""
        return sorted(name for name in self.station_to_number if self.is_transfer_station(name))

    def to_dict(self) -> Dict[str, Any]:
        """Return a deep copy of the raw dataset."""
        return copy.deepcopy(self._data)

    # ------------------------------------------------------------------
    # Data updates
    # ------------------------------------------------------------------
    def add_line(self, line_name: str, station_names: List[str], distances: List[int]) -> None:
        """Add a new line with an ordered station sequence.

        Args:
            line_name: Name of the new line (must not exist yet).
            station_names: Ordered stations of the line (at least two, no duplicates).
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            SubwayNetworkError: if the input is invalid.
        """
        if not isinstance(line_name, str) or not line_name.strip():
            raise SubwayNetworkError("Line name must be a non-empty string")
        if line_name in self.line_stations:
            raise SubwayNetworkError(f"Line '{line_name}' already exists")
        if len(station_names) < 2:
            raise SubwayNetworkError("A line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise SubwayNetworkError("A line cannot contain duplicate stations")
        if len(distances) != len(station_names) - 1:
            raise SubwayNetworkError("Number of distances must equal number of stations minus one")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
                raise SubwayNetworkError("Distances must be positive numbers")

        for name in station_names:
            entry = self._find_station_entry(name)
            if entry is None:
                self._data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in entry["lines"]:
                entry["lines"].append(line_name)

        for i, d in enumerate(distances):
            self._data["connections"].append({
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": int(round(d)),
                "line": line_name,
            })
        self._rebuild()

    def modify_station(self, old_name: str, new_name: Optional[str] = None,
                       add_lines: Optional[List[str]] = None,
                       remove_lines: Optional[List[str]] = None) -> None:
        """Rename a station and/or change its line affiliations.

        Raises:
            StationNotFoundError: if old_name does not exist.
            SubwayNetworkError: if new_name is already used.
        """
        if old_name not in self.station_to_number:
            raise StationNotFoundError(f"Station '{old_name}' does not exist")

        target = old_name
        if new_name and new_name != old_name:
            if new_name in self.station_to_number:
                raise SubwayNetworkError(f"Station '{new_name}' already exists")
            target = new_name
            for station in self._data["stations"]:
                if station["name"] == old_name:
                    station["name"] = new_name
            for conn in self._data["connections"]:
                if conn["source"] == old_name:
                    conn["source"] = new_name
                if conn["dest"] == old_name:
                    conn["dest"] = new_name

        entry = self._find_station_entry(target)
        if entry is None:
            entry = {"name": target, "lines": []}
            self._data["stations"].append(entry)

        for line in add_lines or []:
            if line not in entry["lines"]:
                entry["lines"].append(line)
        for line in remove_lines or []:
            if line in entry["lines"]:
                entry["lines"].remove(line)
        self._rebuild()

    def update_distance(self, source: str, dest: str, distance: int,
                        line: Optional[str] = None) -> int:
        """Update the distance of the connection(s) between two stations.

        Args:
            source: One station name.
            dest: The adjacent station name.
            distance: New distance in meters (positive).
            line: Restrict the update to connections on this line, if given.

        Returns:
            Number of connections updated.

        Raises:
            SubwayNetworkError: if the distance is invalid or no connection matches.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise SubwayNetworkError("Distance must be a positive number")
        matched = 0
        for conn in self._data["connections"]:
            pair_matches = {conn["source"], conn["dest"]} == {source, dest}
            if pair_matches and (line is None or conn["line"] == line):
                conn["distance"] = int(round(distance))
                matched += 1
        if matched == 0:
            raise SubwayNetworkError(f"No connection found between '{source}' and '{dest}'")
        self._rebuild()
        return matched

    def save(self, path: str = DATA_FILE_PATH) -> None:
        """Persist the current dataset to a JSON file."""
        save_subway_data(self._data, path)
