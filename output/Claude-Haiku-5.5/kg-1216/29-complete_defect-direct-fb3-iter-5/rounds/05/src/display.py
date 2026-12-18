"""Status displays and ASCII map visualisation."""

from typing import Iterable, List, Optional, Sequence, Tuple

from config import MAP_SIZE
from order_model import Order
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]

# Map resolution: one character per 50 units, so streets (multiples of 100)
# fall on even indices and cell centres (50, 150, ...) on odd indices.
MAP_STEP = 50
MAP_CHARS = MAP_SIZE // MAP_STEP + 1  # 17 characters per axis


class DisplayManager:
    """Renders the map, status snapshots, order tables, and rider logs.

    Symbols:
        'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty cell, '*' route line.
    """

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_STREET = "#"
    SYMBOL_EMPTY = "."
    SYMBOL_ROUTE = "*"

    @staticmethod
    def _index(value: int) -> int:
        """Convert a map coordinate to a character index."""
        return min(max(int(value), 0), MAP_SIZE) // MAP_STEP

    @staticmethod
    def _span(a: int, b: int) -> range:
        """Inclusive range from a to b in either direction."""
        return range(a, b + 1) if b >= a else range(a, b - 1, -1)

    def _route_cells(self, a: Point, b: Point) -> List[Tuple[int, int]]:
        """Character cells of an L-shaped line from a to b (horizontal first).

        Returns:
            List of (column, row) indices.
        """
        ax, ay = self._index(a[0]), self._index(a[1])
        bx, by = self._index(b[0]), self._index(b[1])
        cells = [(c, ay) for c in self._span(ax, bx)]
        cells += [(bx, r) for r in self._span(ay, by)]
        return cells

    def render_map(
        self,
        riders: Iterable[Rider] = (),
        orders: Iterable[Order] = (),
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 grid map as ASCII art.

        Args:
            riders: Riders to draw as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') are drawn.
            route: Optional ordered positions; consecutive points are joined
                with '*' line segments.

        Returns:
            Multi-line string containing the map and a legend.
        """
        canvas = [
            [
                self.SYMBOL_STREET if (row % 2 == 0 or col % 2 == 0) else self.SYMBOL_EMPTY
                for col in range(MAP_CHARS)
            ]
            for row in range(MAP_CHARS)
        ]

        if route:
            for a, b in zip(route, route[1:]):
                for col, row in self._route_cells(a, b):
                    if canvas[row][col] in (self.SYMBOL_STREET, self.SYMBOL_EMPTY):
                        canvas[row][col] = self.SYMBOL_ROUTE

        for order in orders:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[self._index(ry)][self._index(rx)] = self.SYMBOL_RESTAURANT
            canvas[self._index(cy)][self._index(cx)] = self.SYMBOL_CUSTOMER

        for rider in riders:
            canvas[self._index(rider.y)][self._index(rider.x)] = self.SYMBOL_RIDER

        lines = ["     x: 0 .. 800 (left to right), y: 0 .. 800 (top to bottom)"]
        for row_index, row in enumerate(canvas):
            label = f"{row_index * MAP_STEP:>4} "
            lines.append(label + " ".join(row))
        lines.append(
            "Legend: R=rider S=restaurant C=customer #=street "
            ".=empty *=route  (grid cell = 100 units, centres at 50,150,...)"
        )
        return "\n".join(lines)

    def render_status(self, funds: int, tick: int, riders: Sequence[Rider]) -> str:
        """Render a snapshot of funds, riders, and their orders.

        Args:
            funds: Current fund balance.
            tick: Current simulated time.
            riders: All riders.

        Returns:
            Formatted status text.
        """
        lines = [
            f"Simulated tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            if rider.orders:
                order_text = ", ".join(
                    f"#{o.id} ({o.status})" for o in rider.orders
                )
            else:
                order_text = "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x},{rider.y}) "
                f"state={STATE_NAMES[rider.state]} speed={rider.speed} "
                f"orders=[{order_text}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Formatted table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':<12}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.raw_res):>12} {str(order.raw_cus):>12} "
                f"{order.distance:>6} {time_text:>6} {rider_text:>6} "
                f"{order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider], limit: int = 100) -> str:
        """Render the chronological status-change log for all riders.

        Args:
            riders: Riders whose logs are merged.
            limit: Maximum number of most recent entries shown.

        Returns:
            Formatted log text.
        """
        entries = []
        for rider in riders:
            for entry in rider.log:
                entries.append((entry["time"], rider.rider_id, entry))
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda item: (item[0], item[1]))
        shown = entries[-limit:]
        lines = []
        for time, rider_id, entry in shown:
            order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
            lines.append(
                f"t={time:>5} rider #{rider_id:<3} {entry['event']:<22} "
                f"order={order_text:<5} at ({entry['x']},{entry['y']}) "
                f"state={entry['state_name']}"
            )
        return "\n".join(lines)

    def render_route_summary(self, order: Order, rider: Rider, ticks: int) -> str:
        """Render a summary of a completed or in-progress delivery.

        Args:
            order: The order processed.
            rider: The rider that served it.
            ticks: Ticks simulated while waiting for delivery.

        Returns:
            Formatted summary text.
        """
        if order.status == "completed":
            outcome = (
                f"Delivered in {order.time_taken} tick(s); "
                f"efficiency {order.efficiency} distance units/tick."
            )
        else:
            outcome = f"Order still in progress after {ticks} tick(s)."
        return (
            f"Route for order #{order.id} by rider #{rider.rider_id} "
            f"(speed {rider.speed} units/tick, {ticks} tick(s) simulated).\n"
            f"Route distance: {order.distance} units. {outcome}"
        )

    @staticmethod
    def render_help() -> str:
        """Return the command help text."""
        return (
            "Commands:\n"
            "  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800)\n"
            "                       and dispatch it; shows the route map.\n"
            "  status (s)           Funds, tick, riders and their orders\n"
            "  orders (o)           All orders with time, distance and rider\n"
            "  riders (r)           Rider status-change log\n"
            "  map (m)              Current map with riders and active orders\n"
            "  tick [n] (t)         Advance the simulation by n ticks (default 1)\n"
            "  history              Show command history\n"
            "  !!  /  !n            Repeat the last command / the n-th history entry\n"
            "  help (h)             Show this help\n"
            "  quit (q) / exit      Save state (if enabled) and exit"
        )
