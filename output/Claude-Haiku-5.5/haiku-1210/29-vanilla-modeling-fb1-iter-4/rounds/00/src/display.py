"""Status displays and ASCII map visualization."""

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

STATE_LABELS = {0: "idle", 1: "picking up", 2: "delivering"}


class DisplayManager:
    """Renders status reports, order tables, rider logs and the ASCII map.

    The map is a 17x17 character canvas where each character covers 50x50
    units. Street grid lines (x or y divisible by 100) are drawn as '#', cell
    interiors as '.', restaurants as 'S', customers as 'C', riders as 'R' and
    route points as '*'.
    """

    CANVAS_SIZE = 17
    SCALE = 50

    def __init__(self) -> None:
        """Create the display manager with the default symbol mapping."""
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }

    def _index(self, value: int) -> int:
        """Map a coordinate to a canvas index."""
        return min(max(int(value) // self.SCALE, 0), self.CANVAS_SIZE - 1)

    def render_map(
        self,
        riders: Iterable[Any] = (),
        orders: Iterable[Any] = (),
        route: Optional[Sequence[Tuple[int, int]]] = None,
    ) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders to display (completed orders are skipped).
            route: Optional list of points to draw as a connected line.

        Returns:
            The multi-line map string.
        """
        sym = self.map_symbols
        size = self.CANVAS_SIZE
        canvas = [
            [
                sym["street"] if (row % 2 == 0 or col % 2 == 0) else sym["empty"]
                for col in range(size)
            ]
            for row in range(size)
        ]
        for x, y in route or ():
            canvas[self._index(y)][self._index(x)] = sym["route"]
        for order in orders:
            if order.status == "completed":
                continue
            canvas[self._index(order.restaurant_y)][self._index(order.restaurant_x)] = sym[
                "restaurant"
            ]
            canvas[self._index(order.customer_y)][self._index(order.customer_x)] = sym[
                "customer"
            ]
        for rider in riders:
            canvas[self._index(rider.y)][self._index(rider.x)] = sym["rider"]

        lines = [
            "Map (rows = y, 1 char = 50 units; street lines every 2 chars):"
        ]
        for row_index, row in enumerate(canvas):
            lines.append(f"{row_index * self.SCALE:>4} " + "".join(row))
        lines.append(
            "Legend: R=rider S=restaurant C=customer #=street .=empty *=route"
        )
        return "\n".join(lines)

    def render_status(
        self,
        funds: int,
        current_time: int,
        riders: Sequence[Any],
        pending_count: int,
    ) -> str:
        """Render a snapshot of funds, riders and their states.

        Args:
            funds: Current fund balance.
            current_time: Simulated tick.
            riders: All riders.
            pending_count: Number of orders waiting for assignment.

        Returns:
            The status report string.
        """
        lines = [
            f"Tick: {current_time}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {STATE_LABELS.get(rider.state, 'unknown')}, "
                f"orders {len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of all orders with timing and assignment details.

        Args:
            orders: Orders to display.

        Returns:
            The table string.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>10}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{str((o.restaurant_x, o.restaurant_y)):>12} "
                f"{str((o.customer_x, o.customer_y)):>12} "
                f"{o.distance:>9.1f} {str(taken):>6} {str(rider):>6} {o.status:>10}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence[Any]) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs should be displayed.

        Returns:
            The log report string.
        """
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} ({len(rider.log)} records):")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:>4}  {entry['event']:<20} "
                    f"order={order:<4} pos=({entry['x']}, {entry['y']}) "
                    f"state={STATE_LABELS.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
