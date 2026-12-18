"""Subway network modeling: station numbering, graph construction and network updates."""

from models import Edge, Graph


class NetworkError(Exception):
    """Raised for invalid network data or invalid network operations."""


def _normalize_name(name: str) -> str:
    """Normalize a station name for lenient matching (ignores case and whitespace)."""
    return "".join(name.split()).casefold()


class SubwayNetwork:
    """Subway network model combining station mapping and the weighted graph.

    Attributes:
        station_to_number: Mapping station name -> station number.
        number_to_station: List where index is the station number and value is the name.
        graph: The weighted undirected Graph (nodes are station numbers).
    """

    def __init__(self):
        self.station_to_number = {}
        self.number_to_station = []
        self.graph = Graph()

    # ----- station queries -----
    def has_station(self, name) -> bool:
        """Return True if the exact station name exists."""
        return name in self.station_to_number

    def find_station(self, name):
        """Return the official station name matching the input, or None.

        Matching is tried first exactly, then ignoring case and whitespace.
        """
        if not isinstance(name, str):
            return None
        cleaned = name.strip()
        if cleaned in self.station_to_number:
            return cleaned
        key = _normalize_name(cleaned)
        if not key:
            return None
        for station in self.number_to_station:
            if _normalize_name(station) == key:
                return station
        return None

    def station_number(self, name) -> int:
        """Return the station number for an exact station name."""
        if name not in self.station_to_number:
            raise NetworkError(f"Station '{name}' does not exist")
        return self.station_to_number[name]

    def station_name(self, number) -> str:
        """Return the station name for a station number."""
        if not isinstance(number, int) or number < 0 or number >= len(self.number_to_station):
            raise NetworkError(f"Station number {number} does not exist")
        return self.number_to_station[number]

    def station_names(self) -> list:
        """Return all station names in numbering order."""
        return list(self.number_to_station)

    def lines_of(self, name) -> list:
        """Return the list of lines serving a station."""
        return list(self.graph.station_lines.get(name, []))

    def all_lines(self) -> list:
        """Return a sorted list of all line names known to the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        for edge in self.graph.edges():
            lines.add(edge.line)
        return sorted(lines)

    def line_station_names(self, line) -> list:
        """Return the names of stations served by a line, in numbering order."""
        return [name for name in self.number_to_station if line in self.lines_of(name)]

    def transfer_stations(self) -> list:
        """Return the names of stations served by more than one line."""
        return [name for name in self.number_to_station if len(self.lines_of(name)) > 1]

    # ----- construction and updates -----
    def add_station(self, name, lines=()) -> int:
        """Add a station (or merge lines into an existing one) and return its number."""
        if not isinstance(name, str) or not name.strip():
            raise NetworkError("Station name cannot be empty")
        name = name.strip()
        if name in self.station_to_number:
            number = self.station_to_number[name]
            merged = self.lines_of(name) + [line for line in lines if line not in self.lines_of(name)]
            self.graph.set_station_lines(name, merged)
            return number
        number = len(self.number_to_station)
        self.number_to_station.append(name)
        self.station_to_number[name] = number
        self.graph.add_node(number)
        self.graph.set_station_lines(name, lines)
        return number

    def add_connection(self, source_name, dest_name, distance, line) -> None:
        """Add or update the direct connection between two stations on a line.

        Args:
            source_name: Name of the first station.
            dest_name: Name of the second station.
            distance: Distance in meters (positive integer).
            line: Line that operates the connection.
        """
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
            raise NetworkError(f"Invalid distance {distance!r} between '{source_name}' and '{dest_name}'")
        if source_name == dest_name:
            raise NetworkError("A connection must join two different stations")
        u = self.add_station(source_name, [line])
        v = self.add_station(dest_name, [line])
        distance = int(distance)
        existing = self.graph.find_edge(u, v, line)
        if existing is not None:
            self.graph.update_distance(u, v, distance, line)
        else:
            self.graph.add_edge(Edge(u, v, distance, line))

    def add_line(self, line_name, stations, distances) -> None:
        """Add a new line.

        Args:
            line_name: Name of the new line.
            stations: Ordered list of station names on the line.
            distances: Distances in meters between consecutive stations
                (length must be len(stations) - 1).
        """
        if not isinstance(line_name, str) or not line_name.strip():
            raise NetworkError("Line name cannot be empty")
        line_name = line_name.strip()
        if line_name in self.all_lines():
            raise NetworkError(f"Line '{line_name}' already exists")
        if len(stations) < 2:
            raise NetworkError("A line needs at least two stations")
        if len(distances) != len(stations) - 1:
            raise NetworkError("Number of distances must be one less than number of stations")
        for name in stations:
            self.add_station(name, [line_name])
        for i, distance in enumerate(distances):
            self.add_connection(stations[i], stations[i + 1], distance, line_name)

    def modify_station(self, old_name, new_name=None, lines=None) -> None:
        """Rename a station and/or replace its list of lines."""
        number = self.station_number(old_name)
        if lines is not None:
            self.graph.set_station_lines(old_name, lines)
        if new_name is not None and new_name.strip() and new_name.strip() != old_name:
            new_name = new_name.strip()
            if new_name in self.station_to_number:
                raise NetworkError(f"Station '{new_name}' already exists")
            self.number_to_station[number] = new_name
            del self.station_to_number[old_name]
            self.station_to_number[new_name] = number
            self.graph.station_lines[new_name] = self.graph.station_lines.pop(old_name, [])

    def update_distance(self, name_a, name_b, distance, line=None) -> None:
        """Update the distance between two directly connected stations."""
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or distance <= 0:
            raise NetworkError("Distance must be a positive number of meters")
        u = self.station_number(name_a)
        v = self.station_number(name_b)
        updated = self.graph.update_distance(u, v, int(distance), line)
        if updated == 0:
            raise NetworkError(f"No direct connection between '{name_a}' and '{name_b}'")


def build_network(data) -> SubwayNetwork:
    """Build a SubwayNetwork from the parsed subway dataset.

    Args:
        data: Dictionary with "stations" and "connections" lists.

    Returns:
        The constructed SubwayNetwork.

    Raises:
        NetworkError: If the dataset contains invalid or incomplete entries.
    """
    network = SubwayNetwork()
    try:
        for station in data["stations"]:
            name = station["name"]
            lines = station.get("lines", [])
            if not isinstance(name, str):
                raise NetworkError("Station name must be a string")
            network.add_station(name, lines)
        for conn in data["connections"]:
            network.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
    except KeyError as exc:
        raise NetworkError(f"Missing field in subway data: {exc}") from exc
    return network
