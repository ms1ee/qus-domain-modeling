"""Display helpers: ASCII map rendering and formatted text reports.

Map canvas: the 800x800 map is drawn on a 17x17 character canvas where each
character covers 50 map units. Even canvas rows/columns are street lines (multiples
of 100), odd ones are cell interiors (cell centres at 50, 150, ...).
"""

import config
from order_model import ORDER_COMPLETED
from rider import STATE_NAMES

CANVAS_STEP = 50


class DisplayManager:
    """Builds ASCII maps and text reports for the command line."""

    @staticmethod
    def rider_symbol(rider_id):
        """Return the map letter used for a rider (A-Z, cycling)."""
        return chr(ord("A") + (int(rider_id) - 1) % 26)

    @staticmethod
    def _to_canvas(point):
        """Convert a map point to canvas ``(row, col)`` indices."""
        x = min(max(point[0], 0), config.MAP_SIZE)
        y = min(max(point[1], 0), config.MAP_SIZE)
        return y // CANVAS_STEP, x // CANVAS_STEP

    def build_canvas(self, riders=None, orders=None, route=None):
        """Build the character canvas for the map.

        Args:
            riders (list | None): Riders to mark with their letters.
            orders (list | None): Active orders whose restaurant (R) and customer (C)
                locations are marked.
            route (list | None): Route points drawn with '*'.

        Returns:
            list: 2-D list of single-character strings.
        """
        size = 2 * config.GRID_CELLS + 1
        canvas = []
        for row in range(size):
            line = []
            for col in range(size):
                if row % 2 == 0 and col % 2 == 0:
                    ch = "+"
                elif row % 2 == 0:
                    ch = "-"
                elif col % 2 == 0:
                    ch = "|"
                else:
                    ch = " "
                line.append(ch)
            canvas.append(line)

        for point in route or []:
            row, col = self._to_canvas(point)
            canvas[row][col] = "*"

        for order in orders or []:
            if order.status == ORDER_COMPLETED:
                continue
            row, col = self._to_canvas(order.res_pos)
            canvas[row][col] = "R"
            row, col = self._to_canvas(order.cus_pos)
            canvas[row][col] = "C"

        for rider in riders or []:
            row, col = self._to_canvas(rider.position)
            canvas[row][col] = self.rider_symbol(rider.rider_id)
        return canvas

    def render_map(self, riders=None, orders=None, route=None):
        """Render the map as a multi-line string with axis labels and legend.

        Args:
            riders (list | None): Riders to display.
            orders (list | None): Active orders to display.
            route (list | None): Optional route to highlight.

        Returns:
            str: The rendered map.
        """
        canvas = self.build_canvas(riders=riders, orders=orders, route=route)
        size = len(canvas)
        lines = ["Map: x runs left to right, y top to bottom (1 char = 50 units)"]
        header = " " * 5 + "".join(f"{col * CANVAS_STEP:<4}" for col in range(0, size, 2))
        lines.append(header.rstrip())
        for row, cells in enumerate(canvas):
            label = f"{row * CANVAS_STEP:>4} " if row % 2 == 0 else " " * 5
            lines.append((label + " ".join(cells)).rstrip())
        lines.append("Legend: + intersection, - / | street, R restaurant, C customer, "
                     "A-Z riders, * route")
        return "\n".join(lines)

    @staticmethod
    def format_status(funds, time, riders):
        """Return a snapshot of funds, time and every rider.

        Args:
            funds (int): Current system funds.
            time (int): Current simulated tick.
            riders (list): Riders to describe.

        Returns:
            str: Multi-line status report.
        """
        lines = [
            f"Time: {time} ticks",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders) or "none"
            flag = " | waiting" if rider.special_case else ""
            lines.append(
                f"  Rider {rider.rider_id:>2} | pos ({rider.x:>3},{rider.y:>3}) | "
                f"{STATE_NAMES.get(rider.state, 'unknown'):<10} | "
                f"orders: {len(rider.orders)} [{order_ids}] | "
                f"speed {rider.speed}{flag}")
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders):
        """Return a table of all orders with timing and distance data.

        Args:
            orders (list): Orders to display.

        Returns:
            str: Formatted table.
        """
        if not orders:
            return "No orders recorded."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Taken':>6} {'Rider':>6} {'Status':<11} {'Eff':>6}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            eff = order.efficiency if order.efficiency is not None else "-"
            restaurant = f"({order.res_pos[0]},{order.res_pos[1]})"
            customer = f"({order.cus_pos[0]},{order.cus_pos[1]})"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>6} {taken!s:>6} {rider!s:>6} "
                f"{order.status:<11} {eff!s:>6}")
        return "\n".join(lines)

    @staticmethod
    def format_rider_log(riders):
        """Return every recorded status change for all riders.

        Args:
            riders (list): Riders whose logs are displayed.

        Returns:
            str: Chronological event listing per rider.
        """
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] else "-"
                lines.append(
                    f"  t={entry['time']:>5} | {entry['event']:<22} | {order:<12} | "
                    f"pos ({entry['x']:>3},{entry['y']:>3}) | "
                    f"{STATE_NAMES.get(entry['state'], 'unknown')}")
        return "\n".join(lines)

    @staticmethod
    def format_help():
        """Return the help text listing all commands and shortcuts."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  (s)   Create an order: restaurant then customer (0-800).",
            "  status               (st)  Show funds, riders, states and order lists.",
            "  orders               (o)   Show all orders with distance and timing.",
            "  riders               (r)   Show every rider status change log.",
            "  map                  (m)   Show the ASCII map with riders and orders.",
            "  tick [n]             (t)   Advance the simulation by n ticks (default 1).",
            "  save [file]                Save the state as JSON (default state.json).",
            "  help                 (h)   Show this help.",
            "  quit                 (q)   Exit (also: exit).",
            "Shortcuts: '!!' repeats the last command; use Up/Down arrows for history",
            "when readline is available.",
        ])
