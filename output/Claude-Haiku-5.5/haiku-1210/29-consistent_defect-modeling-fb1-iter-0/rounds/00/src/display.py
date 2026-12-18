"""Status text and ASCII map rendering."""

from typing import Iterable, Optional

from config import param
from path_planner import Route
from rider import STATE_NAMES, Rider


class DisplayManager:
    """Formats status reports and renders the ASCII map.

    The map uses a 17x17 character canvas (a 16x16 cell grid with one point
    every 50 units). Symbols: 'R' rider, 'S' restaurant, 'C' customer,
    '.' empty, '#' street, '*' planned route.
    """

    RIDER = "R"
    RESTAURANT = "S"
    CUSTOMER = "C"
    EMPTY = "."
    STREET = "#"
    ROUTE = "*"

    def __init__(self) -> None:
        """Configure the canvas from the map parameters."""
        self.map_size = int(param("map_size"))
        self.cell_size = int(param("cell_size"))
        self.step = self.cell_size // 2
        self.map_display_size = self.map_size // self.step + 1

    def _index(self, value: int) -> int:
        """Convert a coordinate to a canvas index."""
        return min(max(int(value) // self.step, 0), self.map_display_size - 1)

    def _blank_canvas(self):
        """Return the base canvas with streets and empty cells."""
        size = self.map_display_size
        canvas = []
        for row in range(size):
            y = row * self.step
            line = []
            for col in range(size):
                x = col * self.step
                on_street = x % self.cell_size == 0 or y % self.cell_size == 0
                line.append(self.STREET if on_street else self.EMPTY)
            canvas.append(line)
        return canvas

    def render_map(
        self,
        riders: Iterable[Rider],
        orders: Iterable = (),
        route: Optional[Route] = None,
    ) -> str:
        """Render the map with riders, orders and an optional route.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant and customer points are shown.
            route: Optional route drawn with '*' characters.

        Returns:
            The multi-line map string.
        """
        canvas = self._blank_canvas()
        if route is not None:
            for x, y in route.waypoints:
                canvas[self._index(y)][self._index(x)] = self.ROUTE
        for order in orders:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[self._index(ry)][self._index(rx)] = self.RESTAURANT
            canvas[self._index(cy)][self._index(cx)] = self.CUSTOMER
        for rider in riders:
            canvas[self._index(rider.y)][self._index(rider.x)] = self.RIDER

        lines = [" ".join(row) for row in canvas]
        lines.append(
            "Legend: R=rider S=restaurant C=customer .=empty "
            "#=street *=route"
        )
        return "\n".join(lines)

    def format_status(self, system) -> str:
        """Return a snapshot of funds and all riders.

        Args:
            system: The ``SystemManager`` instance.

        Returns:
            The formatted status text.
        """
        lines = [
            f"System funds: {system.funds}",
            f"Simulation tick: {system.tick_count}",
            f"Riders: {len(system.riders)}",
        ]
        for rider in system.riders:
            active = rider.active_orders()
            ids = ", ".join(str(o.id) for o in active) or "none"
            lines.append(
                f"  Rider {rider.rider_id:>3} | location ({rider.x}, {rider.y})"
                f" | {STATE_NAMES[rider.state]:<10}"
                f" | active orders: {len(active)} [{ids}]"
            )
        return "\n".join(lines)

    def format_orders(self, order_manager) -> str:
        """Return a table of all orders.

        Args:
            order_manager: The ``OrderManager`` instance.

        Returns:
            The formatted table.
        """
        orders = sorted(
            order_manager.completed_orders + order_manager.pending_orders,
            key=lambda o: o.id,
        )
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<10}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {str(o.res_pos):>12} "
                f"{str(o.cus_pos):>12} {o.distance:>9.1f} {str(taken):>6} "
                f"{str(rider):>6} {o.status:<10}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Iterable[Rider]) -> str:
        """Return the status-change history of every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            The formatted log text.
        """
        blocks = []
        for rider in riders:
            blocks.append(f"Rider {rider.rider_id} history:")
            if not rider.log:
                blocks.append("  (no events)")
            for entry in rider.log:
                order = (
                    f"order {entry['order_id']}"
                    if entry["order_id"] is not None
                    else "no order"
                )
                blocks.append(
                    f"  t={entry['tick']:<5} {entry['event']:<20} {order:<10}"
                    f" at ({entry['x']}, {entry['y']})"
                    f" state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(blocks) if blocks else "No riders yet."
