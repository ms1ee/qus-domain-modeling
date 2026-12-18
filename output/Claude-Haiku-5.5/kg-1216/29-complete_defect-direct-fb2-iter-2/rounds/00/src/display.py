"""Status displays and ASCII map visualisation."""

import math
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from path_planner import CELL_CENTER_OFFSET, CELL_SIZE, GRID_DIM, Point, estimate_ticks, path_length
from rider import STATE_NAMES, Rider

NODE_STEP = CELL_SIZE // 2
CANVAS_SIZE = 2 * GRID_DIM - 1
Cell = Tuple[int, int]


class DisplayManager:
    """Formats system status, order and rider information, and the ASCII map.

    Map layout: the 8x8 grid of cell centres is drawn as a 15x15 character
    canvas. Cell centres (nodes) sit on even canvas indices; the street
    segments between adjacent nodes sit on odd indices and are drawn as '#'.
    """

    LEGEND = "Legend: R rider  S restaurant  C customer  # street  * route  . empty"

    @staticmethod
    def to_canvas(value: int) -> int:
        """Convert a map coordinate into a canvas index.

        Args:
            value: Coordinate in the range 0-800.

        Returns:
            Canvas index clamped to ``0..14``.
        """
        index = int(math.floor((value - CELL_CENTER_OFFSET) / NODE_STEP + 0.5))
        return max(0, min(CANVAS_SIZE - 1, index))

    def _cell_of(self, point: Point) -> Cell:
        """Return the ``(row, col)`` canvas cell of a map point."""
        return (self.to_canvas(point[1]), self.to_canvas(point[0]))

    def _segment_cells(self, a: Point, b: Point) -> Iterator[Cell]:
        """Yield canvas cells covered by an axis-aligned segment.

        Args:
            a: Segment start point.
            b: Segment end point.

        Yields:
            ``(row, col)`` tuples along the segment.
        """
        ra, ca = self._cell_of(a)
        rb, cb = self._cell_of(b)
        if ra == rb:
            for col in range(min(ca, cb), max(ca, cb) + 1):
                yield (ra, col)
        elif ca == cb:
            for row in range(min(ra, rb), max(ra, rb) + 1):
                yield (row, ca)
        else:
            yield (ra, ca)
            yield (rb, cb)

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[Any] = (),
        route: Optional[Sequence[Point]] = None,
        route_origin: Optional[Point] = None,
    ) -> str:
        """Render the ASCII map with riders, orders and an optional route.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders to draw: restaurants as 'S', customers as 'C'.
                Completed orders are skipped.
            route: Ordered waypoints drawn as '*' line segments.
            route_origin: Starting point of the route.

        Returns:
            Multi-line string containing the map and legend.
        """
        canvas = [
            ["#" if (row % 2) != (col % 2) else "." for col in range(CANVAS_SIZE)]
            for row in range(CANVAS_SIZE)
        ]

        if route:
            origin = route_origin if route_origin is not None else route[0]
            points = [origin] + list(route)
            for a, b in zip(points, points[1:]):
                for row, col in self._segment_cells(a, b):
                    canvas[row][col] = "*"

        for order in orders:
            if getattr(order, "status", "") == "completed":
                continue
            row, col = self._cell_of(order.res_center)
            canvas[row][col] = "S"
            row, col = self._cell_of(order.cus_center)
            canvas[row][col] = "C"

        for rider in riders:
            row, col = self._cell_of(rider.pos)
            canvas[row][col] = "R"

        lines = [
            "Map (8x8 cell centres at x/y = 50,150,...,750; top row is y=50)",
            "      " + " ".join(f"{self._node_label(c)}" for c in range(CANVAS_SIZE)),
        ]
        for row in range(CANVAS_SIZE):
            prefix = f"y={self._node_value(row):>3} " if row % 2 == 0 else "      "
            lines.append(prefix + " ".join(canvas[row]))
        lines.append(self.LEGEND)
        return "\n".join(lines)

    @staticmethod
    def _node_value(index: int) -> int:
        """Return the map coordinate of canvas node ``index`` (even index)."""
        return index // 2 * CELL_SIZE + CELL_CENTER_OFFSET

    def _node_label(self, col: int) -> str:
        """Return a one-character column marker (node columns only)."""
        return "|" if col % 2 == 0 else " "

    def format_status(self, snapshot: Dict[str, Any]) -> str:
        """Format the system snapshot for the ``status`` command.

        Args:
            snapshot: Dictionary produced by ``SystemManager.snapshot``.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Simulated tick : {snapshot['tick']}",
            f"System funds   : {snapshot['funds']}",
            f"Riders         : {snapshot['rider_count']}",
            f"Pending orders : {snapshot['pending_orders']}",
        ]
        for rider in snapshot["riders"]:
            orders = ", ".join(f"#{oid}" for oid in rider["orders"]) or "none"
            lines.append(
                f"  Rider #{rider['rider_id']:<3} | state: {rider['state_name']:<10} "
                f"| pos: ({rider['x']},{rider['y']}) | speed: {rider['speed']} "
                f"| orders: {orders} | special case: {'yes' if rider['special_case'] else 'no'}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Iterable[Any]) -> str:
        """Format every order for the ``orders`` command.

        Args:
            orders: Order objects.

        Returns:
            Multi-line text, one line per order.
        """
        lines: List[str] = []
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "-"
            efficiency = order.efficiency if order.efficiency is not None else "-"
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"Order #{order.id} | status: {order.status} | start tick: {order.start_tick} "
                f"| restaurant: {order.res_center} | customer: {order.cus_center} "
                f"| distance: {order.distance} | time taken: {taken} "
                f"| efficiency: {efficiency} | rider: {rider}"
            )
        return "\n".join(lines) if lines else "No orders recorded."

    def format_rider_log(self, riders: Iterable[Rider]) -> str:
        """Format every rider's status-change log for the ``riders`` command.

        Args:
            riders: Rider objects.

        Returns:
            Multi-line text with one line per recorded event.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order = f"#{entry['order_id']}" if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [tick {entry['time']:>4}] {entry['event']:<22} order={order:<5} "
                    f"pos=({entry['x']},{entry['y']}) state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines) if lines else "No riders available."

    def format_start_result(
        self,
        order: Any,
        rider: Optional[Rider],
        new_rider: Optional[Rider],
        route: Sequence[Point],
        funds: int,
        riders: Iterable[Rider],
    ) -> str:
        """Format the response to the ``start`` command.

        Args:
            order: The created order.
            rider: The rider it was assigned to, or None.
            new_rider: A newly recruited rider, or None.
            route: Planned route of the assigned rider.
            funds: Current system funds.
            riders: All riders, for drawing the map.

        Returns:
            Multi-line response text including the route map.
        """
        lines = [
            f"Order #{order.id} created.",
            f"Restaurant grid point : {order.res_center}",
            f"Customer grid point   : {order.cus_center}",
        ]
        if new_rider is not None:
            lines.append(f"New rider added       : #{new_rider.rider_id} (funds now {funds})")
        else:
            lines.append(f"No new rider added    : funds {funds}")

        if rider is None:
            lines.append("No rider available: order is pending until a rider is free.")
            return "\n".join(lines)

        length = path_length(rider.pos, route)
        ticks = estimate_ticks(length, rider.speed) if length else 0
        lines.append(f"Assigned rider        : #{rider.rider_id} (speed {rider.speed} units/tick)")
        lines.append(f"Route length          : {length} units, about {ticks} ticks to finish queued orders")
        lines.append(self.render_map(riders=riders, orders=[order], route=route, route_origin=rider.pos))
        return "\n".join(lines)
