"""Construction of the subway network graph from the raw dataset.

Station numbers are assigned here (not by the Graph class): each station
receives the next integer in the order it appears in the dataset.
"""

from models import Edge, Graph


class SubwayNetwork:
    """Bundle of the weighted graph and the station name/number mappings.

    Attributes:
        graph: models.Graph with station numbers as vertices.
        station_to_number: dict station name -> station number.
        number_to_station: dict station number -> station name.
        skipped_connections: list of connection dicts that referenced unknown stations.
    """

    def __init__(self):
        self.graph = Graph()
        self.station_to_number = {}
        self.number_to_station = {}
        self.skipped_connections = []
        self._lines = set()

    def add_station(self, name, lines):
        """Register a station and return its assigned number."""
        if not name:
            raise ValueError("Station name must not be empty")
        if name in self.station_to_number:
            raise ValueError(f"Duplicate station name '{name}'")
        number = len(self.station_to_number)
        self.station_to_number[name] = number
        self.number_to_station[number] = name
        self.graph.add_vertex(number)
        self.graph.set_station_lines(name, lines)
        self._lines.update(lines)
        return number

    def add_connection(self, source, dest, distance, line):
        """Add an undirected connection between two registered stations.

        Returns True if added, False if one endpoint is unknown (recorded in
        skipped_connections).
        """
        if source not in self.station_to_number or dest not in self.station_to_number:
            self.skipped_connections.append({"source": source, "dest": dest,
                                             "distance": distance, "line": line})
            return False
        self.graph.add_edge(Edge(self.station_to_number[source],
                                 self.station_to_number[dest], distance, line))
        self._lines.add(line)
        return True

    def number_of(self, name):
        """Return the station number for a station name."""
        return self.station_to_number[name]

    def name_of(self, number):
        """Return the station name for a station number."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all station names, sorted."""
        return sorted(self.station_to_number)

    def line_names(self):
        """Return all known line names, sorted."""
        return sorted(line for line in self._lines if line)

    def is_transfer_station(self, name):
        """Return True if the station is served by more than one line."""
        return len(self.graph.get_station_lines(name)) > 1


def build_network(data):
    """Build a SubwayNetwork from the dict returned by load_subway_data.

    Connections referencing unknown stations are skipped and recorded in
    the network's skipped_connections list.
    """
    network = SubwayNetwork()
    for station in data.get("stations", []):
        network.add_station(station["name"], station.get("lines", []))
    for conn in data.get("connections", []):
        network.add_connection(conn["source"], conn["dest"], conn["distance"], conn["line"])
    return network
