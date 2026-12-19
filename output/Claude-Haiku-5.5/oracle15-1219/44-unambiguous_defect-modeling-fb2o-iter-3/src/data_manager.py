"""Management of the Beijing Subway network data.

The DataManager reads ``subway_data.json``, builds the weighted undirected
``Graph`` (assigning station numbers itself), and offers update operations:
adding lines, modifying stations, and updating distances. Updates change the
in-memory dataset; call ``save`` to persist them and ``build_graph`` (or access
``graph`` after an update) to obtain a refreshed graph.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph


class DataError(Exception):
    """Raised for invalid data management operations."""


class DataManager:
    """Owner of the subway dataset and its graph representation.

    Attributes:
        data_source_path: Path of the dataset file.
        data: In-memory dataset dictionary (``stations`` and ``connections``).
        build_issues: Problems found while building the graph (invalid records skipped).
    """

    def __init__(self, data_source_path: str = DATA_FILE_PATH) -> None:
        self.data_source_path: str = data_source_path
        self.data: Dict[str, Any] = load_subway_data(data_source_path)
        self.build_issues: List[str] = []
        self._graph: Optional[Graph] = None

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------
    def build_graph(self) -> Graph:
        """Build a fresh Graph from the in-memory dataset.

        Station numbers are assigned in order of first appearance (1, 2, ...).
        Stations referenced only by connections are registered automatically.
        Invalid connection records are skipped and reported in ``build_issues``.
        """
        self.build_issues = []
        station_lines: Dict[str, List[str]] = {}
        order: List[str] = []

        def register(name: str) -> None:
            if name not in station_lines:
                station_lines[name] = []
                order.append(name)

        for entry in self.data.get("stations", []):
            name = entry.get("name") if isinstance(entry, dict) else None
            if not name:
                self.build_issues.append(f"Station record without a name skipped: {entry!r}")
                continue
            register(name)
            for line in entry.get("lines", []):
                if line not in station_lines[name]:
                    station_lines[name].append(line)

        valid_connections: List[tuple] = []
        for conn in self.data.get("connections", []):
            try:
                src = str(conn["source"])
                dst = str(conn["dest"])
                line = str(conn["line"])
                distance = float(conn["distance"])
            except (KeyError, TypeError, ValueError):
                self.build_issues.append(f"Malformed connection skipped: {conn!r}")
                continue
            if src == dst:
                self.build_issues.append(f"Self-loop connection skipped: {src}")
                continue
            if distance <= 0:
                self.build_issues.append(
                    f"Non-positive distance connection skipped: {src} - {dst}")
                continue
            for name in (src, dst):
                register(name)
                if line not in station_lines[name]:
                    station_lines[name].append(line)
            valid_connections.append((src, dst, distance, line))

        graph = Graph()
        for number, name in enumerate(order, start=1):
            graph.add_station(name, number)
        for name in order:
            graph.set_station_lines(name, station_lines[name])
        for src, dst, distance, line in valid_connections:
            graph.add_edge(Edge(graph.number_of(src), graph.number_of(dst), distance, line))

        self._graph = graph
        return graph

    @property
    def graph(self) -> Graph:
        """The current graph, built on first access and after each update."""
        if self._graph is None:
            self.build_graph()
        assert self._graph is not None
        return self._graph

    def invalidate(self) -> None:
        """Drop the cached graph so it is rebuilt on next access."""
        self._graph = None

    # ------------------------------------------------------------------
    # Queries on data
    # ------------------------------------------------------------------
    def station_names(self) -> List[str]:
        """Return all station names in the graph, sorted alphabetically."""
        return sorted(self.graph.station_to_number)

    def line_names(self) -> List[str]:
        """Return all distinct line names present in the dataset, sorted."""
        names = set()
        for entry in self.data.get("stations", []):
            for line in entry.get("lines", []):
                names.add(line)
        for conn in self.data.get("connections", []):
            if conn.get("line"):
                names.add(conn["line"])
        return sorted(name for name in names if name)

    def stations_on_line(self, line: str) -> List[str]:
        """Return the sorted names of stations served by ``line``."""
        return sorted(name for name, lines in self.graph.station_lines.items() if line in lines)

    def _find_station_entry(self, name: str) -> Optional[Dict[str, Any]]:
        for entry in self.data.get("stations", []):
            if entry.get("name") == name:
                return entry
        return None

    def _ensure_station_entry(self, name: str) -> Dict[str, Any]:
        entry = self._find_station_entry(name)
        if entry is None:
            entry = {"name": name, "lines": []}
            self.data.setdefault("stations", []).append(entry)
        return entry

    # ------------------------------------------------------------------
    # Update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name: str, stations: Sequence[str], distances: Sequence[int]) -> None:
        """Add a new line as an ordered sequence of stations.

        Args:
            line_name: Name of the new line; must not already exist.
            stations: Ordered station names (at least two). Unknown stations are created.
            distances: Distances in meters between consecutive stations (len = stations - 1).

        Raises:
            DataError: On invalid input or duplicate line name.
        """
        if not line_name or not line_name.strip():
            raise DataError("Line name must not be empty")
        if line_name in self.line_names():
            raise DataError(f"Line '{line_name}' already exists")
        if len(stations) < 2:
            raise DataError("A line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise DataError("Number of distances must be one less than number of stations")
        for distance in distances:
            if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance <= 0:
                raise DataError(f"Invalid distance: {distance!r}")

        for name in stations:
            entry = self._ensure_station_entry(name)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)
        for index, distance in enumerate(distances):
            self.data.setdefault("connections", []).append({
                "source": stations[index],
                "dest": stations[index + 1],
                "distance": int(distance),
                "line": line_name,
            })
        self.invalidate()

    def modify_station(self, old_name: str, new_name: Optional[str] = None,
                       lines: Optional[Sequence[str]] = None) -> None:
        """Rename a station and/or replace its list of lines.

        Raises:
            DataError: If the station does not exist or the new name is taken.
        """
        entry = self._find_station_entry(old_name)
        if entry is None:
            raise DataError(f"Station '{old_name}' does not exist")
        if new_name and new_name != old_name:
            if self._find_station_entry(new_name) is not None:
                raise DataError(f"Station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data.get("connections", []):
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name
        if lines is not None:
            entry["lines"] = list(dict.fromkeys(lines))
        self.invalidate()

    def update_distance(self, source: str, dest: str, distance: int,
                        line: Optional[str] = None) -> int:
        """Update the distance of every connection between two stations.

        Args:
            source: One station name.
            dest: The adjacent station name (either direction matches).
            distance: New distance in meters (positive integer).
            line: Optionally restrict the update to connections of this line.

        Returns:
            The number of connection records updated.

        Raises:
            DataError: If the distance is invalid or no matching connection exists.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise DataError("Distance must be a positive integer number of meters")
        updated = 0
        for conn in self.data.get("connections", []):
            pair_matches = ((conn.get("source") == source and conn.get("dest") == dest) or
                            (conn.get("source") == dest and conn.get("dest") == source))
            if pair_matches and (line is None or conn.get("line") == line):
                conn["distance"] = distance
                updated += 1
        if updated == 0:
            raise DataError(f"No connection found between '{source}' and '{dest}'")
        self.invalidate()
        return updated

    def save(self, path: Optional[str] = None) -> str:
        """Persist the in-memory dataset to a JSON file and return the path used."""
        target = path or self.data_source_path
        save_subway_data(self.data, target)
        return target
