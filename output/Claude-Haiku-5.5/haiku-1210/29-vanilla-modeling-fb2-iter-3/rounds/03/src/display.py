"""Status tables and ASCII map rendering."""

import math
from typing import Iterable, List, Optional, Tuple

import config
from order_model import Order
from path_planner import Route
from rider import Rider

Canvas = List[List[str]]


class DisplayManager:
    """Builds the text output for status, orders, rider logs and maps.

    The ASCII map uses a canvas of 2*8-1 = 15 by 15 characters. Cell centres
    sit on even indices, grid lines (streets) on odd indices. Row 0 is y=0.

    Attributes:
        map_symbols: Symbol mapping used on the map.
    """

    def __init__(self) -> None:
        """Create the display manager with the standard symbol set."""
        self.map_symbols = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }
        self.canvas_size = 2 * config.GRID_SIZE - 1

    # ----- map helpers ------------------------------------------------------
    def _to_canvas(self, point: Tuple[int, int]) -> Tuple[int, int]:
        """Convert a map point to canvas ``(row, col)``."""
        half = config.CELL_SIZE // 2
        step = config.CELL_SIZE // 2
        col = int(round((point[0] - half) / step))
        row = int(round((point[1] - half) / step))
        limit = self.canvas_size - 1
        return max(0, min(row, limit)), max(0, min(col, limit))

    def _draw_segment(self, canvas: Canvas, start: Tuple[int, int],
                      end: Tuple[int, int]) -> None:
        """Draw an axis-aligned route segment with route symbols."""
        r1, c1 = self._to_canvas(start)
        r2, c2 = self._to_canvas(end)
        symbol = self.map_symbols["route"]
        points: List[Tuple[int, int]] = []
        for c in range(min(c1, c2), max(c1, c2) + 1):
            points.append((r1, c))
        for r in range(min(r1, r2), max(r1, r2) + 1):
            points.append((r, c2))
        for r, c in points:
            if canvas[r][c] in (self.map_symbols["street"], self.map_symbols["empty"]):
                canvas[r][c] = symbol

    def render_map(self, riders: Iterable[Rider], orders: Iterable[Order],
                   route: Optional[Route] = None) -> str:
        """Render the ASCII map of riders, orders and an optional route.

        Args:
            riders: Riders to mark with ``R``.
            orders: Orders whose restaurant (``S``) and customer (``C``)
                locations are marked; completed orders are skipped.
            route: Optional route drawn as a connected line graph.

        Returns:
            Multi-line string containing the map and a legend.
        """
        size = self.canvas_size
        canvas: Canvas = []
        for r in range(size):
            row = []
            for c in range(size):
                if r % 2 == 0 and c % 2 == 0:
                    row.append(self.map_symbols["empty"])
                else:
                    row.append(self.map_symbols["street"])
            canvas.append(row)

        if route is not None:
            for a, b in zip(route.waypoints, route.waypoints[1:]):
                self._draw_segment(canvas, a, b)

        for order in orders:
            if order.status == Order.STATUS_COMPLETED:
                continue
            r, c = self._to_canvas(order.res_pos)
            canvas[r][c] = self.map_symbols["restaurant"]
            r, c = self._to_canvas(order.cus_pos)
            canvas[r][c] = self.map_symbols["customer"]

        for rider in riders:
            r, c = self._to_canvas(rider.position)
            canvas[r][c] = self.map_symbols["rider"]

        lines = [" ".join(row) for row in canvas]
        legend = ("Legend: R=rider S=restaurant C=customer "
                  ".=empty #=street *=route")
        return "\n".join(lines) + "\n" + legend

    def render_route(self, order: Order, rider: Rider, route: Route) -> str:
        """Render the route summary and map for a newly assigned order.

        Args:
            order: The assigned order.
            rider: The assigned rider.
            route: Full rider -> restaurant -> customer route.

        Returns:
            Multi-line description including speed and estimated time.
        """
        speed = rider.speed
        distance = route.total_distance
        ticks = math.ceil(distance / speed) if speed > 0 else 0
        header = [
            f"Assigned rider: R{rider.rider_id} at ({rider.x},{rider.y}), "
            f"speed {speed} units/tick",
            f"Route: rider -> restaurant {order.res_pos} -> customer {order.cus_pos}",
            f"Total distance: {distance:.0f} units, estimated time: {ticks} tick(s)",
        ]
        return "\n".join(header) + "\n" + self.render_map([rider], [order], route)

    # ----- text tables ------------------------------------------------------
    def render_status(self, manager) -> str:
        """Render funds, rider count and each rider's state and orders.

        Args:
            manager: The active SystemManager.
        """
        riders = manager.riders
        lines = [
            f"Simulated time: {manager.simulated_time} tick(s)",
            f"System funds: {manager.funds}",
            f"Riders: {len(riders)} (idle: {manager.idle_rider_count()})",
            f"Pending orders: {len(manager.order_manager.pending_orders)}",
            "-" * 70,
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"R{rider.rider_id:<3} at ({rider.x:>3},{rider.y:>3})  "
                f"status: {rider.state_name:<11} "
                f"orders: {len(rider.orders)} {order_ids}")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = [
            "ID    Start  Restaurant   Customer     Distance  Ticks  Rider  Status",
        ]
        for order in orders:
            rider = f"R{order.rider_id}" if order.rider_id is not None else "-"
            ticks = str(order.time_taken) if order.time_taken is not None else "-"
            lines.append(
                f"{order.id:<5} {order.start_time:<6} {str(order.res_pos):<12} "
                f"{str(order.cus_pos):<12} {order.distance:<9.0f} {ticks:<6} "
                f"{rider:<6} {order.status}")
        return "\n".join(lines)

    def render_rider_history(self, riders: Iterable[Rider]) -> str:
        """Render every logged status change for all riders.

        Args:
            riders: Riders whose histories are displayed.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"R{rider.rider_id}:")
            for entry in rider.history:
                order = (f"order #{entry['order_id']}"
                         if entry["order_id"] is not None else "-")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} {order:<12} "
                    f"at ({entry['x']},{entry['y']}) state={entry['state']}")
        return "\n".join(lines) if lines else "No rider events yet."
