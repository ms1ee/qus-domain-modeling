"""Subway network model: station mapping, graph construction and data updates."""

import copy

from data_loader import DATA_FILE_PATH, load_subway_data
from models import Edge, Graph


def normalize_name(name):
    """Normalize a station name for tolerant comparison (whitespace and case)."""
    return " ".join(str(name).split()).casefold()


class SubwayNetwork:
    """Holds the subway dataset together with its derived graph model.

    The raw dataset dictionary is the single source of truth. Every update
    operation modifies the dataset and rebuilds the derived structures.

    Attributes:
        data: Deep copy of the raw dataset dictionary.
        station_to_number: Mapping from station name to station number.
        number_to_name: Mapping from station number to station name.
        declared_lines: Mapping from station name to lines declared in the
            ``stations`` section of the dataset.
        graph: The weighted undirected ``Graph`` of the network.
    """

    def __init__(self, data=None, path=DATA_FILE_PATH):
        if data is None:
            data = load_subway_data(path)
        self.data = copy.deepcopy(data)
        self.station_to_number = {}
        self.number_to_name = {}
        self.declared_lines = {}
        self.graph = Graph()
        self._build()

    # ------------------------------------------------------------------ build
    def _assign_number(self, name):
        if name not in self.station_to_number:
            number = len(self.station_to_number)
            self.station_to_number[name] = number
            self.number_to_name[number] = name

    def _build(self):
        """Rebuild station numbering and the graph from the raw dataset."""
        self.station_to_number = {}
        self.number_to_name = {}
        self.declared_lines = {}
        graph = Graph()
        stations = self.data.get("stations", [])
        connections = self.data.get("connections", [])

        for entry in stations:
            name = entry["name"]
            self._assign_number(name)
            declared = self.declared_lines.setdefault(name, [])
            for line in entry.get("lines", []):
                if line not in declared:
                    declared.append(line)

        for conn in connections:
            for name in (conn["source"], conn["dest"]):
                self._assign_number(name)
                self.declared_lines.setdefault(name, [])

        # Station lines are the declared lines plus lines seen on connections.
        station_lines = {name: list(lines) for name, lines in self.declared_lines.items()}
        for conn in connections:
            for name in (conn["source"], conn["dest"]):
                if conn["line"] not in station_lines[name]:
                    station_lines[name].append(conn["line"])

        for name, number in self.station_to_number.items():
            graph.add_vertex(number)
            graph.set_station_lines(name, station_lines[name])

        for conn in connections:
            if conn["source"] == conn["dest"]:
                # Invalid self-loops are reported by the data integrity check.
                continue
            graph.add_edge(Edge(
                self.station_to_number[conn["source"]],
                self.station_to_number[conn["dest"]],
                int(conn["distance"]),
                conn["line"],
            ))
        self.graph = graph

    # ---------------------------------------------------------------- queries
    def resolve_station(self, name):
        """Return the official station name matching ``name``, or None.

        Matching ignores surrounding and repeated whitespace and letter case.
        """
        if name in self.station_to_number:
            return name
        key = normalize_name(name)
        matches = [official for official in self.station_to_number
                   if normalize_name(official) == key]
        return matches[0] if len(matches) == 1 else None

    def number(self, name):
        """Return the station number of an official station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the official station name for a station number."""
        return self.number_to_name[number]

    def station_names(self):
        """Return all official station names, sorted."""
        return sorted(self.station_to_number)

    def lines(self):
        """Return all line names known to the network, sorted."""
        found = {conn["line"] for conn in self.data.get("connections", [])}
        for lines in self.graph.station_lines.values():
            found.update(lines)
        return sorted(found)

    def to_data(self):
        """Return a deep copy of the raw dataset."""
        return copy.deepcopy(self.data)

    # ---------------------------------------------------------------- updates
    def add_line(self, line_name, station_names, distances):
        """Add a new line made of consecutive stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line. Unknown names
                are added as new stations.
            distances: Distances in meters between consecutive stations
                (length must be ``len(station_names) - 1``).

        Raises:
            ValueError: If the input is inconsistent or the line already exists.
        """
        if not line_name or not str(line_name).strip():
            raise ValueError("line name must not be empty")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(distances) != len(station_names) - 1:
            raise ValueError("number of distances must equal number of stations minus one")
        if line_name in self.lines():
            raise ValueError(f"line '{line_name}' already exists")

        parsed = []
        for value in distances:
            meters = int(value)
            if meters <= 0:
                raise ValueError("distances must be positive")
            parsed.append(meters)

        stations = self.data.setdefault("stations", [])
        index = {entry["name"]: entry for entry in stations}
        for name in station_names:
            if name in index:
                entry = index[name]
                if line_name not in entry.setdefault("lines", []):
                    entry["lines"].append(line_name)
            else:
                entry = {"name": name, "lines": [line_name]}
                stations.append(entry)
                index[name] = entry

        connections = self.data.setdefault("connections", [])
        for i, meters in enumerate(parsed):
            connections.append({
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": meters,
                "line": line_name,
            })
        self._build()

    def modify_station(self, name, new_name=None, lines=None):
        """Modify a station's name and/or its declared lines.

        Args:
            name: Current official station name.
            new_name: New name (renames the station in all connections).
            lines: Replacement list of line names.

        Raises:
            KeyError: If the station does not exist.
            ValueError: If the new name is already used.
        """
        if name not in self.station_to_number:
            raise KeyError(f"station '{name}' does not exist")
        stations = self.data.setdefault("stations", [])
        entry = next((e for e in stations if e["name"] == name), None)
        if entry is None:
            entry = {"name": name, "lines": []}
            stations.append(entry)

        if lines is not None:
            entry["lines"] = list(lines)

        if new_name and new_name != name:
            if new_name in self.station_to_number:
                raise ValueError(f"station '{new_name}' already exists")
            entry["name"] = new_name
            for conn in self.data.get("connections", []):
                if conn["source"] == name:
                    conn["source"] = new_name
                if conn["dest"] == name:
                    conn["dest"] = new_name
        self._build()

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of connections between two stations.

        Args:
            source: One endpoint station name.
            dest: The other endpoint station name.
            distance: New distance in meters (positive integer).
            line: Restrict the update to one line when given.

        Returns:
            int: Number of connections updated.

        Raises:
            ValueError: If the distance is not positive.
            KeyError: If no matching connection exists.
        """
        meters = int(distance)
        if meters <= 0:
            raise ValueError("distance must be positive")
        updated = 0
        for conn in self.data.get("connections", []):
            pair_match = ((conn["source"] == source and conn["dest"] == dest)
                          or (conn["source"] == dest and conn["dest"] == source))
            if pair_match and (line is None or conn["line"] == line):
                conn["distance"] = meters
                updated += 1
        if updated == 0:
            raise KeyError(f"no connection between '{source}' and '{dest}'")
        self._build()
        return updated
