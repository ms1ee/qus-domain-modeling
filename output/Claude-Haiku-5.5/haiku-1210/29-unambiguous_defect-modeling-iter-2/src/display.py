"""Status text rendering and ASCII map visualization."""

from config import CELL_SIZE, GRID_DIMENSION, MAP_SIZE
from rider import STATE_NAMES


class DisplayManager:
    """Renders the map, rider status, orders and rider logs as text."""

    def __init__(self):
        """Create the display with its symbol mapping."""
        self.symbol_map = {
            "empty": " ",
            "street_h": "-",
            "street_v": "|",
            "intersection": "+",
            "restaurant": "R",
            "customer": "C",
            "rider": "@",
            "route": "*",
        }
        self.size = GRID_DIMENSION * 2 + 1
        self._half_cell = CELL_SIZE // 2

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    def _cell(self, value):
        """Convert a map coordinate to a canvas index."""
        index = int(value) // self._half_cell
        return max(0, min(index, self.size - 1))

    def _segment_points(self, start, end):
        """Return sample points every half cell along an axis-aligned segment."""
        x1, y1 = start
        x2, y2 = end
        points = []
        if x1 == x2:
            step = self._half_cell if y2 >= y1 else -self._half_cell
            for y in range(y1, y2 + step, step):
                points.append((x1, y))
        elif y1 == y2:
            step = self._half_cell if x2 >= x1 else -self._half_cell
            for x in range(x1, x2 + step, step):
                points.append((x, y1))
        else:
            points.extend([start, end])
        return points

    def render_map(self, riders=None, orders=None, route=None):
        """Render the 8x8 street grid as ASCII.

        Args:
            riders (list[Rider], optional): Riders to mark with '@'.
            orders (list[Order], optional): Orders whose restaurant and
                customer points are marked with 'R' and 'C'.
            route (list[tuple], optional): Polyline to draw with '*'.

        Returns:
            str: Multi-line map text.
        """
        sym = self.symbol_map
        n = self.size
        canvas = []
        for row in range(n):
            line = []
            for col in range(n):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(sym["intersection"])
                elif row % 2 == 0:
                    line.append(sym["street_h"])
                elif col % 2 == 0:
                    line.append(sym["street_v"])
                else:
                    line.append(sym["empty"])
            canvas.append(line)

        if route:
            for index in range(len(route) - 1):
                for px, py in self._segment_points(route[index], route[index + 1]):
                    if canvas[self._cell(py)][self._cell(px)] not in (
                            sym["restaurant"], sym["customer"]):
                        canvas[self._cell(py)][self._cell(px)] = sym["route"]
            if route:
                px, py = route[0]
                canvas[self._cell(py)][self._cell(px)] = sym["route"]

        for order in orders or []:
            if order.status == "completed":
                continue
            rx, ry = order.restaurant_pos
            cx, cy = order.customer_pos
            canvas[self._cell(ry)][self._cell(rx)] = sym["restaurant"]
            canvas[self._cell(cy)][self._cell(cx)] = sym["customer"]

        for rider in riders or []:
            canvas[self._cell(rider.y)][self._cell(rider.x)] = sym["rider"]

        lines = []
        for row in range(n):
            label = f"{(row // 2) * CELL_SIZE:>4}" if row % 2 == 0 else "    "
            lines.append(label + " " + " ".join(canvas[row]))
        legend = (
            f"Map {MAP_SIZE}x{MAP_SIZE} (x: left->right, y: top->bottom)  "
            "R=restaurant C=customer @=rider *=route "
            "+=intersection -=street |=street"
        )
        return "\n".join(lines) + "\n" + legend

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, system):
        """Render system funds, rider count and each rider's status.

        Args:
            system (SystemManager): The running system.

        Returns:
            str: Status report text.
        """
        summary = system.summary()
        lines = [
            f"Time: {summary['simulated_time']}",
            f"System funds: {summary['funds']}",
            f"Riders: {summary['rider_count']} / {system.max_riders}",
        ]
        if not system.riders:
            lines.append("No riders recruited yet.")
        for rider in system.riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"state={STATE_NAMES.get(rider.state, rider.state)} "
                f"speed={rider.speed} orders={len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders (list[Order]): Orders to display.

        Returns:
            str: Table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':>10}")
        lines = [header, "-" * len(header)]
        for order in orders:
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.restaurant_pos):>12} {str(order.customer_pos):>12} "
                f"{order.distance:>9.1f} {time_taken:>6} {rider:>6} {order.status:>10}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render every recorded status change for all riders.

        Args:
            riders (list[Rider]): Riders whose logs are shown.

        Returns:
            str: Log text ordered by rider then time.
        """
        lines = []
        for rider in riders:
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"[t={entry['time']:>4}] Rider #{entry['rider_id']:<3} "
                    f"{entry['event']:<20} order={order_text:<5} "
                    f"pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines) if lines else "No rider events recorded."
