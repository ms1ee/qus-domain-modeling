"""Status display and ASCII map visualisation."""

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import ORDER_COMPLETED, Order
from path_planner import (
    MAP_SIZE,
    PathPlanner,
    estimate_ticks,
    path_length,
    to_cell_index,
)
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]
SCALE = 50  # canvas units per character; grid lines land on even indices
MAP_LEGEND = (
    "Legend: R rider  S restaurant  C customer  # street  "
    ". cell center  * route"
)


class DisplayManager:
    """Renders status tables, rider logs, and the ASCII map."""

    def __init__(self) -> None:
        """Create the display manager with its own path planner."""
        self._planner = PathPlanner()

    @staticmethod
    def _cell(point: Sequence[int]) -> Tuple[int, int]:
        """Return the ``(row, col)`` canvas index for a map point."""
        return int(point[1]) // SCALE, int(point[0]) // SCALE

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[Order] = (),
        routes: Optional[Iterable[Sequence[Point]]] = None,
    ) -> str:
        """Render the 8x8 grid as an ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') positions
                are marked (completed orders are skipped).
            routes: Optional polylines drawn with '*'.

        Returns:
            Multi-line string containing the map and legend.
        """
        size = MAP_SIZE // SCALE + 1
        canvas = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(size)]
            for r in range(size)
        ]

        for route in routes or []:
            points = list(route)
            for a, b in zip(points, points[1:]):
                r1, c1 = self._cell(a)
                r2, c2 = self._cell(b)
                for r in range(min(r1, r2), max(r1, r2) + 1):
                    for c in range(min(c1, c2), max(c1, c2) + 1):
                        if canvas[r][c] not in "SCR":
                            canvas[r][c] = "*"

        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            r, c = self._cell(order.res_pos)
            canvas[r][c] = "S"
            r, c = self._cell(order.cus_pos)
            canvas[r][c] = "C"

        for rider in riders:
            r, c = self._cell(rider.position)
            canvas[r][c] = "R"

        lines = [" ".join(row) for row in canvas]
        lines.append(MAP_LEGEND)
        return "\n".join(lines)

    def render_route(self, order: Order, rider: Rider) -> str:
        """Render the planned pickup and delivery route for an assignment.

        Args:
            order: The assigned order.
            rider: The rider receiving the order.

        Returns:
            Text summary with speed, estimated time, and the route map.
        """
        start = rider.position
        pickup_path = self._planner.plan(start, order.res_pos)
        delivery_path = self._planner.plan(order.res_pos, order.cus_pos)
        full_route: List[Point] = [start] + pickup_path + delivery_path

        pick_len = path_length(start, pickup_path)
        del_len = path_length(order.res_pos, delivery_path)
        pick_ticks = estimate_ticks(pick_len, rider.speed)
        del_ticks = estimate_ticks(del_len, rider.speed)

        summary = [
            f"Order #{order.id} assigned to rider {rider.rider_id}",
            f"Rider speed: {rider.speed} units/tick",
            f"Pickup leg: {pick_len} units, ~{pick_ticks} tick(s)",
            f"Delivery leg: {del_len} units, ~{del_ticks} tick(s)",
            f"Estimated total: ~{pick_ticks + del_ticks} tick(s) "
            "(direct trip, queued orders not included)",
            "Route map:",
        ]
        summary.append(self.render_map([rider], [order], [full_route]))
        return "\n".join(summary)

    def render_status(self, funds: int, tick: int, riders: Sequence[Rider],
                      pending_count: int) -> str:
        """Render the system status snapshot.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: All riders.
            pending_count: Number of pending orders.

        Returns:
            Multi-line status text.
        """
        idle = sum(1 for r in riders if r.state == 0 and not r.orders)
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)} (idle: {idle})",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos ({rider.x:>3},{rider.y:>3}) | "
                f"{STATE_NAMES.get(rider.state, 'unknown'):<10} | "
                f"orders: {len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table with details for all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<11}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>9.2f} {taken:>6} {rider:>6} {o.status:<11}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render the status change history of all riders.

        Args:
            riders: Riders whose logs should be displayed.

        Returns:
            Multi-line log text.
        """
        lines: List[str] = []
        for rider in riders:
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"[t={entry['time']:>4}] Rider {rider.rider_id:>3} | "
                    f"{entry['event']:<22} | order {order:>4} | "
                    f"at ({entry['x']:>3},{entry['y']:>3}) | {entry['state_name']}"
                )
        return "\n".join(lines) if lines else "No rider status changes recorded."
