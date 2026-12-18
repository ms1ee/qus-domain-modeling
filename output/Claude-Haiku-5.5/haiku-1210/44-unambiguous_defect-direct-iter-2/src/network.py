"""Subway network management.

``SubwayNetwork`` owns the station registry (name <-> number mapping), the
``Graph`` built from the dataset, and the operations that maintain stations,
lines and adjacency relationships (adding lines, modifying stations and
updating distances).
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from data_loader import load_subway_data
from models import (
    Edge,
    Graph,
    canonical_line_name,
    line_key,
    normalize_station_name,
)


def _clean_name(name: object) -> str:
    """Strip and collapse whitespace in a name."""
    return " ".join(str(name).split())


def _merge_lines(base: Iterable[str], extra: Iterable[str]) -> List[str]:
    """Return ``base`` followed by the items of ``extra`` not already present."""
    merged: List[str] = []
    for line in list(base) + list(extra):
        if line not in merged:
            merged.append(line)
    return merged


def _validate_distance(distance: object) -> int:
    """Convert a distance to a positive integer number of meters."""
    if isinstance(distance, bool):
        raise ValueError("distance must be an integer number of meters")
    try:
        value = int(distance)  # type: ignore[call-overload]
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be an integer number of meters") from exc
    if value <= 0:
        raise ValueError("distance must be positive")
    return value


class SubwayNetwork:
    """Station registry and weighted undirected graph of the subway network.

    Attributes:
        graph: The ``Graph`` instance holding adjacency lists and station lines.
        station_to_number: Mapping from canonical station name to station number.
        number_to_station: Mapping from station number to canonical station name.
        connections: Raw connection records, kept in the dataset format.
    """

    def __init__(self, data: Optional[Dict[str, object]] = None) -> None:
        if data is None:
            data = load_subway_data()
        self.graph = Graph()
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.connections: List[Dict[str, object]] = []
        self._name_index: Dict[str, str] = {}
        self._next_number = 0
        self._build(data)

    # ------------------------------------------------------------------ build
    def _build(self, data: Dict[str, object]) -> None:
        """Populate the registry and graph from a dataset dictionary."""
        for item in data.get("stations", []):  # type: ignore[union-attr]
            self.add_station(str(item["name"]), item.get("lines", []))
        for conn in data.get("connections", []):  # type: ignore[union-attr]
            source = self.add_station(str(conn["source"]))
            dest = self.add_station(str(conn["dest"]))
            self._link(source, dest, int(conn["distance"]), str(conn["line"]))

    # -------------------------------------------------------------- lookups
    def resolve_station(self, name: object) -> Optional[str]:
        """Return the canonical station name matching ``name``, or None."""
        return self._name_index.get(normalize_station_name(name))

    def has_station(self, name: object) -> bool:
        """Return True if a station matching ``name`` exists."""
        return self.resolve_station(name) is not None

    def station_number(self, name: object) -> int:
        """Return the station number of ``name``.

        Raises:
            KeyError: If the station does not exist.
        """
        canonical = self.resolve_station(name)
        if canonical is None:
            raise KeyError("unknown station: %s" % name)
        return self.station_to_number[canonical]

    def station_name(self, number: int) -> str:
        """Return the station name for a station number.

        Raises:
            KeyError: If the number is unknown.
        """
        return self.number_to_station[number]

    def lines_of(self, name: object) -> List[str]:
        """Return the lines serving a station.

        Raises:
            KeyError: If the station does not exist.
        """
        canonical = self.resolve_station(name)
        if canonical is None:
            raise KeyError("unknown station: %s" % name)
        return self.graph.get_station_lines(canonical)

    def all_station_names(self) -> List[str]:
        """Return all canonical station names ordered by station number."""
        return [self.number_to_station[n] for n in sorted(self.number_to_station)]

    def line_names(self) -> List[str]:
        """Return the sorted display names of all lines in the connection data."""
        return sorted({canonical_line_name(rec["line"]) for rec in self.connections})

    def transfer_stations(self) -> List[str]:
        """Return the names of stations serving more than one line."""
        result = []
        for name in self.all_station_names():
            keys = {line_key(line) for line in self.lines_of(name)}
            if len(keys) > 1:
                result.append(name)
        return result

    # ------------------------------------------------------------ internals
    def add_station(self, name: object, lines: Iterable[str] = ()) -> str:
        """Register a station, or merge lines into it if it already exists.

        Returns:
            The canonical station name.

        Raises:
            ValueError: If the name is empty.
        """
        clean = _clean_name(name)
        if not clean:
            raise ValueError("station name must not be empty")
        existing = self.resolve_station(clean)
        if existing is not None:
            merged = _merge_lines(self.graph.get_station_lines(existing), [str(l) for l in lines])
            self.graph.set_station_lines(existing, merged)
            return existing
        number = self._next_number
        self._next_number += 1
        self.station_to_number[clean] = number
        self.number_to_station[number] = clean
        self._name_index[normalize_station_name(clean)] = clean
        self.graph.add_vertex(number)
        self.graph.set_station_lines(clean, _merge_lines([], [str(l) for l in lines]))
        return clean

    def _require(self, name: object) -> str:
        """Return the canonical name of an existing station.

        Raises:
            ValueError: If the station does not exist.
        """
        canonical = self.resolve_station(name)
        if canonical is None:
            raise ValueError("station '%s' does not exist" % name)
        return canonical

    def _find_edges(self, u: int, v: int, line: Optional[str] = None) -> List[Edge]:
        """Return edges joining two station numbers, optionally on one line."""
        result = []
        for edge in self.graph.adj(u):
            if edge.other(u) != v:
                continue
            if line is None or line_key(edge.line) == line_key(line):
                result.append(edge)
        return result

    def _link(self, source: str, dest: str, distance: int, line: str) -> Edge:
        """Create an edge between two registered stations and record it."""
        u = self.station_to_number[source]
        v = self.station_to_number[dest]
        edge = Edge(u, v, distance, line)
        self.graph.add_edge(edge)
        self.connections.append(
            {"source": source, "dest": dest, "distance": distance, "line": line}
        )
        return edge

    # ------------------------------------------------------------- updates
    def add_connection(self, source: str, dest: str, distance: object, line: str) -> None:
        """Add a connection between two existing stations.

        Raises:
            ValueError: If a station is unknown, the distance is invalid or the
                connection already exists.
        """
        s = self._require(source)
        d = self._require(dest)
        if s == d:
            raise ValueError("a station cannot be connected to itself")
        meters = _validate_distance(distance)
        line_name = _clean_name(line)
        if not line_name:
            raise ValueError("line name must not be empty")
        if self._find_edges(self.station_to_number[s], self.station_to_number[d], line_name):
            raise ValueError("connection between '%s' and '%s' on %s already exists" % (s, d, line_name))
        self._link(s, d, meters, line_name)
        for name in (s, d):
            self.graph.set_station_lines(
                name, _merge_lines(self.graph.get_station_lines(name), [line_name])
            )

    def add_line(self, line_name: str, station_names: List[str], distances: List[object]) -> None:
        """Add a new line described by an ordered list of stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names of the line. Unknown stations
                are created; known stations gain the new line.
            distances: Distance in meters between consecutive stations.

        Raises:
            ValueError: If the line exists, the lists are inconsistent or a
                distance is invalid.
        """
        name = _clean_name(line_name)
        if not name:
            raise ValueError("line name must not be empty")
        if line_key(name) in {line_key(l) for l in self.line_names()}:
            raise ValueError("line '%s' already exists" % name)
        names = [_clean_name(n) for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("expected %d distances, got %d" % (len(names) - 1, len(distances)))
        meters = [_validate_distance(d) for d in distances]
        for first, second in zip(names, names[1:]):
            if normalize_station_name(first) == normalize_station_name(second):
                raise ValueError("consecutive stations must differ: '%s'" % first)
        canonical = [self.add_station(n, [name]) for n in names]
        for first, second, dist in zip(canonical, canonical[1:], meters):
            self._link(first, second, dist, name)

    def update_distance(self, source: str, dest: str, distance: object, line: Optional[str] = None) -> int:
        """Update the distance of the connection(s) between two stations.

        Returns:
            The number of updated edges.

        Raises:
            ValueError: If a station is unknown, the distance is invalid or no
                matching connection exists.
        """
        s = self._require(source)
        d = self._require(dest)
        meters = _validate_distance(distance)
        edges = self._find_edges(self.station_to_number[s], self.station_to_number[d], line)
        if not edges:
            raise ValueError("no connection found between '%s' and '%s'" % (s, d))
        for edge in edges:
            edge.distance = meters
        for rec in self.connections:
            same_pair = {rec["source"], rec["dest"]} == {s, d}
            if same_pair and (line is None or line_key(rec["line"]) == line_key(line)):
                rec["distance"] = meters
        return len(edges)

    def modify_station(self, old_name: str, new_name: Optional[str] = None, lines: Optional[Iterable[str]] = None) -> str:
        """Rename a station and/or replace its list of lines.

        Returns:
            The canonical name of the station after modification.

        Raises:
            ValueError: If the station is unknown or the new name is taken.
        """
        canonical = self._require(old_name)
        target = _clean_name(new_name) if new_name is not None else canonical
        if not target:
            raise ValueError("station name must not be empty")
        if target != canonical:
            clash = self.resolve_station(target)
            if clash is not None and clash != canonical:
                raise ValueError("station '%s' already exists" % target)
            number = self.station_to_number.pop(canonical)
            self._name_index.pop(normalize_station_name(canonical), None)
            current_lines = self.graph.station_lines.pop(canonical, [])
            self.station_to_number[target] = number
            self.number_to_station[number] = target
            self._name_index[normalize_station_name(target)] = target
            self.graph.station_lines[target] = current_lines
            for rec in self.connections:
                if rec["source"] == canonical:
                    rec["source"] = target
                if rec["dest"] == canonical:
                    rec["dest"] = target
            canonical = target
        if lines is not None:
            self.graph.set_station_lines(canonical, _merge_lines([], [_clean_name(l) for l in lines]))
        return canonical

    def to_dict(self) -> Dict[str, object]:
        """Export the network in the dataset format."""
        return {
            "stations": [
                {"name": name, "lines": self.graph.get_station_lines(name)}
                for name in self.all_station_names()
            ],
            "connections": [dict(rec) for rec in self.connections],
        }
