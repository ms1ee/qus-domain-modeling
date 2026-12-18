"""Route query service: ties together graph search, fare calculation and reporting."""

from fare_calculator import Sum_money, calculate_estimated_time
from path_report import build_report
from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route query cannot be answered."""


class RouteService:
    """Answers route queries against a :class:`data_manager.SubwayNetwork`.

    Attributes:
        network: The subway network used for queries.
    """

    def __init__(self, network):
        self.network = network

    def query(self, start_name, end_name, config=None):
        """Compute the route, fare and summary between two official station names.

        Args:
            start_name: Official starting station name.
            end_name: Official ending station name.
            config: PathfindingConfig (defaults to shortest-distance mode).

        Returns:
            dict: Report dictionary produced by ``path_report.build_report``.

        Raises:
            RouteError: For invalid stations, identical endpoints, unreachable
                destinations, or fare/path calculation failures.
        """
        if config is None:
            config = PathfindingConfig()
        try:
            config.validate()
        except ValueError as exc:
            raise RouteError(f"Invalid query configuration: {exc}") from exc

        if start_name == end_name:
            raise RouteError("Starting station cannot be the same as the ending station")
        for name in (start_name, end_name):
            if not self.network.has_station(name):
                raise RouteError(f"Station '{name}' does not exist")

        source = self.network.number_of(start_name)
        target = self.network.number_of(end_name)
        try:
            search = ShortestPath(self.network.graph, source, config)
        except (ValueError, KeyError) as exc:
            raise RouteError(f"Path calculation failed: {exc}") from exc

        if not search.has_path_to(target):
            raise RouteError(
                f"No route found from '{start_name}' to '{end_name}' "
                f"within {config.max_transfers} transfer(s)")

        stations, edges = search.path_with_edges(target)
        distance = search.dist_to[target]
        transfers = search.get_transfer_count(target)
        try:
            fare = Sum_money(distance)
            estimated_time = calculate_estimated_time(distance, transfers)
        except (TypeError, ValueError) as exc:
            raise RouteError(f"Fare calculation failed: {exc}") from exc

        names = [self.network.name_of(n) for n in stations]
        return build_report((start_name, end_name), config, names, edges,
                            distance, fare, transfers, estimated_time,
                            station_lines=self.network.lines_of)
