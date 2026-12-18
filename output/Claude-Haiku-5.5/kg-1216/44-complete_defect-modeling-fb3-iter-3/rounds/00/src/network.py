"""Subway network model: station numbering, graph construction and data management."""

import json
from typing import Optional

from src.data_loader import DATA_FILE_PATH, load_subway_data
from src.models import Edge, Graph

STATION_NUMBER_PREFIX = "S"


def _coerce_distance(value):
    """Convert a raw distance value to int or float; raise on invalid values."""
    if isinstance(value, bool):
        raise TypeError("distance must be numeric")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    raise TypeError("distance must be numeric")


class SubwayNetwork:
    """Beijing Subway network: stations, lines, connections and the weighted graph.

    Station numbers (e.g. "S0001") are assigned by this class in dataset order and
    used as vertex identifiers in the Graph.

    Attributes:
        name: network name.
        data_source_path: path of the dataset the network was loaded from.
        station_to_number: dict mapping station name -> station number.
        graph: the Graph built from the current data.
        undeclared_stations: station names referenced by connections but missing
            from the station list (added automatically).
        invalid_connections: raw connection records whose distance could not be used.
    """

    def __init__(self, data: Optional[dict] = None, data_source_path=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(data_source_path)
        self.name = "Beijing Subway"
        self.data_source_path = data_source_path
        self._stations = []      # list of {"name": str, "lines": [str]}
        self._connections = []   # list of {"source", "dest", "distance", "line"}
        self._declared = set()
        self.undeclared_stations = []
        self.invalid_connections = []
        self.station_to_number = {}
        self._number_to_name = {}
        self.graph = Graph()
        self._load(data)
        self._build_graph()

    # ------------------------------------------------------------------ loading
    def _load(self, data: dict) -> None:
        """Copy raw dataset content into internal lists, keeping order and removing duplicates."""
        index = {}
        for entry in data.get("stations", []):
            name = str(entry.get("name", "")).strip()
            if not name or name in index:
                continue
            lines = [str(line).strip() for line in entry.get("lines", []) if str(line).strip()]
            index[name] = len(self._stations)
            self._stations.append({"name": name, "lines": list(dict.fromkeys(lines))})
            self._declared.add(name)

        for conn in data.get("connections", []):
            source = str(conn.get("source", "")).strip()
            dest = str(conn.get("dest", "")).strip()
            line = str(conn.get("line", "")).strip()
            for station in (source, dest):
                if station not in index:
                    index[station] = len(self._stations)
                    self._stations.append({"name": station, "lines": []})
                    self.undeclared_stations.append(station)
                # Make sure each endpoint lists the line that serves the connection.
                entry = self._stations[index[station]]
                if line and line not in entry["lines"]:
                    entry["lines"].append(line)
            self._connections.append({"source": source, "dest": dest,
                                      "distance": conn.get("distance"), "line": line})

    def _build_graph(self) -> None:
        """(Re)build station numbers and the weighted graph from internal lists."""
        self.station_to_number = {}
        self._number_to_name = {}
        self.graph = Graph()
        for i, station in enumerate(self._stations):
            number = f"{STATION_NUMBER_PREFIX}{i + 1:04d}"
            self.station_to_number[station["name"]] = number
            self._number_to_name[number] = station["name"]
            self.graph.add_vertex(number)
            self.graph.set_station_lines(station["name"], station["lines"])

        self.invalid_connections = []
        for conn in self._connections:
            try:
                distance = _coerce_distance(conn["distance"])
                edge = Edge(self.station_to_number[conn["source"]],
                            self.station_to_number[conn["dest"]],
                            distance, conn["line"])
            except (TypeError, ValueError):
                self.invalid_connections.append(dict(conn))
                continue
            self.graph.add_edge(edge)

    # ------------------------------------------------------------ queries
    @property
    def station_count(self) -> int:
        """Number of stations in the network."""
        return len(self._stations)

    @property
    def line_count(self) -> int:
        """Number of distinct lines in the network."""
        return len(self.line_names())

    def station_names(self) -> list:
        """Return all station names in dataset order."""
        return [s["name"] for s in self._stations]

    def declared_station_names(self) -> set:
        """Return names declared in the dataset's station list."""
        return set(self._declared)

    def line_names(self) -> list:
        """Return sorted distinct line names."""
        lines = set()
        for station in self._stations:
            lines.update(station["lines"])
        for conn in self._connections:
            if conn["line"]:
                lines.add(conn["line"])
        return sorted(lines)

    def connections(self) -> list:
        """Return copies of the raw connection records."""
        return [dict(c) for c in self._connections]

    def standardize_station_name(self, name: str) -> Optional[str]:
        """Map user input to the official station name.

        Whitespace is normalized and matching is case-insensitive when unambiguous.

        Returns:
            The official station name, or None if no station matches.
        """
        if name is None:
            return None
        key = " ".join(str(name).split())
        if not key:
            return None
        if key in self.station_to_number:
            return key
        folded = key.casefold()
        matches = [n for n in self.station_to_number if n.casefold() == folded]
        return matches[0] if len(matches) == 1 else None

    def number_of(self, name: str) -> str:
        """Return the station number of an official station name."""
        if name not in self.station_to_number:
            raise KeyError(f"unknown station '{name}'")
        return self.station_to_number[name]

    def name_of(self, number: str) -> str:
        """Return the official station name of a station number."""
        if number not in self._number_to_name:
            raise KeyError(f"unknown station number '{number}'")
        return self._number_to_name[number]

    def lines_of(self, name: str) -> list:
        """Return the lines serving a station."""
        for station in self._stations:
            if station["name"] == name:
                return list(station["lines"])
        raise KeyError(f"unknown station '{name}'")

    def transfer_stations(self) -> list:
        """Return names of stations served by more than one line."""
        return [s["name"] for s in self._stations if len(s["lines"]) > 1]

    def to_data(self) -> dict:
        """Return the network content in the dataset format."""
        return {
            "stations": [{"name": s["name"], "lines": list(s["lines"])} for s in self._stations],
            "connections": self.connections(),
        }

    # ------------------------------------------------------- data updates
    def add_line(self, line_name: str, station_names, distances) -> None:
        """Add a new line described by an ordered station sequence and segment distances.

        Args:
            line_name: name of the new line; must not already exist.
            station_names: ordered list of at least two station names.
            distances: list of positive integer distances (meters), one per segment.

        Raises:
            ValueError: On invalid or conflicting input.
        """
        line_name = str(line_name).strip()
        names = [" ".join(str(n).split()) for n in station_names]
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.line_names():
            raise ValueError(f"line '{line_name}' already exists")
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("a line cannot visit the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("one distance is required for each segment")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
                raise ValueError("segment distances must be positive numbers")

        index = {s["name"]: s for s in self._stations}
        for name in names:
            if name not in index:
                entry = {"name": name, "lines": []}
                self._stations.append(entry)
                index[name] = entry
            if line_name not in index[name]["lines"]:
                index[name]["lines"].append(line_name)
        for i, d in enumerate(distances):
            self._connections.append({"source": names[i], "dest": names[i + 1],
                                      "distance": d, "line": line_name})
        self._build_graph()

    def modify_station(self, old_name: str, new_name: Optional[str] = None,
                       lines=None) -> None:
        """Rename a station and/or replace its list of lines.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        entry = None
        for station in self._stations:
            if station["name"] == old_name:
                entry = station
                break
        if entry is None:
            raise KeyError(f"unknown station '{old_name}'")

        if new_name is not None:
            new_name = " ".join(str(new_name).split())
            if not new_name:
                raise ValueError("new station name must not be empty")
            if new_name != old_name:
                if new_name in self.station_to_number:
                    raise ValueError(f"station '{new_name}' already exists")
                entry["name"] = new_name
                for conn in self._connections:
                    if conn["source"] == old_name:
                        conn["source"] = new_name
                    if conn["dest"] == old_name:
                        conn["dest"] = new_name
                self._declared.discard(old_name)
                self._declared.add(new_name)
        if lines is not None:
            entry["lines"] = list(dict.fromkeys(str(l).strip() for l in lines if str(l).strip()))
        self._build_graph()

    def update_distance(self, station_a: str, station_b: str, distance) -> None:
        """Update the distance of every connection between two adjacent stations.

        Raises:
            ValueError: If no connection exists or the distance is invalid.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
            raise ValueError("distance must be a positive number of meters")
        pair = {station_a, station_b}
        matched = [c for c in self._connections if {c["source"], c["dest"]} == pair]
        if not matched:
            raise ValueError(f"no direct connection between '{station_a}' and '{station_b}'")
        for conn in matched:
            conn["distance"] = distance
        self._build_graph()

    def save(self, path: str) -> None:
        """Write the current network content to a JSON file in the dataset format."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_data(), handle, ensure_ascii=False, indent=2)
