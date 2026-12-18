"""Rendering helpers for the ASCII map, status panels, orders and logs."""

from typing import Any, Dict, Iterable, List, Optional, Sequence

from order_model import COMPLETED
from path_planner import CELL_SIZE, GRID_DIM, Point
from rider import STATE_NAMES

SYMBOLS: Dict[str, str] = {
    "intersection": "+",
    "street_h": "-",
    "street_v": "|",
    "route": "*",
    "route_h": "=",
    "route_v": ":",
    "restaurant": "R",
    "customer": "C",
    "shared": "@",
    "empty": " ",
}

LEGEND = (
    "Legend: + intersection  - | streets  * = : planned route  "
    "R restaurant  C customer  0-9 riders (id mod 10)  @ several riders"
)


class DisplayManager:
    """Builds text output for every information view of the simulator.

    Attributes:
        map_symbols: Mapping of symbol names to the characters drawn on the map.
    """

    def __init__(self) -> None:
        self.map_symbols: Dict[str, str] = dict(SYMBOLS)

    @staticmethod
    def _canvas_pos(point: Point) -> Point:
        """Convert a map coordinate into a (row, col) canvas position."""
        x, y = point
        col = (x // CELL_SIZE) * 2
        row = (GRID_DIM - y // CELL_SIZE) * 2
        return row, col

    def render_map(self, riders: Optional[Iterable[Any]] = None,
                   orders: Optional[Iterable[Any]] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 grid map with riders, active orders and a route.

        Args:
            riders: Riders to draw (digit = id mod 10).
            orders: Active orders; restaurants are drawn as R, customers as C.
            route: Optional list of points (starting at the rider) drawn with
                '*' nodes and '='/':' segments.

        Returns:
            The map as a multi-line string.
        """
        sym = self.map_symbols
        size = 2 * GRID_DIM + 1
        canvas = [[sym["empty"]] * size for _ in range(size)]
        n = GRID_DIM + 1

        for ix in range(n):
            for iy in range(n):
                row, col = self._canvas_pos((ix * CELL_SIZE, iy * CELL_SIZE))
                canvas[row][col] = sym["intersection"]
                if ix < GRID_DIM:
                    canvas[row][col + 1] = sym["street_h"]
                if iy < GRID_DIM:
                    canvas[row - 1][col] = sym["street_v"]

        if route:
            prev = None
            for point in route:
                row, col = self._canvas_pos(point)
                if prev is not None:
                    pr, pc = prev
                    mr, mc = (pr + row) // 2, (pc + col) // 2
                    canvas[mr][mc] = sym["route_h"] if pr == row else sym["route_v"]
                canvas[row][col] = sym["route"]
                prev = (row, col)

        for order in orders or []:
            if order.status == COMPLETED:
                continue
            row, col = self._canvas_pos(order.restaurant)
            canvas[row][col] = sym["restaurant"]
            row, col = self._canvas_pos(order.customer)
            canvas[row][col] = sym["customer"]

        counts: Dict[Point, int] = {}
        first_id: Dict[Point, int] = {}
        for rider in riders or []:
            pos = rider.position()
            counts[pos] = counts.get(pos, 0) + 1
            first_id.setdefault(pos, rider.rider_id)
        for pos, count in counts.items():
            row, col = self._canvas_pos(pos)
            canvas[row][col] = sym["shared"] if count > 1 else str(first_id[pos] % 10)

        lines: List[str] = []
        for r, cells in enumerate(canvas):
            if r % 2 == 0:
                iy = GRID_DIM - r // 2
                label = f"y={iy * CELL_SIZE:>3} "
            else:
                label = " " * 6
            lines.append(label + "".join(cells).rstrip())
        lines.append(" " * 6 + "x: 0 (left) ... 800 (right), grid lines every 100 units")
        lines.append(LEGEND)
        return "\n".join(lines)

    @staticmethod
    def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
        """Format rows as a left-aligned text table."""
        widths = [len(h) for h in headers]
        str_rows = [[str(cell) for cell in row] for row in rows]
        for row in str_rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        header_line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
        sep_line = "  ".join("-" * w for w in widths)
        body = ["  ".join(c.ljust(widths[i]) for i, c in enumerate(row)) for row in str_rows]
        return "\n".join([header_line, sep_line] + body)

    def render_status(self, system: Any) -> str:
        """Render the system snapshot: funds, tick, and every rider's status."""
        riders = system.riders
        lines = [
            f"Simulated tick : {system.current_tick}",
            f"System funds   : {system.funds}",
            (
                f"Riders         : {len(riders)} (max {system.max_riders}, "
                f"recruitment cost {system.recruitment_cost})"
            ),
        ]
        if riders:
            rows = []
            for rider in riders:
                order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
                rows.append([
                    rider.rider_id,
                    f"({rider.x}, {rider.y})",
                    rider.speed,
                    STATE_NAMES.get(rider.state, "unknown"),
                    len(rider.orders),
                    order_ids,
                ])
            lines.append(self._table(
                ["ID", "Position", "Speed", "Status", "Orders", "Order IDs"], rows
            ))
        else:
            lines.append("No riders are currently in service.")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Render a table of all orders with timing and assignment data."""
        rows = []
        for order in orders:
            rows.append([
                order.id,
                order.start_time,
                f"({order.restaurant_x}, {order.restaurant_y})",
                f"({order.customer_x}, {order.customer_y})",
                f"{order.distance:.1f}",
                "-" if order.completion_time is None else order.time_taken,
                order.status,
                "-" if order.rider_id is None else order.rider_id,
            ])
        if not rows:
            return "No orders have been placed yet."
        return self._table(
            ["ID", "Start", "Restaurant", "Customer", "Distance", "Time", "Status", "Rider"],
            rows,
        )

    def render_rider_logs(self, riders: Iterable[Any]) -> str:
        """Render every recorded status change for each rider."""
        blocks: List[str] = []
        for rider in riders:
            header = f"Rider {rider.rider_id} (speed {rider.speed}) status log:"
            if not rider.log:
                blocks.append(header + "\n  (no records)")
                continue
            rows = [
                [
                    entry["tick"],
                    f"({entry['x']}, {entry['y']})",
                    STATE_NAMES.get(entry["state"], "unknown"),
                    "-" if entry["order_id"] is None else entry["order_id"],
                    entry["event"],
                ]
                for entry in rider.log
            ]
            table = self._table(["Tick", "Position", "State", "Order", "Event"], rows)
            blocks.append(header + "\n" + table)
        if not blocks:
            return "No riders are currently in service."
        return "\n\n".join(blocks)

    def render_route_summary(self, result: Dict[str, Any]) -> str:
        """Render the summary shown after an order is accepted."""
        return "\n".join([
            f"Order #{result['order_id']} accepted.",
            f"  Restaurant (grid): {result['restaurant']}   "
            f"Customer (grid): {result['customer']}",
            f"  New rider recruited: {'yes' if result['new_rider'] else 'no'}",
            f"  Assigned rider: {result['rider_id']}   speed: {result['speed']} units/tick",
            f"  Route distance: {result['distance']:.0f} units   "
            f"estimated time: {result['estimated_ticks']} tick(s)",
            "  Route drawn below ('*' stops, '=' and ':' street segments).",
        ])
