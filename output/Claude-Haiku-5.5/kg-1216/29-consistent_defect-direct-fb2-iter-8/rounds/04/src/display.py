"""Status display and ASCII map rendering.

The ASCII map shows the 800x800 area at 50-unit resolution, i.e. a 17x17
character grid (coordinates 0, 50, ..., 800). Street lines are drawn with
'#', blocks with '.', restaurants 'S', customers 'C', riders 'R' and planned
routes with '*'.
"""

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from rider import Rider

Point = Tuple[int, int]


class DisplayManager:
    """Renders status tables, order/rider logs and the command-line map."""

    STEP = 50
    MAP_CELLS = 17  # 0..800 in steps of 50

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_EMPTY = "."
    SYMBOL_STREET = "#"
    SYMBOL_ROUTE = "*"

    @classmethod
    def to_cell(cls, value: float) -> int:
        """Convert a coordinate to a map column/row index."""
        index = int(round(value / cls.STEP))
        return max(0, min(cls.MAP_CELLS - 1, index))

    @classmethod
    def _segment_cells(cls, a: Point, b: Point) -> List[Tuple[int, int]]:
        """Return (col, row) cells of an L-shaped route between two points."""
        ca, ra = cls.to_cell(a[0]), cls.to_cell(a[1])
        cb, rb = cls.to_cell(b[0]), cls.to_cell(b[1])
        cells: List[Tuple[int, int]] = []
        step = 1 if cb >= ca else -1
        col = ca
        while True:
            cells.append((col, ra))
            if col == cb:
                break
            col += step
        step = 1 if rb >= ra else -1
        row = ra
        while row != rb:
            row += step
            cells.append((cb, row))
        return cells

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[Order] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to mark with 'R'.
            orders: Unfinished orders whose restaurant ('S') and customer ('C')
                locations should be marked.
            route: Optional sequence of points forming a connected route, drawn
                with '*'. The first point is typically the rider position.

        Returns:
            The map as a multi-line string.
        """
        n = self.MAP_CELLS
        grid = [
            [
                self.SYMBOL_STREET
                if (c * self.STEP) % 100 == 0 or (r * self.STEP) % 100 == 0
                else self.SYMBOL_EMPTY
                for c in range(n)
            ]
            for r in range(n)
        ]
        if route and len(route) > 1:
            for a, b in zip(route, route[1:]):
                for col, row in self._segment_cells(a, b):
                    if grid[row][col] in (self.SYMBOL_STREET, self.SYMBOL_EMPTY):
                        grid[row][col] = self.SYMBOL_ROUTE
        for order in orders:
            if order.status == Order.STATUS_COMPLETED:
                continue
            rc, rr = self.to_cell(order.res_pos[0]), self.to_cell(order.res_pos[1])
            cc, cr = self.to_cell(order.cus_pos[0]), self.to_cell(order.cus_pos[1])
            grid[rr][rc] = self.SYMBOL_RESTAURANT
            grid[cr][cc] = self.SYMBOL_CUSTOMER
        for rider in riders:
            grid[self.to_cell(rider.y)][self.to_cell(rider.x)] = self.SYMBOL_RIDER

        lines = []
        header = "      " + "".join(
            f"{(c * self.STEP) // 100 if (c * self.STEP) % 100 == 0 else ' '} "
            for c in range(n)
        )
        lines.append(header.rstrip())
        for r in range(n):
            label = f"{r * self.STEP:>4} " if (r * self.STEP) % 100 == 0 else "     "
            lines.append(label + " ".join(grid[r]))
        lines.append(
            "Legend: R=rider S=restaurant C=customer #=street .=empty *=route "
            "(column/row labels in hundreds)"
        )
        return "\n".join(lines)

    def render_status(self, funds: int, riders: Sequence[Rider], unfinished: int) -> str:
        """Render the system status snapshot."""
        lines = [
            f"System funds: {funds}",
            f"Riders: {len(riders)}    Unfinished orders: {unfinished}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            order_text = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders
            ) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={Rider.STATE_NAMES[rider.state]} "
                f"active orders={rider.load} "
                f"orders=[{order_text}]"
            )
        return "\n".join(lines)

    def render_riders(self, riders: Sequence[Rider]) -> str:
        """Render detailed rider information."""
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(
                f"Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"speed={rider.speed} state={Rider.STATE_NAMES[rider.state]} "
                f"special_case={rider.special_case} "
                f"assigned orders={len(rider.orders)} active={rider.load}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table of all orders."""
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Taken':>6} {'Eff':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            eff = "-" if o.efficiency is None else f"{o.efficiency:.3f}"
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} {str(o.cus_pos):>12} "
                f"{o.distance:>6} {taken:>6} {eff:>6} {rider:>6} {o.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render every recorded status change for all riders."""
        lines = []
        for rider in riders:
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"[t={entry['time']:>4}] Rider #{rider.rider_id:<3} "
                    f"{entry['event']:<20} order={order_text:<6} "
                    f"at ({entry['x']}, {entry['y']}) state={entry['state']}"
                )
        return "\n".join(lines) if lines else "No rider events recorded."

    def render_route_summary(self, rider: Rider, order: Order,
                             waypoints: Sequence[Point]) -> str:
        """Describe the planned route for an order: speed, distance and time."""
        points = [rider.position] + list(waypoints)
        total = 0
        for a, b in zip(points, points[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        ticks = math.ceil(total / rider.speed) if rider.speed else 0
        return (
            f"Route for rider #{rider.rider_id}: speed={rider.speed} units/tick, "
            f"route length={total} units, estimated time={ticks} tick(s)\n"
            f"  rider ({rider.x}, {rider.y}) -> restaurant {order.res_pos} "
            f"-> customer {order.cus_pos}"
        )

    def render_help(self) -> str:
        """Return the command help text."""
        return "\n".join(
            [
                "Commands:",
                "  start [rx ry cx cy]  Create an order (restaurant + customer coordinates 0-1000)",
                "  status (st)          System funds, riders and their orders",
                "  orders (o)           Details of all orders",
                "  riders (r)           Event log of all riders",
                "  map (m)              ASCII map of riders and orders",
                "  tick [n] (t)         Advance the simulation by n ticks (default 1)",
                "  save [path] (sv)     Save state to a JSON file",
                "  history (hi)         Show command history",
                "  help (h, ?)          Show this help",
                "  quit / exit (q, x)   Exit the program",
            ]
        )
