"""Status displays, ASCII map rendering and order and route reports."""

import math
from typing import List, Optional, Sequence, Tuple

from order_model import ACTIVE_STATUSES, Order
from path_planner import PathPlanner
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]


class DisplayManager:
    """Render the simulator state as plain text.

    The map is drawn on a canvas with one character per 50 units. This gives
    a 17x17 canvas covering the 800x800 map, with 16x16 cells between the
    borders. Street points (x or y a multiple of 100) show as '#', and
    intersections for restaurants, customers, and riders use their own
    symbols.
    """

    MAP_UNIT = 50

    def __init__(self, map_size: int = 800, cell_size: int = 100) -> None:
        """Create a display for the given map geometry.

        Args:
            map_size: Side length of the map in units.
            cell_size: Grid cell size in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.canvas_size = map_size // self.MAP_UNIT + 1

    def _cell_of(self, point: Point) -> Tuple[int, int]:
        """Return the (row, col) canvas index for a map point."""
        col = min(max(int(point[0]) // self.MAP_UNIT, 0), self.canvas_size - 1)
        row = min(max(int(point[1]) // self.MAP_UNIT, 0), self.canvas_size - 1)
        return row, col

    @staticmethod
    def _segment_points(a: Point, b: Point) -> List[Point]:
        """Return every unit point along an axis-aligned segment."""
        ax, ay = a
        bx, by = b
        if ax == bx:
            step = 1 if by >= ay else -1
            return [(ax, y) for y in range(ay, by + step, step)]
        if ay == by:
            step = 1 if bx >= ax else -1
            return [(x, ay) for x in range(ax, bx + step, step)]
        return [a, b]

    def render_map(self, riders: Sequence[Rider], orders: Sequence[Order],
                   routes: Optional[Sequence[Sequence[Point]]] = None) -> str:
        """Render the ASCII map.

        Symbols:
            R rider, S restaurant (active orders), C customer (active orders),
            # street, . empty, * route line.

        Args:
            riders: Riders to show.
            orders: Orders whose active restaurant and customer points are shown.
            routes: Optional list of route polylines to draw.

        Returns:
            Multi-line string.
        """
        size = self.canvas_size
        grid = []
        for row in range(size):
            line = []
            y = row * self.MAP_UNIT
            for col in range(size):
                x = col * self.MAP_UNIT
                on_street = x % self.cell_size == 0 or y % self.cell_size == 0
                line.append("#" if on_street else ".")
            grid.append(line)

        for route in routes or []:
            for a, b in zip(route, route[1:]):
                for point in self._segment_points(a, b):
                    r, c = self._cell_of(point)
                    grid[r][c] = "*"

        for order in orders:
            if order.status not in ACTIVE_STATUSES:
                continue
            r, c = self._cell_of(order.res_pos)
            grid[r][c] = "S"
            r, c = self._cell_of(order.cus_pos)
            grid[r][c] = "C"

        for rider in riders:
            r, c = self._cell_of(rider.position)
            grid[r][c] = "R"

        lines = []
        header = "    " + "".join(
            str((col * self.MAP_UNIT) // 100) if (col * self.MAP_UNIT) % 100 == 0
            else " "
            for col in range(size))
        lines.append("Axes in hundreds of units (map 0..8).")
        lines.append(header)
        for row in range(size):
            y = row * self.MAP_UNIT
            label = f"{y // 100:>2} " if y % 100 == 0 else "   "
            lines.append(label + " " + "".join(grid[row]))
        lines.append("Legend: R=Rider S=Restaurant C=Customer "
                     "#=Street *=Route .=Empty")
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence[Rider],
                      tick: int, pending_count: int) -> str:
        """Render the status snapshot.

        Args:
            funds: Current fund balance.
            riders: All riders.
            tick: Current simulated tick.
            pending_count: Number of unassigned orders.

        Returns:
            Multi-line string.
        """
        idle = sum(1 for r in riders if not r.active_orders())
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)} (idle: {idle})",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            active = rider.active_orders()
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, '?')} "
                f"active_orders={len(active)} "
                f"orders={order_ids if order_ids else '[]'}")
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render the order table.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line string.
        """
        if not orders:
            return "No orders recorded."
        lines = [
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>5} {'Time':>5} {'Rider':>6} {'Status':<11}"
        ]
        for o in orders:
            taken = o.time_taken()
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance():>5} "
                f"{'-' if taken is None else taken:>5} "
                f"{'#' + str(o.rider_id) if o.rider_id is not None else '-':>6} "
                f"{o.status:<11}")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Render the status-change history of every rider.

        Args:
            riders: Riders whose logs are shown.

        Returns:
            Multi-line string.
        """
        if not riders:
            return "No riders."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} "
                         f"(current: {STATE_NAMES.get(rider.state, '?')})")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_txt = "-" if entry["order_id"] is None \
                    else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['time']:>5}  {entry['event']:<20} "
                    f"order={order_txt:<6} at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)

    def render_order_result(self, order: Order, rider: Optional[Rider],
                            new_rider: bool,
                            route: Optional[Sequence[Point]],
                            riders: Sequence[Rider]) -> str:
        """Render the response to a successful start command.

        Args:
            order: The newly created order.
            rider: Assigned rider, or None if the order is pending.
            new_rider: True if a rider was recruited for this order.
            route: Route points from the rider to the restaurant and customer.
            riders: All riders, for the map.

        Returns:
            Multi-line string.
        """
        lines = [
            f"Order #{order.id} created.",
            f"Restaurant grid point: {order.res_pos} "
            f"(input {order.raw_res_pos})",
            f"Customer grid point: {order.cus_pos} "
            f"(input {order.raw_cus_pos})",
            "New rider added: " + (
                f"yes (rider #{rider_id})" if new_rider and rider is not None
                else "yes" if new_rider else "no"),
        ]
        if rider is None:
            lines.append("No rider is available; the order is pending.")
            return "\n".join(lines)

        length = PathPlanner.route_length(route or [])
        eta = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        lines.append(f"Assigned rider: #{rider.rider_id} at "
                     f"({rider.x}, {rider.y})")
        lines.append(f"Speed: {rider.speed} units/tick")
        lines.append(f"Route length: {length} units; estimated time: "
                     f"{eta} ticks")
        lines.append("Route map:")
        lines.append(self.render_map(riders, [order],
                                     routes=[route] if route else None))
        return "\n".join(lines)
