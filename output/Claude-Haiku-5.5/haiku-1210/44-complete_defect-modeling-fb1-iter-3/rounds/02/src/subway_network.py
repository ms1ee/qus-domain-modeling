"""Subway network façade.

Holds the raw dataset, assigns station numbers, builds the weighted graph, and
offers name resolution and data-update operations (adding lines, renaming or
re-assigning stations, updating distances). Every update rebuilds the graph.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Sequence

from data_loader import DATA_FILE_PATH, save_subway_data
from models import Edge, Graph


def _check_distance(distance: Any) -> None:
    """Validate that a distance is a positive number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if distance <= 0:
        raise ValueError("distance must be positive")


class SubwayNetwork:
    """Subway network built from the raw dataset.

    Args:
        data: Dataset dictionary with ``stations`` and ``connections`` lists.
            The dictionary is deep-copied, so later changes do not leak out.

    Attributes:
        graph: The weighted graph (vertices are station numbers).
        station_to_number: Mapping from station name to station number.
        number_to_station: Mapping from station number to station name.
    """

    def __init__(self, data: Dict[str, Any]) -> None:
        self._data: Dict[str, Any] = copy.deepcopy(data)
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.graph: Graph = Graph()
        self._line_names: List[str] = []
        self._folded_stations: Dict[str, str] = {}
        self._folded_lines: Dict[str, str] = {}
        self.rebuild()

    @property
    def data(self) -> Dict[str, Any]:
        """The raw dataset backing the network."""
        return self._data

    # ------------------------------------------------------------------ building
    def rebuild(self) -> None:
        """Rebuild station numbers, lookup tables and the graph from raw data."""
        stations = self._data.get("stations", [])
        connections = self._data.get("connections", [])

        lines_by_station: Dict[str, List[str]] = {}
        order: List[str] = []

        def register(name: str, lines: Sequence[str]) -> None:
            if name not in lines_by_station:
                lines_by_station[name] = []
                order.append(name)
            for line in lines:
                if line not in lines_by_station[name]:
                    lines_by_station[name].append(line)

        for station in stations:
            register(station["name"], station.get("lines", []))
        for conn in connections:
            register(conn["source"], [conn["line"]])
            register(conn["dest"], [conn["line"]])

        # Station numbers are assigned here, by the caller of Graph.
        self.station_to_number = {name: idx for idx, name in enumerate(order)}
        self.number_to_station = {idx: name for name, idx in self.station_to_number.items()}

        graph = Graph()
        graph.data_source = DATA_FILE_PATH
        for name in order:
            number = self.station_to_number[name]
            graph.add_vertex(number)
            graph.set_station_lines(name, lines_by_station[name])
        for conn in connections:
            graph.add_edge(
                Edge(
                    self.station_to_number[conn["source"]],
                    self.station_to_number[conn["dest"]],
                    conn["distance"],
                    conn["line"],
                )
            )
        self.graph = graph

        self._line_names = sorted({line for lines in lines_by_station.values() for line in lines})
        self._folded_stations = {name.casefold(): name for name in order}
        self._folded_lines = {line.casefold(): line for line in self._line_names}

    # ----------------------------------------------------------------- queries
    def station_names(self) -> List[str]:
        """Return all station names in numbering order."""
        return [self.number_to_station[i] for i in range(len(self.number_to_station))]

    def station_number(self, name: str) -> int:
        """Return the station number of a (standardized) station name.

        Raises:
            KeyError: If the station is unknown.
        """
        return self.station_to_number[name]

    def station_name(self, number: int) -> str:
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def line_names(self) -> List[str]:
        """Return all line names in alphabetical order."""
        return list(self._line_names)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the names of stations served by the given line."""
        return [name for name, lines in self.graph.station_lines.items() if line in lines]

    def transfer_stations(self) -> List[str]:
        """Return names of stations served by more than one line."""
        return [name for name in self.station_names() if self.graph.is_transfer_station(name)]

    def resolve_station(self, name: str) -> Optional[str]:
        """Standardize a user-provided station name.

        Whitespace is normalized and matching is case-insensitive.

        Returns:
            The official station name, or None if no station matches.
        """
        if not isinstance(name, str):
            return None
        cleaned = " ".join(name.split())
        if cleaned in self.station_to_number:
            return cleaned
        return self._folded_stations.get(cleaned.casefold())

    def resolve_line(self, name: str) -> Optional[str]:
        """Standardize a user-provided line name, or return None if unknown."""
        if not isinstance(name, str):
            return None
        cleaned = " ".join(name.split())
        if cleaned in self._line_names:
            return cleaned
        return self._folded_lines.get(cleaned.casefold())

    # ------------------------------------------------------------- data updates
    def add_line(self, line: str, stations: Sequence[str], distances: Sequence[int]) -> None:
        """Add a new line through an ordered list of stations.

        Args:
            line: Name of the new line.
            stations: Ordered station names of the line (at least two).
            distances: Distances in meters between consecutive stations.

        Raises:
            ValueError: If the line already exists or the input is invalid.
        """
        line = " ".join(str(line).split())
        if not line:
            raise ValueError("line name must not be empty")
        if line in self._line_names:
            raise ValueError(f"Line '{line}' already exists")
        stations = list(stations)
        if len(stations) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(stations)) != len(stations):
            raise ValueError("a line cannot contain duplicate stations")
        if len(distances) != len(stations) - 1:
            raise ValueError("one distance is required between consecutive stations")
        for distance in distances:
            _check_distance(distance)

        existing = {st["name"]: st for st in self._data["stations"]}
        for name in stations:
            if name in existing:
                lines = existing[name].setdefault("lines", [])
                if line not in lines:
                    lines.append(line)
            else:
                entry = {"name": name, "lines": [line]}
                self._data["stations"].append(entry)
                existing[name] = entry
        for idx, distance in enumerate(distances):
            self._data["connections"].append(
                {
                    "source": stations[idx],
                    "dest": stations[idx + 1],
                    "distance": int(distance),
                    "line": line,
                }
            )
        self.rebuild()

    def update_station(
        self,
        name: str,
        new_name: Optional[str] = None,
        lines: Optional[Sequence[str]] = None,
    ) -> None:
        """Rename a station and/or replace its line affiliations.

        Raises:
            KeyError: If the station is unknown.
            ValueError: If the new name is already used by another station.
        """
        entry = next((st for st in self._data["stations"] if st["name"] == name), None)
        if entry is None:
            raise KeyError(f"Station '{name}' not found")
        if new_name and new_name != name:
            new_name = " ".join(new_name.split())
            if any(st["name"] == new_name for st in self._data["stations"]):
                raise ValueError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self._data["connections"]:
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
        if lines is not None:
            entry["lines"] = list(dict.fromkeys(lines))
        self.rebuild()

    def update_distance(
        self,
        source: str,
        dest: str,
        distance: int,
        line: Optional[str] = None,
    ) -> int:
        """Update the distance of the connection(s) between two stations.

        Args:
            source: One endpoint station name.
            dest: The other endpoint station name.
            distance: New distance in meters.
            line: Optionally restrict the update to connections of this line.

        Returns:
            The number of connections updated.

        Raises:
            ValueError: If the distance is invalid.
            KeyError: If no matching connection exists.
        """
        _check_distance(distance)
        matches = [
            conn
            for conn in self._data["connections"]
            if {conn["source"], conn["dest"]} == {source, dest}
            and (line is None or conn["line"] == line)
        ]
        if not matches:
            raise KeyError(f"No connection between '{source}' and '{dest}'")
        for conn in matches:
            conn["distance"] = int(distance)
        self.rebuild()
        return len(matches)

    def save(self, path: str = DATA_FILE_PATH) -> None:
        """Persist the current dataset to a JSON file."""
        save_subway_data(self._data, path)
