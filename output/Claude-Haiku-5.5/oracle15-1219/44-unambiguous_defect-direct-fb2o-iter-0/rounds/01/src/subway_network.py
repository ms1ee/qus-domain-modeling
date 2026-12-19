"""Subway network model built from the subway data file.

``SubwayNetwork`` owns the raw station/connection data, assigns integer station
numbers, builds the ``Graph`` used by the path algorithms, provides station
name standardisation, and supports data updates (adding lines, modifying
stations, updating distances). After every update the graph is rebuilt.
"""

import copy

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph


class StationNotFoundError(LookupError):
    """Raised when a station name cannot be matched to an official station."""

    def __init__(self, name):
        super().__init__(f"Station '{name}' does not exist")
        self.name = name


class SubwayNetwork:
    """Subway network data management and graph construction."""

    def __init__(self, data=None, path=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(path)
        self._data = copy.deepcopy(data)
        self._data.setdefault("stations", [])
        self._data.setdefault("connections", [])
        self.station_to_number = {}
        self.number_to_station = {}
        self.graph = Graph()
        self._name_index = {}
        self.rebuild()

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------
    def rebuild(self):
        """(Re)build station numbers, the graph and the name index from raw data."""
        stations = self._data["stations"]
        connections = self._data["connections"]

        station_lines = {}
        for station in stations:
            name = station["name"]
            lines = station_lines.setdefault(name, [])
            for line in station.get("lines", []):
                if line not in lines:
                    lines.append(line)
        for connection in connections:
            station_lines.setdefault(connection["source"], [])
            station_lines.setdefault(connection["dest"], [])

        names = sorted(station_lines)
        self.station_to_number = {name: idx for idx, name in enumerate(names)}
        self.number_to_station = {idx: name for name, idx in self.station_to_number.items()}

        graph = Graph()
        for name in names:
            graph.add_node(self.station_to_number[name])
            graph.set_station_lines(name, station_lines[name])
        for connection in connections:
            graph.add_edge(Edge(
                self.station_to_number[connection["source"]],
                self.station_to_number[connection["dest"]],
                int(connection["distance"]),
                connection["line"],
            ))
        self.graph = graph
        self._build_name_index(names)

    def _build_name_index(self, names):
        """Create a normalised-name -> official-name lookup table."""
        index = {}
        for name in names:
            key = self._normalize_key(name)
            index.setdefault(key, name)
            if key.endswith("站"):
                index.setdefault(key[:-1], name)
        self._name_index = index

    # ------------------------------------------------------------------
    # Name standardisation and queries
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_key(name):
        """Normalise a station name for matching (ignore whitespace and case)."""
        return "".join(str(name).split()).casefold()

    def _try_resolve(self, raw_name):
        """Return the official station name, or None if it cannot be matched."""
        key = self._normalize_key(raw_name)
        if not key:
            return None
        name = self._name_index.get(key)
        if name is None and key.endswith("站"):
            name = self._name_index.get(key[:-1])
        return name

    def resolve_station(self, raw_name):
        """Map a user-entered station name to its official name.

        Raises:
            StationNotFoundError: If no official station matches.
        """
        name = self._try_resolve(raw_name)
        if name is None:
            raise StationNotFoundError(raw_name)
        return name

    def has_station(self, name):
        """Return True if the name matches an official station."""
        return self._try_resolve(name) is not None

    def station_names(self):
        """Return the sorted list of all official station names."""
        return sorted(self.station_to_number)

    def number_of(self, name):
        """Return the station number of an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_station[number]

    def station_lines(self, name):
        """Return the list of lines serving an official station."""
        return self.graph.get_station_lines(name)

    def lines(self):
        """Return the sorted list of all line names in the network."""
        names = set()
        for station_line_list in self.graph.station_lines.values():
            names.update(station_line_list)
        for connection in self._data["connections"]:
            names.add(connection["line"])
        return sorted(names)

    def stations_data(self):
        """Return a copy of the raw station records."""
        return copy.deepcopy(self._data["stations"])

    def connections_data(self):
        """Return a copy of the raw connection records."""
        return copy.deepcopy(self._data["connections"])

    def to_dict(self):
        """Return a deep copy of the whole raw data dictionary."""
        return copy.deepcopy(self._data)

    # ------------------------------------------------------------------
    # Data update operations
    # ------------------------------------------------------------------
    def _find_station_entry(self, name):
        for station in self._data["stations"]:
            if station["name"] == name:
                return station
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line with its ordered stations and inter-station distances.

        Args:
            line_name: Name of the new line (must not already exist).
            station_names: Ordered list of station names on the line. Names
                matching existing stations are reused; others are created.
            distances: Distances in meters between consecutive stations
                (length must be ``len(station_names) - 1``).

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("Line name must not be empty")
        if line_name in self.lines():
            raise ValueError(f"Line '{line_name}' already exists")
        names = [str(n).strip() for n in station_names]
        if len(names) < 2:
            raise ValueError("A line needs at least two stations")
        if any(not n for n in names):
            raise ValueError("Station names must not be empty")
        if len(distances) != len(names) - 1:
            raise ValueError("Number of distances must equal stations minus one")
        for dist in distances:
            if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
                raise ValueError("Distances must be positive integers (meters)")

        official = []
        for raw in names:
            name = self._try_resolve(raw) or raw
            if name in official:
                raise ValueError(f"Station '{name}' appears more than once on the line")
            official.append(name)
            entry = self._find_station_entry(name)
            if entry is None:
                self._data["stations"].append({"name": name, "lines": [line_name]})
            elif line_name not in entry.setdefault("lines", []):
                entry["lines"].append(line_name)

        for idx, dist in enumerate(distances):
            self._data["connections"].append({
                "source": official[idx],
                "dest": official[idx + 1],
                "distance": int(dist),
                "line": line_name,
            })
        self.rebuild()

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change its line affiliations.

        Returns:
            str: The station's official name after the modification.

        Raises:
            StationNotFoundError: If ``old_name`` does not exist.
            ValueError: If the new name conflicts with another station.
        """
        official = self.resolve_station(old_name)
        final_name = official
        if new_name is not None and str(new_name).strip():
            candidate = str(new_name).strip()
            existing = self._try_resolve(candidate)
            if existing is not None and existing != official:
                raise ValueError(f"Station '{existing}' already exists")
            final_name = candidate
            if final_name != official:
                for station in self._data["stations"]:
                    if station["name"] == official:
                        station["name"] = final_name
                for connection in self._data["connections"]:
                    if connection["source"] == official:
                        connection["source"] = final_name
                    if connection["dest"] == official:
                        connection["dest"] = final_name

        entry = self._find_station_entry(final_name)
        if entry is None:
            entry = {"name": final_name, "lines": []}
            self._data["stations"].append(entry)
        lines = entry.setdefault("lines", [])
        for line in add_lines:
            if line not in lines:
                lines.append(line)
        for line in remove_lines:
            if line in lines:
                lines.remove(line)
        self.rebuild()
        return final_name

    def update_distance(self, source_name, dest_name, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            source_name: One station name (resolved to official name).
            dest_name: The other station name.
            distance: New distance in meters (positive integer).
            line: Optional line name restricting which connection to update.

        Returns:
            int: Number of connection records updated.

        Raises:
            StationNotFoundError: If a station does not exist.
            ValueError: If the distance is invalid or no connection matches.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("Distance must be a positive integer (meters)")
        src = self.resolve_station(source_name)
        dst = self.resolve_station(dest_name)
        matched = 0
        for connection in self._data["connections"]:
            pair = {connection["source"], connection["dest"]}
            if pair == {src, dst} and (line is None or connection["line"] == line):
                connection["distance"] = distance
                matched += 1
        if matched == 0:
            raise ValueError(f"No connection found between '{src}' and '{dst}'")
        self.rebuild()
        return matched

    def save(self, path=DATA_FILE_PATH):
        """Persist the current raw data to a JSON file."""
        save_subway_data(self._data, path)
