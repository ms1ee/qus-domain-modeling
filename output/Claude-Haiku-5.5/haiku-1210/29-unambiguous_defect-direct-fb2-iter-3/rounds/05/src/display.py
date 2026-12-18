"""Status text formatting and ASCII map rendering."""

import config
import globalvar
from path_planner import PathPlanner
from rider import STATE_NAMES

SYMBOLS = {
    "location": "o",
    "restaurant": "M",
    "customer": "C",
    "road_h": "-",
    "road_v": "|",
    "empty": " ",
    "route": "*",
}


class DisplayManager:
    """Renders the command-line map and formatted status tables.

    The map is drawn at 50-unit resolution (17x17 characters for 800x800).
    Nodes at multiples of 100 are locations; grid lines are streets.
    """

    def __init__(self):
        """Create the display manager."""
        self.resolution = config.DISPLAY_RESOLUTION
        self.size = config.MAP_SIZE // self.resolution + 1

    @staticmethod
    def rider_symbol(rider_id):
        """Return the single-character map symbol for a rider (last digit of its id)."""
        return str(rider_id % 10)

    def _cell(self, point):
        """Convert a map point to canvas (row, col), clamped to the canvas."""
        row = round(point[1] / self.resolution)
        col = round(point[0] / self.resolution)
        row = max(0, min(self.size - 1, row))
        col = max(0, min(self.size - 1, col))
        return row, col

    def render_map(self, route=None):
        """Render the map with streets, locations, active orders, route and riders.

        Args:
            route: Optional list of corner points to draw as a connected line.

        Returns:
            Multi-line string containing the map and a y-axis label column.
        """
        size = self.size
        canvas = [[SYMBOLS["empty"]] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                x = col * self.resolution
                y = row * self.resolution
                on_h = y % config.CELL_SIZE == 0
                on_v = x % config.CELL_SIZE == 0
                if on_h and on_v:
                    char = SYMBOLS["location"]
                elif on_h:
                    char = SYMBOLS["road_h"]
                elif on_v:
                    char = SYMBOLS["road_v"]
                else:
                    char = SYMBOLS["empty"]
                canvas[row][col] = char

        if route:
            for a, b in zip(route, route[1:]):
                for point in PathPlanner.sample_segment(a, b):
                    row, col = self._cell(point)
                    canvas[row][col] = SYMBOLS["route"]

        for order in globalvar.get_value("orders", []) or []:
            if order.status == "completed":
                continue
            row, col = self._cell(order.res_pos)
            canvas[row][col] = SYMBOLS["restaurant"]
            row, col = self._cell(order.cus_pos)
            canvas[row][col] = SYMBOLS["customer"]

        for rider in globalvar.get_value("riders", []) or []:
            row, col = self._cell(rider.position)
            canvas[row][col] = self.rider_symbol(rider.rider_id)

        lines = ["Map (x: 0 -> 800 left to right, y: 0 -> 800 top to bottom)"]
        for row in range(size):
            y = row * self.resolution
            label = f"{y:>4} " if y % config.CELL_SIZE == 0 else "     "
            lines.append(label + "".join(canvas[row]))
        lines.append(self.legend())
        return "\n".join(lines)

    @staticmethod
    def legend():
        """Return the map symbol legend."""
        return ("Legend: o=location  M=restaurant  C=customer  -=horizontal street  "
                "|=vertical street  *=route  1-9,0=riders (last digit of id)")

    @staticmethod
    def format_status(funds, riders, tick):
        """Return a snapshot of funds, tick and every rider.

        Args:
            funds: Current system funds.
            riders: List of Rider objects.
            tick: Current simulated tick.

        Returns:
            Multi-line status string.
        """
        lines = [f"Tick: {tick}", f"System funds: {funds}", f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"state={STATE_NAMES.get(rider.state, 'unknown')} "
                f"speed={rider.speed} orders={len(rider.orders)} order_ids={order_ids}")
        return "\n".join(lines)

    @staticmethod
    def format_orders(orders):
        """Return a table of order details.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string table.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Eff':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for order in orders:
            rider = str(order.rider_id) if order.rider_id is not None else "-"
            start = str(order.start_tick) if order.start_tick is not None else "-"
            time_taken = str(order.time_taken) if order.time_taken is not None else "-"
            eff = order.efficiency()
            eff_text = f"{eff:.2f}" if eff is not None else "-"
            lines.append(
                f"{order.id:>4} {start:>6} {str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9} {time_taken:>6} {rider:>6} {eff_text:>6} {order.status:<12}")
        return "\n".join(lines)

    @staticmethod
    def format_rider_logs(riders):
        """Return every recorded status change for all riders, in time order.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line string.
        """
        entries = []
        for rider in riders:
            for entry in rider.log:
                entries.append(entry)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["tick"], e["rider_id"]))
        lines = []
        for entry in entries:
            order_text = f"order={entry['order_id']}" if entry["order_id"] is not None else "order=-"
            lines.append(
                f"[tick {entry['tick']:>4}] Rider {entry['rider_id']:>2} "
                f"event={entry['event']:<20} {order_text:<12} "
                f"at=({entry['x']}, {entry['y']}) "
                f"state={STATE_NAMES.get(entry['state'], 'unknown')}")
        return "\n".join(lines)
