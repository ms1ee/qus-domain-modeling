"""Status displays and ASCII map rendering."""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

from grid_map import CELL_SIZE, GRID_SIZE, cell_of
from rider import STATE_NAMES

Cell = Tuple[int, int]


def _segment_cells(a: Any_point, b: Any_point) -> List[Cell]:
    """Return the grid cells traversed by an axis-aligned segment."""
    steps = max(abs(b.x - a.x), abs(b.y - a.y))
    count = max(1, steps // 10)
    cells: List[Cell] = []
    for i in range(count + 1):
        x = a.x + (b.x - a.x) * i // count
        y = a.y + (b.y - a.y) * i // count
        cells.append(cell_of(x, y))
    return cells


Any_point = object


class DisplayManager:
    """Renders the system state as text for the command-line interface."""

    def __init__(self) -> None:
        """Create the display manager with the ASCII symbol mapping."""
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route_h": "-",
            "route_v": "|",
            "route_corner": "+",
        }

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    def _draw_route(self, chars: Dict[Cell, str], route) -> None:
        """Draw a route as connected line segments on the character map."""
        points = route.waypoints
        for a, b in zip(points, points[1:]):
            if a.x == b.x and a.y == b.y:
                continue
            symbol = self.map_symbols["route_h"] if a.y == b.y else self.map_symbols["route_v"]
            for cell in _segment_cells(a, b):
                chars[cell] = symbol
        for point in points[1:-1]:
            chars[cell_of(point.x, point.y)] = self.map_symbols["route_corner"]

    def render_map(self, system, routes: Optional[Iterable] = None) -> str:
        """Render the 8x8 ASCII map with riders, orders and optional routes.

        Args:
            system: The :class:`system.SystemManager` to visualise.
            routes: Optional iterable of :class:`path_planner.Route` objects
                to draw as connected segments.

        Returns:
            Multi-line string containing the map.
        """
        chars: Dict[Cell, str] = {}
        for key, cell in system.grid_map.cells.items():
            chars[key] = self.map_symbols["street"] if cell.is_street else self.map_symbols["empty"]
        for route in routes or []:
            self._draw_route(chars, route)
        for order in system.order_manager.order_list:
            if order.is_completed():
                continue
            chars[cell_of(*order.res_pos)] = self.map_symbols["restaurant"]
            chars[cell_of(*order.cus_pos)] = self.map_symbols["customer"]
        for rider in system.riders:
            chars[cell_of(rider.x, rider.y)] = self.map_symbols["rider"]

        centre = CELL_SIZE // 2
        lines = ["Map (8x8 grid, 100 units per cell; labels are cell centres)"]
        lines.append("      " + "".join(f"{gx * CELL_SIZE + centre:>4}" for gx in range(GRID_SIZE)))
        for gy in reversed(range(GRID_SIZE)):
            row = "".join(f"{chars[(gx, gy)]:>4}" for gx in range(GRID_SIZE))
            lines.append(f"{gy * CELL_SIZE + centre:>5} {row}")
        lines.append("Legend: R=rider S=restaurant C=customer #=street .=empty "
                     "-/|=route +=turn")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, system) -> str:
        """Render funds, rider summary and order counts."""
        active = system.order_manager.active_orders()
        lines = [
            f"System funds: {system.funds}",
            f"Simulated time: {system.time}",
            f"Riders: {len(system.riders)} (idle: {system.idle_count()})",
            f"Pending orders: {len(system.order_manager.pending)}",
            f"Active orders: {len(active)}",
        ]
        for rider in system.riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: {STATE_NAMES.get(rider.state, 'unknown')}"
                f" at ({rider.x},{rider.y}) orders={len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_riders(self, system) -> str:
        """Render each rider's details and its full status-change log."""
        if not system.riders:
            return "No riders have been recruited yet."
        lines: List[str] = []
        for rider in system.riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "none"
            lines.append(
                f"Rider #{rider.rider_id}: state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"position=({rider.x},{rider.y}) speed={rider.speed} orders=[{order_ids}]"
            )
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"    t={entry['time']:<4} {entry['event']:<22} order={order:<4} "
                    f"at ({entry['x']},{entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines)

    def render_orders(self, system) -> str:
        """Render a table with every order's details."""
        orders = system.order_manager.order_list
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>14} {'Customer':>14} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = "-" if order.rider_id is None else str(order.rider_id)
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>14} {str(order.cus_pos):>14} "
                f"{order.distance:>9.1f} {time_taken:>6} {rider:>6} {order.status:<12}"
            )
        return "\n".join(lines)
