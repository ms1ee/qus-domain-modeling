"""Subway network model: stations, lines, connections and graph construction.

The :class:`SubwayNetwork` keeps the editable source-of-truth data (station
to line mapping and connection list) and rebuilds the weighted undirected
:class:`models.Graph` after every change.
"""

from models import Graph, Edge, Station
from data_loader import DATA_FILE_PATH, load_subway_data


def _normalize(name: str) -> str:
    """Return a comparison key for a station name.

    Whitespace is removed, the text is lower-cased, and a trailing
    Chinese "station" character (站) is ignored.
    """
    key = "".join(str(name).split()).lower()
    if len(key) > 1 and key.endswith("站"):
        key = key[:-1]
    return key


class SubwayNetwork:
    """Editable model of the Beijing Subway network.

    Attributes:
        name: Human-readable network name.
        data_source: Where the data came from.
        version: Dataset version string.
        graph: The current :class:`models.Graph` (rebuilt on change).
        station_to_number: dict mapping station name -> station number.
    """

    def __init__(self, name="Beijing Subway", data_source=DATA_FILE_PATH,
                 version="1.0"):
        self.name = name
        self.data_source = data_source
        self.version = version
        self._station_lines = {}   # station name -> list[str] (insertion ordered)
        self._connections = []     # list of dicts: source, dest, distance, line
        self._norm_index = {}      # normalized name -> canonical name
        self._number_to_station = []
        self.station_to_number = {}
        self.graph = Graph()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    @classmethod
    def from_data(cls, data: dict, name="Beijing Subway",
                  data_source=DATA_FILE_PATH, version="1.0"):
        """Build a network from the parsed ``subway_data.json`` structure."""
        network = cls(name=name, data_source=data_source, version=version)
        for entry in data.get("stations", []):
            station_name = str(entry["name"]).strip()
            if not station_name:
                raise ValueError("station name must not be empty")
            lines = network._station_lines.setdefault(station_name, [])
            for line in entry.get("lines", []):
                line_name = str(line).strip()
                if line_name and line_name not in lines:
                    lines.append(line_name)
        for conn in data.get("connections", []):
            source = str(conn["source"]).strip()
            dest = str(conn["dest"]).strip()
            distance = float(conn["distance"])
            line = str(conn["line"]).strip()
            network._ensure_station(source)
            network._ensure_station(dest)
            network._connections.append({
                "source": source,
                "dest": dest,
                "distance": distance,
                "line": line,
            })
        network.rebuild()
        return network

    @classmethod
    def load(cls, path=DATA_FILE_PATH):
        """Load the network from a JSON file (default: ``subway_data.json``)."""
        return cls.from_data(load_subway_data(path), data_source=str(path))

    def _ensure_station(self, name: str) -> None:
        """Register a station name if it is not yet known."""
        self._station_lines.setdefault(name, [])

    def rebuild(self) -> None:
        """Recreate station numbers, the name index and the graph."""
        self._number_to_station = []
        self.station_to_number = {}
        self._norm_index = {}
        self.graph = Graph()
        for station_name, lines in self._station_lines.items():
            number = len(self._number_to_station)
            self._number_to_station.append(station_name)
            self.station_to_number[station_name] = number
            self._norm_index.setdefault(_normalize(station_name), station_name)
            self.graph.add_node(number)
            self.graph.set_station_lines(station_name, lines)
        for conn in self._connections:
            self.graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                conn["distance"],
                conn["line"],
            ))

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------
    def resolve_station(self, name):
        """Return the canonical station name for user input, or None.

        Matching ignores case, whitespace and a trailing "站".
        """
        if name is None:
            return None
        text = str(name).strip()
        if text in self._station_lines:
            return text
        return self._norm_index.get(_normalize(text))

    def resolve_line(self, name):
        """Return the canonical line name for user input, or None."""
        if name is None:
            return None
        text = str(name).strip()
        all_lines = self.lines()
        if text in all_lines:
            return text
        lowered = text.lower()
        for line in all_lines:
            if line.lower() == lowered:
                return line
        return None

    def number_of(self, name) -> int:
        """Return the station number for a canonical station name."""
        return self.station_to_number[name]

    def name_of(self, number) -> str:
        """Return the station name for a station number."""
        return self._number_to_station[number]

    def stations(self) -> list:
        """Return all station names in numbering order."""
        return list(self._number_to_station)

    def lines_of(self, name) -> list:
        """Return the lines serving a station (copy)."""
        return list(self._station_lines.get(name, []))

    def lines(self) -> list:
        """Return all line names known to the network, sorted."""
        found = set()
        for station_lines in self._station_lines.values():
            found.update(station_lines)
        for conn in self._connections:
            found.add(conn["line"])
        return sorted(found)

    def line_stations(self, line: str) -> list:
        """Return the station names served by ``line``, in numbering order."""
        result = []
        for name in self._number_to_station:
            if line in self._station_lines.get(name, []):
                result.append(name)
        return result

    def is_transfer_station(self, name) -> bool:
        """Return True if the station is served by more than one line."""
        return len(self._station_lines.get(name, [])) > 1

    def station_info(self, name) -> Station:
        """Return a :class:`models.Station` describing a station."""
        number = self.station_to_number[name]
        return Station(
            name=name,
            station_id=f"S{number:03d}",
            station_number=number,
            is_transfer_station=self.is_transfer_station(name),
        )

    @property
    def connections(self) -> list:
        """Return a copy of the connection records."""
        return [dict(conn) for conn in self._connections]

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def add_line(self, line_name: str, station_names, distances_m) -> None:
        """Add a new line with an ordered station sequence.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of station names (at least 2).
            distances_m: Distances in meters between consecutive stations
                (length ``len(station_names) - 1``).

        Raises:
            ValueError: On invalid or duplicate input.
        """
        line = str(line_name).strip()
        if not line:
            raise ValueError("line name must not be empty")
        if line in self.lines():
            raise ValueError(f"line '{line}' already exists")
        names = [str(s).strip() for s in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(names)) != len(names):
            raise ValueError("station sequence contains duplicates")
        if len(distances_m) != len(names) - 1:
            raise ValueError("number of distances must be stations minus one")
        distances = [float(d) for d in distances_m]
        if any(d <= 0 for d in distances):
            raise ValueError("distances must be positive")

        for name in names:
            self._ensure_station(name)
            if line not in self._station_lines[name]:
                self._station_lines[name].append(line)
        for index, distance in enumerate(distances):
            self._connections.append({
                "source": names[index],
                "dest": names[index + 1],
                "distance": distance,
                "line": line,
            })
        self.rebuild()

    def update_station(self, name, new_name=None, lines=None) -> str:
        """Rename a station and/or replace its line affiliation.

        Returns:
            The canonical station name after the update.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is empty or already in use.
        """
        canonical = self.resolve_station(name)
        if canonical is None:
            raise KeyError(f"station '{name}' does not exist")
        if new_name is not None:
            target = str(new_name).strip()
            if not target:
                raise ValueError("new station name must not be empty")
            if target != canonical and target in self._station_lines:
                raise ValueError(f"station '{target}' already exists")
            if target != canonical:
                self._station_lines = {
                    (target if key == canonical else key): value
                    for key, value in self._station_lines.items()
                }
                for conn in self._connections:
                    if conn["source"] == canonical:
                        conn["source"] = target
                    if conn["dest"] == canonical:
                        conn["dest"] = target
                canonical = target
        if lines is not None:
            cleaned = [str(line).strip() for line in lines if str(line).strip()]
            self._station_lines[canonical] = list(dict.fromkeys(cleaned))
        self.rebuild()
        return canonical

    def update_distance(self, station_a, station_b, distance_m, line=None) -> int:
        """Update the distance between two adjacent stations.

        Args:
            station_a, station_b: Station names (any order).
            distance_m: New distance in meters (positive).
            line: Optional line name to restrict which connections are updated.

        Returns:
            Number of connections updated.

        Raises:
            KeyError: If a station is unknown or no matching connection exists.
            ValueError: If the distance is not positive.
        """
        a = self.resolve_station(station_a)
        b = self.resolve_station(station_b)
        if a is None or b is None:
            raise KeyError("unknown station in distance update")
        distance = float(distance_m)
        if distance <= 0:
            raise ValueError("distance must be positive")
        matched = 0
        for conn in self._connections:
            pair = {conn["source"], conn["dest"]}
            if pair == {a, b} and (line is None or conn["line"] == line):
                conn["distance"] = distance
                matched += 1
        if matched == 0:
            raise KeyError(f"no connection between '{a}' and '{b}'")
        self.rebuild()
        return matched
