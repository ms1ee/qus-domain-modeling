"""Status display and ASCII map visualisation."""

from typing import Any, Iterable, List, Optional, Sequence, Tuple

from rider import Rider

Point = Tuple[int, int]


class DisplayManager:
    """Formats the simulator state for the command line.

    The map is a 17x17 character canvas: each character represents 50
    units, so intersections (restaurants, customers and street crossings)
    sit on even rows and columns, and streets are drawn as '#'.
    """

    CANVAS_SIZE = 17
    STEP = 50

    def _index(self, value: int) -> int:
        """Convert a coordinate into a canvas index."""
        return max(0, min(self.CANVAS_SIZE - 1, int(value) // self.STEP))

    def render_map(self,
                   riders: Optional[Iterable[Rider]] = None,
                   orders: Optional[Iterable[Any]] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '.' empty point,
        '#' street, '*' route of the assigned rider.

        Args:
            riders: Riders to draw.
            orders: Active orders whose restaurant and customer to draw.
            route: Optional list of points to highlight as a route.

        Returns:
            The map as a multi-line string.
        """
        size = self.CANVAS_SIZE
        canvas: List[List[str]] = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    line.append('.')
                elif row % 2 == 0 or col % 2 == 0:
                    line.append('#')
                else:
                    line.append('.')
            canvas.append(line)

        for x, y in route or []:
            canvas[self._index(y)][self._index(x)] = '*'

        for order in orders or []:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[self._index(ry)][self._index(rx)] = 'S'
            canvas[self._index(cy)][self._index(cx)] = 'C'

        for rider in riders or []:
            canvas[self._index(rider.y)][self._index(rider.x)] = 'R'

        lines = []
        for row in range(size):
            label = f"{row * self.STEP:>4} " if row % 2 == 0 else "     "
            lines.append(label + ' '.join(canvas[row]))
        lines.append("Legend: R rider, S restaurant, C customer, "
                     ". empty, # street, * route")
        lines.append("Each character = 50 units; grid nodes every 100 units.")
        return "\n".join(lines)

    def format_status(self, funds: int, tick: int,
                      riders: Sequence[Rider]) -> str:
        """Return a snapshot of funds, riders and their orders."""
        lines = [
            f"System funds : {funds}",
            f"Current tick : {tick}",
            f"Riders       : {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders on duty)")
        for rider in riders:
            active = rider.active_orders()
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y})"
                f" | status: {rider.state_name}"
                f" | assigned orders: {len(rider.orders)}"
                f" (active: {len(active)})")
            if rider.orders:
                entries = ", ".join(
                    f"#{order.id}({order.status})" for order in rider.orders)
                lines.append(f"      order list: {entries}")
            else:
                lines.append("      order list: none")
        return "\n".join(lines)

    def format_orders(self, orders: Sequence[Any]) -> str:
        """Return a table with the details of every order."""
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            taken = order.time_taken
            taken_text = "-" if taken is None else f"{taken} tick(s)"
            rider_text = (f"rider #{order.rider_id}"
                          if order.rider_id is not None else "unassigned")
            lines.append(
                f"#{order.id} | start tick {order.created_time} | "
                f"restaurant {order.res_pos} | customer {order.cus_pos} | "
                f"distance {order.distance} | time taken {taken_text} | "
                f"{rider_text} | status {order.status}")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence[Rider]) -> str:
        """Return every recorded status change for all riders."""
        if not riders:
            return "No riders have been recruited."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (entry["order_id"]
                              if entry["order_id"] is not None else "-")
                state = Rider.STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  [tick {entry['time']:>5}] {entry['event']:<22}"
                    f" order={order_text} at ({entry['x']}, {entry['y']})"
                    f" state={state}")
        return "\n".join(lines)

    def format_help(self) -> str:
        """Return the command reference text."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  create an order (restaurant, customer)",
            "  status               funds, riders and their order lists",
            "  orders               details of every order",
            "  riders               status-change log of every rider",
            "  map                  ASCII map of riders and orders",
            "  tick [n]             advance the simulation by n ticks",
            "  history              list previously entered commands",
            "  help                 show this message",
            "  quit / exit          save state and leave the program",
            "Shortcuts: s, st, o, r, m, t, h, ?, q; '!!' repeats the last",
            "command and '!n' repeats command number n from history.",
        ])
