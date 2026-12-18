"""
Builds the weighted subway network graph from the raw dataset.

Station names are mapped to integer station numbers here; the ``Graph``
object itself only knows about numbers and names attached via
``set_station_lines``.
"""

from models import Edge, Graph


class SubwayNetwork:
    """Container bundling the graph with name <-> number mappings.

    Attributes:
        graph: the weighted ``Graph`` instance.
        station_to_number: dict mapping station name -> station number.
        number_to_station: dict mapping station number -> station name.
        data: the raw dataset this network was built from.
    """

    def __init__(self, graph, station_to_number, number_to_station, data):
        self.graph = graph
        self.station_to_number = station_to_number
        self.number_to_station = number_to_station
        self.data = data

    def number(self, name):
        """Return the station number for ``name`` (KeyError if unknown)."""
        return self.station_to_number[name]

    def name(self, number):
        """Return the station name for ``number``."""
        return self.number_to_station[number]

    def station_names(self):
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number.keys())

    def station_lines(self, name):
        """Return the lines serving ``name``."""
        return list(self.graph.station_lines.get(name, []))

    def all_lines(self):
        """Return the set of all line names appearing in the network."""
        lines = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return lines

    def transfer_stations(self):
        """Return a dict of transfer stations (name -> sorted list of lines).

        A transfer station is a station served by more than one line.
        """
        result = {}
        for name, lines in self.graph.station_lines.items():
            unique = sorted(set(lines))
            if len(unique) > 1:
                result[name] = unique
        return result


def build_network(data):
    """Build a ``SubwayNetwork`` from a dataset dictionary.

    Args:
        data: dict with ``stations`` and ``connections`` lists.

    Returns:
        SubwayNetwork: the constructed network.
    """
    graph = Graph()
    station_to_number = {}
    number_to_station = {}

    def register(name):
        if name not in station_to_number:
            number = len(station_to_number)
            station_to_number[name] = number
            number_to_station[number] = name
            graph.add_vertex(number)
        return station_to_number[name]

    for station in data.get("stations", []):
        name = station["name"]
        register(name)
        graph.set_station_lines(name, station.get("lines", []))

    for conn in data.get("connections", []):
        src_name = conn["source"]
        dst_name = conn["dest"]
        line = conn["line"]
        src = register(src_name)
        dst = register(dst_name)
        for name in (src_name, dst_name):
            if name not in graph.station_lines:
                graph.set_station_lines(name, [])
        graph.add_edge(Edge(src, dst, conn["distance"], line))

    return SubwayNetwork(graph, station_to_number, number_to_station, data)
