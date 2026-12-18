"""Display and visualization for the food delivery dispatch simulator.

The ASCII map shows the 800x800 unit city as a 17x17 grid of points spaced
50 units apart. Streets run through cell centers (x % 100 == 50 or
y % 100 == 50). Symbols:
    'R' rider, 'S' restaurant, 'C' customer, '#' street, '.' empty, '*' route.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from order_model import Order
from rider import STATE_NAMES, Rider

GRID_STEP = 50
MAP_SIZE = 800
CELL_SIZE = 100
CELL_OFFSET = 50


class DisplayManager:
    """Renders status text, order and rider logs, and the ASCII map."""

    def __init__(self, map_size: int = MAP_SIZE) -> None:
        """Create a display manager.

        Args:
            map_size: Size of the map in units.
        """
        self.map_size = map_size
        self.points = map_size // GRID_STEP + 1

    def _index(self, value: int) -> int:
        """Convert a unit coordinate to a map index, clamped to the grid."""
        idx = int(round(value / GRID_STEP))
        return max(0, min(idx, self.points - 1))

    def render_map(
        self,
        riders: Iterable[Rider],
        orders: Iterable[Order],
        route: Optional[Sequence[Tuple[int, int]]] = None,
    ) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to show as 'R'.
            orders: Orders whose restaurant ('S') and customer ('C') should be shown.
            route: Optional route points to draw as '*'.

        Returns:
            Multi-line string containing the map and a legend.
        """
        n = self.points
        canvas: List[List[str]] = []
        for row in range(n):
            line = []
            for col in range(n):
                x, y = col * GRID_STEP, row * GRID_STEP
                on_street = x % CELL_SIZE == CELL_OFFSET or y % CELL_SIZE == CELL_OFFSET
                line.append("#" if on_street else ".")
            canvas.append(line)

        if route:
            for x, y in route:
                canvas[self._index(y)][self._index(x)] = "*"
        for order in orders:
            if order.status == "completed":
                continue
            canvas[self._index(order.customer_y)][self._index(order.customer_x)] = "C"
            canvas[self._index(order.restaurant_y)][self._index(order.restaurant_x)] = "S"
        for rider in riders:
            canvas[self._index(rider.y)][self._index(rider.x)] = "R"

        lines = [f"{row * GRID_STEP:>4} " + " ".join(chars) for row, chars in enumerate(canvas)]
        lines.append("")
        lines.append("x: 0..800 (left to right), y: 0..800 (top to bottom); cells are 100 units.")
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty *=Route")
        return "\n".join(lines)

    def render_status(self, funds: int, sim_time: int, riders: Sequence[Rider], pending_count: int) -> str:
        """Render a snapshot of the system state.

        Args:
            funds: Current system funds.
            sim_time: Current simulated tick.
            riders: All riders.
            pending_count: Number of unassigned orders.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"System funds: {funds}",
            f"Simulated time: {sim_time}",
            f"Pending orders: {pending_count}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id}: location=({rider.x},{rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active_orders={rider.active_order_count()} order_ids={order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render details for all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line text, one line per order.
        """
        if not orders:
            return "No orders."
        lines = []
        for order in orders:
            time_taken = order.time_taken if order.completion_time is not None else "-"
            completed_at = order.completion_time if order.completion_time is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"Order #{order.id} | start={order.start_time} | "
                f"restaurant=({order.restaurant_x},{order.restaurant_y}) | "
                f"customer=({order.customer_x},{order.customer_y}) | "
                f"distance={order.distance:.0f} | status={order.status} | "
                f"rider={rider} | time_taken={time_taken} | completed_at={completed_at}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render every recorded status change for all riders, ordered by time.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line text of log entries.
        """
        entries = []
        for rider in riders:
            for entry in rider.log:
                entries.append((entry["time"], rider.rider_id, entry))
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda item: (item[0], item[1]))
        lines = []
        for time, rider_id, entry in entries:
            order_id = entry["order_id"] if entry["order_id"] is not None else "-"
            lines.append(
                f"t={time:>5} Rider #{rider_id} event={entry['event']} "
                f"order={order_id} location=({entry['x']},{entry['y']}) "
                f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
            )
        return "\n".join(lines)
