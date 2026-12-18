"""Status displays and ASCII map visualisation."""

from __future__ import annotations

from typing import Iterable

from grid import GRID_DIM, point_to_cell
from path_planner import route_length

LEGEND = "Legend: R=rider  S=restaurant  C=customer  .=empty  #=street"


class DisplayManager:
    """Formats system status, order tables, rider logs and the ASCII map."""

    @staticmethod
    def _canvas_pos(cell: tuple[int, int]) -> tuple[int, int]:
        """Map a grid cell to its ``(row, column)`` on the character canvas.

        Cells occupy even canvas positions; odd positions hold street links.
        Row 0 is the top of the map, which represents the highest y values.
        """
        i, j = cell
        return 2 * (GRID_DIM - 1 - j), 2 * i

    def render_map(
        self,
        riders: Iterable = (),
        orders: Iterable = (),
        route: list[tuple[int, int]] | None = None,
    ) -> str:
        """Render the 8x8 ASCII map.

        Args:
            riders: Riders to mark with ``R``.
            orders: Orders whose restaurant (``S``) and customer (``C``)
                positions are marked. Completed orders are skipped.
            route: Optional list of points whose segments are drawn as ``#``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = 2 * GRID_DIM - 1
        canvas = [[" "] * size for _ in range(size)]
        for i in range(GRID_DIM):
            for j in range(GRID_DIM):
                row, col = self._canvas_pos((i, j))
                canvas[row][col] = "."

        if route:
            for a, b in zip(route, route[1:]):
                row_a, col_a = self._canvas_pos(point_to_cell(*a))
                row_b, col_b = self._canvas_pos(point_to_cell(*b))
                canvas[(row_a + row_b) // 2][(col_a + col_b) // 2] = "#"

        markers: dict[tuple[int, int], str] = {}
        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            markers[point_to_cell(*order.restaurant_center)] = "S"
            markers[point_to_cell(*order.customer_center)] = "C"
        for rider in riders:
            markers[point_to_cell(rider.x, rider.y)] = "R"

        for cell, glyph in markers.items():
            row, col = self._canvas_pos(cell)
            canvas[row][col] = glyph

        lines = ["".join(row) for row in canvas]
        return "\n".join(lines) + "\n" + LEGEND

    @staticmethod
    def format_status(funds: int, tick: int, riders: Iterable) -> str:
        """Return the system snapshot shown by the ``status`` command."""
        riders = list(riders)
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: state={rider.state_name}, "
                f"position=({rider.x},{rider.y}), speed={rider.speed}, "
                f"orders={order_ids}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders: Iterable) -> str:
        """Return a table of all orders."""
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':<5}{'Start':<7}{'Restaurant':<14}{'Customer':<14}"
            f"{'Dist':<7}{'Time':<7}{'Rider':<8}{'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            rider = f"R{o.rider_id}" if o.rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:<5}{o.start_tick:<7}"
                f"{str(o.res_pos):<14}{str(o.cus_pos):<14}"
                f"{o.distance:<7}{str(taken):<7}{rider:<8}{o.status:<12}"
            )
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs(riders: Iterable) -> str:
        """Return every recorded status change for all riders."""
        riders = list(riders)
        if not riders:
            return "No riders yet."
        lines: list[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick={entry['tick']:<5} event={entry['event']:<22} "
                    f"order={str(order):<5} pos=({entry['x']},{entry['y']}) "
                    f"state={entry['state']}"
                )
        return "\n".join(lines)

    @staticmethod
    def format_route_summary(
        rider_id: int,
        route: list[tuple[int, int]],
        speed: int,
        estimated_ticks: int,
    ) -> str:
        """Return a short description of a planned route."""
        distance = route_length(route)
        return (
            f"Rider #{rider_id} route: {len(route) - 1} segment(s), "
            f"distance={distance} units, speed={speed} units/tick, "
            f"estimated time={estimated_ticks} tick(s)"
        )
