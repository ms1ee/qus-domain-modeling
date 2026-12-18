"""Data repository: loads the subway dataset, builds the graph, and supports updates.

The repository owns the station-name-to-number mapping, the ``Graph`` built from
the dataset, and the raw station and connection records used for maintenance.

Each listed connection is usable in its listed direction, and the reverse
direction is also added (on the same line and distance) when the dataset does
not already list it, so the network is traversable both ways.
"""

import difflib
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


def _normalize(text: str) -> str:
    """Normalize a station name for lenient matching (case, spaces, trailing 站)."""
    compact = "".join(text.split()).lower()
    if compact.endswith("站"):
        compact = compact[:-1]
    return compact


def _validate_distance(value: Any) -> float:
    """Validate a positive distance in meters."""
    try:
        distance = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Distance must be numeric, got {value!r}") from exc
    if distance <= 0:
        raise ValueError("Distance must be greater than zero")
    return distance


class DataRepository:
    """Holds the Beijing Subway network and provides lookups and updates.

    Attributes:
        source_file: Path of the dataset file the data came from.
        stations: List of ``{"name": str, "lines": [str]}`` records.
        connections: List of ``{"source", "dest", "distance", "line"}`` records.
        station_to_number: Mapping of station name to station number.
        number_to_name: Mapping of station number to station name.
        graph: The weighted ``Graph`` built from the records.
    """

    def __init__(self, source_file: str = DATA_FILE_PATH, data: Optional[Dict[str, Any]] = None) -> None:
        self.source_file = source_file
        if data is None:
            data = load_subway_data(source_file)

        self.stations: List[Dict[str, Any]] = []
        for entry in data.get("stations", []):
            name = str(entry.get("name", "")).strip()
            if not name:
                continue
            lines = [str(line) for line in entry.get("lines", [])]
            self.stations.append({"name": name, "lines": lines})

        self.connections: List[Dict[str, Any]] = []
        for conn in data.get("connections", []):
            self.connections.append(
                {
                    "source": str(conn.get("source", "")).strip(),
                    "dest": str(conn.get("dest", "")).strip(),
                    "distance": conn.get("distance"),
                    "line": str(conn.get("line", "")).strip(),
                }
            )

        self.station_to_number: Dict[str, str] = {}
        self.number_to_name: Dict[str, str] = {}
        self.graph: Graph = Graph()
        self._build()

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        """(Re)build the station numbering and the graph from the raw records."""
        self.station_to_number = {}
        self.number_to_name = {}
        self.graph = Graph()

        for index, entry in enumerate(self.stations, start=1):
            name = entry["name"]
            if name in self.station_to_number:
                continue
            number = str(index)
            self.station_to_number[name] = number
            self.number_to_name[number] = name
            self.graph.add_vertex(number)
            self.graph.set_station_lines(name, entry["lines"])

        # Collect valid directed edges from the listed connections.
        listed: List[Tuple[str, str, float, str]] = []
        for conn in self.connections:
            src = self.station_to_number.get(conn["source"])
            dst = self.station_to_number.get(conn["dest"])
            if src is None or dst is None:
                continue
            try:
                distance = float(conn["distance"])
            except (TypeError, ValueError):
                continue
            if distance < 0:
                continue
            listed.append((src, dst, distance, conn["line"]))

        seen: Set[Tuple[str, str, str]] = set()
        for src, dst, distance, line in listed:
            if (src, dst, line) in seen:
                continue
            seen.add((src, dst, line))
            self.graph.add_edge(Edge(src, dst, distance, line))

        # Make the network traversable in both directions.
        for src, dst, distance, line in listed:
            if (dst, src, line) in seen:
                continue
            seen.add((dst, src, line))
            self.graph.add_edge(Edge(dst, src, distance, line))

    # ----------------------------------------------------------------- lookup
    def station_names(self) -> List[str]:
        """Return all official station names, sorted."""
        return sorted(self.station_to_number.keys())

    def line_names(self) -> List[str]:
        """Return all line names found in station or connection records, sorted."""
        names = set()
        for entry in self.stations:
            names.update(entry["lines"])
        for conn in self.connections:
            if conn["line"]:
                names.add(conn["line"])
        return sorted(names)

    def transfer_stations(self) -> List[str]:
        """Return names of stations served by more than one line."""
        return sorted(name for name in self.station_to_number if len(self.graph.lines_of(name)) > 1)

    def lines_of(self, station_name: str) -> List[str]:
        """Return the lines serving a station (empty if unknown)."""
        return self.graph.lines_of(station_name)

    def stations_on_line(self, line_name: str) -> List[str]:
        """Return the names of stations served by a line, sorted."""
        return sorted(name for name in self.station_to_number if line_name in self.graph.lines_of(name))

    def number_of(self, station_name: str) -> str:
        """Return the station number for a canonical station name.

        Raises:
            KeyError: If the station is unknown.
        """
        return self.station_to_number[station_name]

    def name_of(self, number: str) -> str:
        """Return the station name for a station number."""
        return self.number_to_name[number]

    def resolve_station(self, text: str) -> Tuple[Optional[str], bool]:
        """Standardize a user-entered station name.

        Matching order: exact name, normalized name (case, whitespace, trailing
        '站'), then the nearest close match.

        Returns:
            ``(canonical_name, fuzzy)``. ``fuzzy`` is True if the name was matched
            to the nearest station rather than matched exactly. ``canonical_name``
            is None when nothing is close enough.
        """
        query = str(text or "").strip()
        if not query:
            return None, False
        if query in self.station_to_number:
            return query, False

        names = self.station_names()
        normalized = _normalize(query)
        for name in names:
            if _normalize(name) == normalized:
                return name, False

        matches = difflib.get_close_matches(query, names, n=1, cutoff=0.5)
        if matches:
            return matches[0], True
        return None, False

    def _find_entry(self, name: str) -> Optional[Dict[str, Any]]:
        """Return the raw station record with the given name, if any."""
        for entry in self.stations:
            if entry["name"] == name:
                return entry
        return None

    # ---------------------------------------------------------------- updates
    def add_line(self, line_name: str, station_names: Sequence[str], distances: Sequence[float]) -> None:
        """Add a new line with its ordered stations and inter-station distances.

        Missing stations are created. Connections are added in both directions
        because a subway line operates both ways.

        Raises:
            ValueError: If the input is inconsistent or the line already exists.
        """
        line = str(line_name).strip()
        names = [str(name).strip() for name in station_names]
        if not line:
            raise ValueError("Line name must not be empty")
        if line in self.line_names():
            raise ValueError(f"Line '{line}' already exists")
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("A line must not list the same station twice")
        if len(distances) != len(names) - 1:
            raise ValueError("The number of distances must equal the number of stations minus one")
        values = [_validate_distance(d) for d in distances]

        for name in names:
            entry = self._find_entry(name)
            if entry is None:
                self.stations.append({"name": name, "lines": [line]})
            elif line not in entry["lines"]:
                entry["lines"].append(line)

        for a, b, distance in zip(names, names[1:], values):
            self.connections.append({"source": a, "dest": b, "distance": distance, "line": line})
            self.connections.append({"source": b, "dest": a, "distance": distance, "line": line})
        self._build()

    def update_station(self, old_name: str, new_name: Optional[str] = None, lines: Optional[Sequence[str]] = None) -> None:
        """Rename a station and/or replace its line list.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        entry = self._find_entry(old_name)
        if entry is None:
            raise ValueError(f"Station '{old_name}' does not exist")
        if new_name is not None:
            target = str(new_name).strip()
            if not target:
                raise ValueError("New station name must not be empty")
            if target != old_name:
                if self._find_entry(target) is not None:
                    raise ValueError(f"Station '{target}' already exists")
                entry["name"] = target
                for conn in self.connections:
                    if conn["source"] == old_name:
                        conn["source"] = target
                    if conn["dest"] == old_name:
                        conn["dest"] = target
        if lines is not None:
            entry["lines"] = [str(line).strip() for line in lines if str(line).strip()]
        self._build()

    def update_distance(self, station_a: str, station_b: str, distance: float, line: Optional[str] = None) -> int:
        """Update the distance between two adjacent stations in both directions.

        Args:
            station_a: First station name.
            station_b: Second station name.
            distance: New distance in meters (must be positive).
            line: Optionally restrict the update to connections on this line.

        Returns:
            Number of connection records updated.

        Raises:
            ValueError: If the distance is invalid or no connection matches.
        """
        value = _validate_distance(distance)
        pair = {station_a, station_b}
        count = 0
        for conn in self.connections:
            if {conn["source"], conn["dest"]} == pair and (line is None or conn["line"] == line):
                conn["distance"] = value
                count += 1
        if count == 0:
            raise ValueError(f"No connection found between '{station_a}' and '{station_b}'")
        self._build()
        return count
