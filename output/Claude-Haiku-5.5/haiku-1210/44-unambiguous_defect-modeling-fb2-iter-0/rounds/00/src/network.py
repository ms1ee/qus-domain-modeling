"""Subway network registry: stations, lines, connections and graph construction."""
from __future__ import annotations

import unicodedata
from typing import Dict, Iterable, List, Optional, Sequence

from models import Edge, Graph


def normalize_text(text: str) -> str:
    """Normalize a name: Unicode NFKC, trimmed, with collapsed whitespace."""
    normalized = unicodedata.normalize("NFKC", str(text)).strip()
    return " ".join(normalized.split())


def lookup_key(name: str) -> str:
    """Key used for lenient station name matching.

    Ignores case, spaces, and a trailing '站' or 'station' suffix.
    """
    key = normalize_text(name).casefold().replace(" ", "")
    for suffix in ("station", "站"):
        if key.endswith(suffix) and len(key) > len(suffix):
            key = key[: -len(suffix)]
            break
    return key


class SubwayNetwork:
    """Holds the subway network data and maintains the derived graph.

    Station numbers start at 1 and are assigned in station order. Connections
    are stored by station name and the graph is rebuilt after every change.
    """

    def __init__(self, data: dict) -> None:
        self._station_order: List[str] = []
        self._station_lines: Dict[str, List[str]] = {}
        self._connections: List[Dict[str, object]] = []
        self._key_index: Dict[str, str] = {}
        self.station_to_number: Dict[str, int] = {}
        self.number_to_station: Dict[int, str] = {}
        self.graph: Graph = Graph()
        self._ingest(data)
        self._rebuild()

    # ------------------------------------------------------------------ build
    def _ingest(self, data: dict) -> None:
        """Read the raw dataset into the internal registries."""
        for entry in data.get("stations", []):
            name = normalize_text(entry["name"])
            if not name:
                raise ValueError("station name must not be empty")
            self._ensure_station(name)
            for line in entry.get("lines", []):
                self._attach_line(name, normalize_text(line))

        for conn in data.get("connections", []):
            src = normalize_text(conn["source"])
            dst = normalize_text(conn["dest"])
            line = normalize_text(conn["line"])
            self._ensure_station(src)
            self._ensure_station(dst)
            self._attach_line(src, line)
            self._attach_line(dst, line)
            self._connections.append({
                "source": src,
                "dest": dst,
                "distance": int(conn["distance"]),
                "line": line,
            })

    def _ensure_station(self, name: str) -> None:
        if name not in self._station_lines:
            self._station_lines[name] = []
            self._station_order.append(name)

    def _attach_line(self, name: str, line: str) -> None:
        if line and line not in self._station_lines[name]:
            self._station_lines[name].append(line)

    def _rebuild(self) -> None:
        """Assign station numbers, rebuild the graph and the name index."""
        self.station_to_number = {}
        self.number_to_station = {}
        for number, name in enumerate(self._station_order, start=1):
            self.station_to_number[name] = number
            self.number_to_station[number] = name

        graph = Graph()
        for name in self._station_order:
            number = self.station_to_number[name]
            graph.add_node(number)
            graph.set_station_lines(name, self._station_lines[name])

        for conn in self._connections:
            src = str(conn["source"])
            dst = str(conn["dest"])
            distance = int(conn["distance"])
            # Invalid connections are kept in the data for the integrity checker
            # but are not added to the graph.
            if src == dst or distance < 0:
                continue
            graph.add_edge(Edge(self.station_to_number[src], self.station_to_number[dst],
                                distance, str(conn["line"])))
        self.graph = graph

        self._key_index = {}
        for name in self._station_order:
            self._key_index.setdefault(lookup_key(name), name)

    # ---------------------------------------------------------------- queries
    def station_names(self) -> List[str]:
        return list(self._station_order)

    def line_names(self) -> List[str]:
        """All line names in order of first appearance."""
        names: List[str] = []
        for station in self._station_order:
            for line in self._station_lines[station]:
                if line not in names:
                    names.append(line)
        return names

    def line_stations(self, line: str) -> List[str]:
        """Names of the stations served by a line."""
        return [st for st in self._station_order if line in self._station_lines[st]]

    def canonical_name(self, name: str) -> Optional[str]:
        """Return the official station name matching the input, or None."""
        text = normalize_text(name)
        if not text:
            return None
        if text in self._station_lines:
            return text
        return self._key_index.get(lookup_key(text))

    def has_station(self, name: str) -> bool:
        return self.canonical_name(name) is not None

    def resolve_station(self, name: str) -> str:
        canonical = self.canonical_name(name)
        if canonical is None:
            raise KeyError(f"station '{name}' does not exist")
        return canonical

    def resolve_line(self, name: str) -> Optional[str]:
        """Return the official line name matching the input (case-insensitive)."""
        text = normalize_text(name).casefold()
        for line in self.line_names():
            if line.casefold() == text:
                return line
        return None

    def station_lines(self, name: str) -> List[str]:
        return list(self._station_lines[self.resolve_station(name)])

    def is_transfer_station(self, name: str) -> bool:
        return len(self._station_lines[self.resolve_station(name)]) > 1

    def transfer_stations(self) -> List[str]:
        return [st for st in self._station_order if len(self._station_lines[st]) > 1]

    def number_of(self, name: str) -> int:
        return self.station_to_number[self.resolve_station(name)]

    def name_of(self, number: int) -> str:
        return self.number_to_station[number]

    def connections(self) -> List[Dict[str, object]]:
        return [dict(conn) for conn in self._connections]

    # -------------------------------------------------------------- updates
    def add_line(self, line_name: str, station_names: Sequence[str],
                 distances: Sequence[int]) -> None:
        """Add a new line made of consecutive stations.

        Existing stations are reused (and gain the new line); unknown names
        create new stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names of the line (at least two).
            distances: Distance in meters between consecutive stations.
        """
        line = normalize_text(line_name)
        if not line:
            raise ValueError("line name must not be empty")
        if self.resolve_line(line) is not None:
            raise ValueError(f"line '{line}' already exists")

        names = [normalize_text(n) for n in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        if any(int(d) <= 0 for d in distances):
            raise ValueError("distances must be positive")

        resolved = [self.canonical_name(n) or n for n in names]
        if len(set(resolved)) != len(resolved):
            raise ValueError("a line cannot visit the same station twice")

        for name in resolved:
            self._ensure_station(name)
            self._attach_line(name, line)
        for index, distance in enumerate(distances):
            self._connections.append({
                "source": resolved[index],
                "dest": resolved[index + 1],
                "distance": int(distance),
                "line": line,
            })
        self._rebuild()

    def update_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[Iterable[str]] = None) -> str:
        """Rename a station and/or replace its line membership.

        Returns:
            The final official name of the station.
        """
        current = self.resolve_station(name)
        final = current
        if new_name is not None:
            final = normalize_text(new_name)
            if not final:
                raise ValueError("new station name must not be empty")
            if final != current and self.canonical_name(final) is not None:
                raise ValueError(f"station '{final}' already exists")

        new_lines: Optional[List[str]] = None
        if lines is not None:
            new_lines = []
            for line in lines:
                text = normalize_text(line)
                if text and text not in new_lines:
                    new_lines.append(text)
            if not new_lines:
                raise ValueError("a station must belong to at least one line")
            for conn in self._connections:
                if current in (conn["source"], conn["dest"]) and conn["line"] not in new_lines:
                    raise ValueError(
                        f"line '{conn['line']}' still serves station '{current}' "
                        "and cannot be removed from it")

        if final != current:
            index = self._station_order.index(current)
            self._station_order[index] = final
            self._station_lines[final] = self._station_lines.pop(current)
            for conn in self._connections:
                if conn["source"] == current:
                    conn["source"] = final
                if conn["dest"] == current:
                    conn["dest"] = final
        if new_lines is not None:
            self._station_lines[final] = new_lines
        self._rebuild()
        return final

    def update_distance(self, station_a: str, station_b: str, distance: int,
                        line: Optional[str] = None) -> int:
        """Update the distance of the connection(s) between two adjacent stations.

        Returns:
            The number of connections updated.
        """
        a = self.resolve_station(station_a)
        b = self.resolve_station(station_b)
        if a == b:
            raise ValueError("the two stations must be different")
        if distance <= 0:
            raise ValueError("distance must be positive")
        line_name: Optional[str] = None
        if line is not None:
            line_name = self.resolve_line(line)
            if line_name is None:
                raise KeyError(f"line '{line}' does not exist")

        matches = [
            conn for conn in self._connections
            if {conn["source"], conn["dest"]} == {a, b}
            and (line_name is None or conn["line"] == line_name)
        ]
        if not matches:
            raise KeyError(f"no connection between '{a}' and '{b}'")
        for conn in matches:
            conn["distance"] = int(distance)
        self._rebuild()
        return len(matches)
