"""Loading, exporting and updating the subway dataset."""

import json

from data_loader import DATA_FILE_PATH, load_subway_data
from network import SubwayNetwork


def build_network(data, data_source=""):
    """Build a ``SubwayNetwork`` from the dict produced by ``load_subway_data``."""
    if not isinstance(data, dict):
        raise ValueError("Subway data must be a dictionary")
    network = SubwayNetwork(data_source=data_source)
    try:
        for item in data.get("stations", []):
            network.add_station(item["name"], item.get("lines", []))
        for item in data.get("connections", []):
            network.add_connection(item["source"], item["dest"], item["distance"], item["line"])
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed subway data record: {exc}") from exc
    return network


class DataManager:
    """Manages the subway dataset file and the in-memory network.

    Attributes:
        data_file_path: path of the JSON dataset.
        network: the loaded ``SubwayNetwork`` (None until ``load`` is called).
    """

    def __init__(self, data_file_path=DATA_FILE_PATH):
        self.data_file_path = data_file_path
        self.network = None

    @property
    def station_to_number(self):
        """Station name -> station number mapping of the loaded network."""
        return self.network.station_to_number if self.network is not None else {}

    def load(self):
        """Load the dataset file and build the network."""
        data = load_subway_data(self.data_file_path)
        self.network = build_network(data, data_source=self.data_file_path)
        return self.network

    def export_data(self, network=None):
        """Return the network content in the same structure as the dataset file."""
        net = network if network is not None else self.network
        if net is None:
            raise RuntimeError("No network loaded")
        ordered = sorted(net.station_to_number, key=lambda name: net.station_to_number[name])
        stations = [{"name": name, "lines": net.graph.get_station_lines(name)} for name in ordered]
        connections = [
            {
                "source": net.get_station_name(edge.source),
                "dest": net.get_station_name(edge.dest),
                "distance": edge.distance,
                "line": edge.line,
            }
            for edge in net.graph.edges()
        ]
        return {"stations": stations, "connections": connections}

    def save(self, path, network=None):
        """Write the network to a JSON file at ``path``."""
        data = self.export_data(network)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return path
