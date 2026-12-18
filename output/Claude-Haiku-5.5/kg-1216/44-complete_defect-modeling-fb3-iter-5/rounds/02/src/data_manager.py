"""Subway network data management: graph construction, queries and updates."""

from data_loader import DATA_FILE_PATH, load_subway_data, save_subway_data
from models import Edge, Graph


def build_network(data):
    """Build a weighted graph from the raw subway dataset.

    Station numbers are assigned sequentially in the order stations first
    appear in the dataset (stations list first, then connections).

    Args:
        data: Dictionary with "stations" and "connections" lists.

    Returns:
        tuple: (Graph, station_to_number dict, number_to_name dict)
    """
    station_lines = {}  # name -> ordered unique list of lines

    def _ensure(name):
        station_lines.setdefault(name, [])

    def _add_line(name, line):
        _ensure(name)
        if line and line not in station_lines[name]:
            station_lines[name].append(line)

    for st in data.get("stations", []):
        name = st.get("name")
        if not name:
            continue
        _ensure(name)
        for line in st.get("lines", []):
            _add_line(name, line)

    connections = [c for c in data.get("connections", [])
                   if c.get("source") and c.get("dest")]
    for conn in connections:
        _add_line(conn["source"], conn.get("line"))
        _add_line(conn["dest"], conn.get("line"))

    graph = Graph()
    station_to_number = {}
    number_to_name = {}
    for number, name in enumerate(station_lines):
        station_to_number[name] = number
        number_to_name[number] = name
        graph.add_node(number)
        graph.set_station_lines(name, station_lines[name])

    for conn in connections:
        src = station_to_number[conn["source"]]
        dst = station_to_number[conn["dest"]]
        if src == dst:
            continue
        graph.add_edge(Edge(src, dst, conn["distance"], conn.get("line")))

    return graph, station_to_number, number_to_name


class DataManager:
    """Manages the subway dataset and the derived graph.

    Attributes:
        source_file: Path of the JSON dataset.
        raw: The raw dataset dictionary.
        graph: The Graph built from the dataset.
        station_to_number: dict station name -> station number.
        number_to_name: dict station number -> station name.
    """

    def __init__(self, source_file=DATA_FILE_PATH):
        self.source_file = source_file
        self.raw = load_subway_data(source_file)
        self.raw.setdefault("stations", [])
        self.raw.setdefault("connections", [])
        self.graph = None
        self.station_to_number = {}
        self.number_to_name = {}
        self.rebuild()

    def rebuild(self):
        """Rebuild the graph and lookup tables from the raw dataset."""
        self.graph, self.station_to_number, self.number_to_name = build_network(self.raw)

    # ----- queries ---------------------------------------------------------
    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def lines(self):
        """Return all line names sorted alphabetically."""
        result = set()
        for lines in self.graph.station_lines.values():
            result.update(lines)
        return sorted(result)

    def has_station(self, name):
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def normalize_station(self, name):
        """Map user input to an official station name.

        Matching is exact first, then case-insensitive, ignoring surrounding
        whitespace. Returns None if no station matches.
        """
        if name is None:
            return None
        key = name.strip()
        if key in self.station_to_number:
            return key
        lowered = key.lower()
        for official in self.station_to_number:
            if official.lower() == lowered:
                return official
        return None

    def lines_of(self, name):
        """Return the lines serving a station (empty list if unknown)."""
        return list(self.graph.station_lines.get(name, []))

    def transfer_stations(self):
        """Return the names of stations served by more than one line."""
        return sorted(name for name, lines in self.graph.station_lines.items()
                      if len(lines) > 1)

    # ----- updates ---------------------------------------------------------
    def _station_entry(self, name, create=False):
        """Find the raw station record for ``name``, optionally creating it."""
        for st in self.raw["stations"]:
            if st.get("name") == name:
                return st
        if create:
            entry = {"name": name, "lines": []}
            self.raw["stations"].append(entry)
            return entry
        return None

    @staticmethod
    def _validate_distance(distance):
        """Ensure a distance is a positive integer number of meters."""
        if isinstance(distance, bool) or not isinstance(distance, int):
            raise ValueError("distance must be an integer number of meters")
        if distance <= 0:
            raise ValueError("distance must be positive")

    def add_line(self, line_name, station_names, distances):
        """Add a new line with an ordered list of stations.

        Args:
            line_name: Name of the new line.
            station_names: Ordered station names along the line. Unknown names
                are created as new stations.
            distances: Distances in meters between consecutive stations
                (length must be len(station_names) - 1).

        Raises:
            ValueError: If the input is inconsistent.
        """
        line_name = (line_name or "").strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        if line_name in self.lines():
            raise ValueError(f"line '{line_name}' already exists")
        names = [(s or "").strip() for s in station_names]
        if len(names) < 2:
            raise ValueError("a line needs at least two stations")
        if any(not n for n in names):
            raise ValueError("station names must not be empty")
        if len(set(names)) != len(names):
            raise ValueError("a line must not repeat stations")
        if len(distances) != len(names) - 1:
            raise ValueError("number of distances must be one less than number of stations")
        for d in distances:
            self._validate_distance(d)

        for name in names:
            entry = self._station_entry(name, create=True)
            if line_name not in entry["lines"]:
                entry["lines"].append(line_name)
        for i, d in enumerate(distances):
            self.raw["connections"].append({
                "source": names[i],
                "dest": names[i + 1],
                "distance": int(d),
                "line": line_name,
            })
        self.rebuild()

    def modify_station(self, name, new_name=None, lines=None):
        """Rename a station and/or replace its line list.

        Raises:
            ValueError: If the station does not exist or the new name is taken.
        """
        canonical = self.normalize_station(name)
        if canonical is None:
            raise ValueError(f"station '{name}' does not exist")
        entry = self._station_entry(canonical, create=True)
        if new_name is not None:
            new_name = new_name.strip()
            if not new_name:
                raise ValueError("new station name must not be empty")
            if new_name != canonical:
                if new_name in self.station_to_number:
                    raise ValueError(f"station '{new_name}' already exists")
                entry["name"] = new_name
                for conn in self.raw["connections"]:
                    if conn.get("source") == canonical:
                        conn["source"] = new_name
                    if conn.get("dest") == canonical:
                        conn["dest"] = new_name
        if lines is not None:
            entry["lines"] = [ln for ln in lines if ln]
        self.rebuild()

    def update_distance(self, station_a, station_b, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Args:
            station_a: First station name.
            station_b: Second station name.
            distance: New distance in meters (positive integer).
            line: Optional line name to restrict the update to one line.

        Raises:
            ValueError: If the stations are unknown, not connected, or the
                distance is invalid.
        """
        a = self.normalize_station(station_a)
        b = self.normalize_station(station_b)
        if a is None:
            raise ValueError(f"station '{station_a}' does not exist")
        if b is None:
            raise ValueError(f"station '{station_b}' does not exist")
        self._validate_distance(distance)
        found = False
        for conn in self.raw["connections"]:
            pair = {conn.get("source"), conn.get("dest")}
            if pair == {a, b} and (line is None or conn.get("line") == line):
                conn["distance"] = distance
                found = True
        if not found:
            raise ValueError(f"no connection between '{a}' and '{b}'")
        self.rebuild()

    def save(self, path=None):
        """Write the current dataset to ``path`` (defaults to the source file)."""
        save_subway_data(self.raw, path or self.source_file)
