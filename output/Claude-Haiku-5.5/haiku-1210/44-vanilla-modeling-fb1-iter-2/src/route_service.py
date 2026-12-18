"""Route query service: ties together station resolution, path search,
transfer analysis, fare calculation and summary generation.
"""

import datetime

from fare_calculator import Sum_money, calculate_estimated_time
from models import InvalidInputError, PathNotFoundError, StationNotFoundError, SubwayError
from pathfinding import MODE_SHORTEST_DISTANCE, PathfindingConfig, ShortestPath


class RouteService:
    """Answers passenger route queries using a ``DataManager``."""

    def __init__(self, data_manager):
        self.data_manager = data_manager

    def resolve_station(self, text, role):
        """Standardize a user-supplied station name.

        Args:
            text: Raw user text.
            role: "Starting" or "Ending" (used in error messages).

        Returns:
            str: Official station name.

        Raises:
            InvalidInputError: If the text is empty.
            StationNotFoundError: If no station matches.
        """
        if text is None or not str(text).strip():
            raise InvalidInputError(f"{role} station name cannot be empty")
        name = self.data_manager.standardize_station_name(str(text))
        if name is None:
            raise StationNotFoundError(
                f"{role} station '{str(text).strip()}' does not exist, please check the station name"
            )
        return name

    def query(self, start_text, end_text, mode=MODE_SHORTEST_DISTANCE, max_transfers=None, line_preference=None):
        """Compute the route, fare and summary between two stations.

        Args:
            start_text: Starting station name (user text).
            end_text: Ending station name (user text).
            mode: Path query mode.
            max_transfers: Optional maximum number of transfers.
            line_preference: Optional list of preferred line names.

        Returns:
            dict: Result with keys ``query``, ``path``, ``distance``, ``fare_yuan``,
            ``estimated_time_minutes``, ``transfer_count``, ``transfers``,
            ``lines`` and ``segments``.

        Raises:
            SubwayError subclasses for invalid input, unknown stations,
            missing paths or calculation failures.
        """
        start = self.resolve_station(start_text, "Starting")
        end = self.resolve_station(end_text, "Ending")
        if start == end:
            raise InvalidInputError("Starting station cannot be the same as the ending station")

        preferred = list(line_preference or [])
        try:
            config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
        except ValueError as exc:
            raise InvalidInputError(str(exc)) from exc

        manager = self.data_manager
        source = manager.number_of(start)
        target = manager.number_of(end)

        try:
            search = ShortestPath(manager.graph, source, config)
            if not search.has_path_to(target):
                raise PathNotFoundError(
                    f"No route found from '{start}' to '{end}'"
                    + (f" within {max_transfers} transfer(s)" if max_transfers is not None else "")
                )
            numbers, edges = search.path_with_edges(target)
        except SubwayError:
            raise
        except Exception as exc:  # pragma: no cover - defensive
            raise SubwayError(f"Path calculation failed: {exc}") from exc

        names = [manager.name_of(number) for number in numbers]
        segments, transfers, lines = self._analyse(names, edges)
        total_distance = float(sum(edge.distance for edge in edges))

        try:
            fare = Sum_money(total_distance)
            estimated = calculate_estimated_time(total_distance, len(transfers))
        except (TypeError, ValueError, ArithmeticError) as exc:
            raise SubwayError(f"Fare calculation failed: {exc}") from exc

        return {
            "query": {
                "start": start,
                "end": end,
                "mode": mode,
                "max_transfers": max_transfers,
                "line_preference": preferred,
                "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
            },
            "path": names,
            "distance": {
                "meters": round(total_distance, 1),
                "kilometers": round(total_distance / 1000.0, 3),
            },
            "fare_yuan": fare,
            "estimated_time_minutes": round(estimated, 1),
            "transfer_count": len(transfers),
            "transfers": transfers,
            "lines": lines,
            "segments": segments,
        }

    @staticmethod
    def _analyse(names, edges):
        """Split the path into line segments and identify transfer stations.

        Returns:
            tuple: (segments, transfers, involved_lines)
        """
        segments = []
        segment_start = 0
        for index, edge in enumerate(edges):
            is_last = index == len(edges) - 1
            if is_last or edges[index + 1].line != edge.line:
                segment_edges = edges[segment_start:index + 1]
                segments.append(
                    {
                        "line": edge.line,
                        "from": names[segment_start],
                        "to": names[index + 1],
                        "stations": names[segment_start:index + 2],
                        "station_hops": len(segment_edges),
                        "distance_m": round(float(sum(e.distance for e in segment_edges)), 1),
                    }
                )
                segment_start = index + 1

        transfers = []
        for previous, following in zip(segments, segments[1:]):
            transfers.append(
                {
                    "station": previous["to"],
                    "from_line": previous["line"],
                    "to_line": following["line"],
                }
            )

        lines = []
        for segment in segments:
            if segment["line"] not in lines:
                lines.append(segment["line"])
        return segments, transfers, lines
