"""Query orchestration: validates input, runs path search, fare and summary generation."""

from typing import Optional

from fare_calculator import Sum_money
from path_report import summarize_path
from pathfinding import MODE_SHORTEST_DISTANCE, PathfindingConfig, ShortestPath
from subway_network import SubwayNetwork


class QueryError(Exception):
    """Raised for invalid or unanswerable route queries; the message is user-facing."""


class QueryService:
    """Answers route queries on a ``SubwayNetwork``."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    def resolve_station(self, raw_name: str, role: str) -> str:
        """Standardise a station name, raising QueryError if it does not exist.

        Args:
            raw_name: Name as typed by the user.
            role: "Starting" or "Ending", used in the error message.
        """
        text = (raw_name or "").strip()
        name = self.network.find_station(text) if text else None
        if name is None:
            raise QueryError(
                f"{role} station '{text}' does not exist, please check the station name"
            )
        return name

    def query(
        self,
        start: str,
        end: str,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        line_preference: Optional[str] = None,
    ) -> dict:
        """Compute the route between two stations and return its summary.

        Args:
            start: Starting station name.
            end: Ending station name.
            mode: Query mode (shortest_distance, least_transfer, comprehensive).
            max_transfers: Optional maximum number of transfers.
            line_preference: Optional preferred line name.

        Returns:
            A summary dictionary as produced by ``path_report.summarize_path``.

        Raises:
            QueryError: On invalid input, unknown stations, or no feasible route.
        """
        start_name = self.resolve_station(start, "Starting")
        end_name = self.resolve_station(end, "Ending")
        if start_name == end_name:
            raise QueryError("Starting station cannot be the same as the ending station")

        preferred = [line_preference] if line_preference else []
        config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
        try:
            search = ShortestPath(self.network.graph, self.network.get_station_number(start_name), config)
        except ValueError as exc:
            raise QueryError(f"Invalid query configuration: {exc}") from exc

        target = self.network.get_station_number(end_name)
        nodes, edges = search.path_with_edges(target)
        if not nodes:
            constraint = (
                f" within {max_transfers} transfer(s)" if max_transfers is not None else ""
            )
            raise QueryError(f"No route found from '{start_name}' to '{end_name}'{constraint}")

        try:
            total = sum(edge.weight for edge in edges)
            Sum_money(total)
        except (TypeError, ValueError) as exc:
            raise QueryError(f"Fare calculation failed: {exc}") from exc

        query_info = {
            "start": start_name,
            "end": end_name,
            "mode": mode,
            "max_transfers": max_transfers,
            "line_preference": line_preference,
        }
        return summarize_path(self.network, query_info, nodes, edges)
