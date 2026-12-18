"""Status displays and ASCII map rendering."""

from constants import MAP_SIZE, NODE_STEP, RIDER_STATE_NAMES

CANVAS_STEP = 50  # Each character on the map represents 50 units.


def _fmt_pos(pos):
    """Format a point as ``(x, y)``."""
    return f"({pos[0]}, {pos[1]})"


def _line_points(a, b):
    """Return the points along a street segment from ``a`` to ``b`` in canvas steps."""
    (ax, ay), (bx, by) = a, b
    x, y = ax, ay
    points = [(x, y)]
    while (x, y) != (bx, by):
        if x != bx:
            x += (1 if bx > x else -1) * min(CANVAS_STEP, abs(bx - x))
        else:
            y += (1 if by > y else -1) * min(CANVAS_STEP, abs(by - y))
        points.append((x, y))
    return points


class DisplayManager:
    """Renders the system status, order table, rider logs and ASCII map.

    Attributes:
        map_size (int): Map side length in units.
        map_symbols (dict): Symbols used on the ASCII map.
    """

    def __init__(self):
        """Create a display manager with default symbols."""
        self.map_size = MAP_SIZE
        self.map_symbols = {
            "empty": " ",
            "intersection": "+",
            "h_street": "-",
            "v_street": "|",
            "route": "*",
            "restaurant": "R",
            "customer": "C",
            "rider": "@",
        }

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    def _street_symbol(self, x, y):
        """Return the base symbol for a canvas point (streets and intersections)."""
        on_x = x % NODE_STEP == 0
        on_y = y % NODE_STEP == 0
        if on_x and on_y:
            return self.map_symbols["intersection"]
        if on_y:
            return self.map_symbols["h_street"]
        if on_x:
            return self.map_symbols["v_street"]
        return self.map_symbols["empty"]

    def _put(self, canvas, x, y, symbol):
        """Place ``symbol`` on the canvas at map coordinates ``(x, y)``."""
        x = max(0, min(MAP_SIZE, int(x)))
        y = max(0, min(MAP_SIZE, int(y)))
        row = (MAP_SIZE - y) // CANVAS_STEP
        col = x // CANVAS_STEP
        canvas[row][col] = symbol

    def render_map(self, riders=(), active_orders=(), route=None):
        """Render the ASCII map.

        Args:
            riders: Riders to mark with the rider symbol.
            active_orders: Orders whose restaurant and customer points are shown.
            route: Optional waypoint list drawn as a connected line graph.

        Returns:
            str: Multi-line map text including a legend.
        """
        n = MAP_SIZE // CANVAS_STEP + 1
        canvas = [
            [self._street_symbol(col * CANVAS_STEP, MAP_SIZE - row * CANVAS_STEP)
             for col in range(n)]
            for row in range(n)
        ]
        if route:
            for a, b in zip(route, route[1:]):
                for x, y in _line_points(a, b):
                    self._put(canvas, x, y, self.map_symbols["route"])
        for order in active_orders:
            self._put(canvas, *order.restaurant_pos, self.map_symbols["restaurant"])
            self._put(canvas, *order.customer_pos, self.map_symbols["customer"])
        for rider in riders:
            self._put(canvas, rider.x, rider.y, self.map_symbols["rider"])

        lines = []
        for row_index, row in enumerate(canvas):
            y = MAP_SIZE - row_index * CANVAS_STEP
            label = f"{y:>4} " if y % NODE_STEP == 0 else "     "
            lines.append(label + "".join(row))
        lines.append("     x: 0 (left) .. 800 (right)   y: 0 (bottom) .. 800 (top)")
        m = self.map_symbols
        lines.append(
            f"Legend: {m['intersection']} intersection  {m['h_street']}/{m['v_street']} street  "
            f"{m['route']} route  {m['restaurant']} restaurant  {m['customer']} customer  "
            f"{m['rider']} rider"
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Tables and reports
    # ------------------------------------------------------------------
    def render_status(self, funds, riders, sim_time):
        """Render the system snapshot: funds, time and each rider.

        Args:
            funds: Current fund balance.
            riders: Iterable of riders.
            sim_time: Current simulated tick.

        Returns:
            str: Formatted status text.
        """
        riders = list(riders)
        lines = [
            f"Simulated time: {sim_time} tick(s)",
            f"System funds:   {funds}",
            f"Riders:         {len(riders)}",
        ]
        if riders:
            header = f"{'ID':>4}  {'Position':<12}  {'State':<12}  {'Orders':>6}  Order IDs"
            lines.append(header)
            lines.append("-" * len(header))
            for r in riders:
                state = RIDER_STATE_NAMES.get(r.state, "unknown")
                order_ids = ", ".join(str(o.id) for o in r.orders) or "-"
                lines.append(
                    f"{r.rider_id:>4}  {_fmt_pos(r.position):<12}  {state:<12}  "
                    f"{len(r.orders):>6}  {order_ids}"
                )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of ``Order`` objects.

        Returns:
            str: Formatted order table.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4}  {'Start':>5}  {'Restaurant':<12}  {'Customer':<12}  "
                  f"{'Distance':>8}  {'Taken':>5}  {'Rider':>5}  {'Status':<10}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:>4}  {o.start_time:>5}  {_fmt_pos(o.restaurant_pos):<12}  "
                f"{_fmt_pos(o.customer_pos):<12}  {o.distance:>8.1f}  {taken:>5}  "
                f"{rider:>5}  {o.status:<10}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render every recorded status change for each rider.

        Args:
            riders: Iterable of riders.

        Returns:
            str: Formatted log text.
        """
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines = []
        for r in riders:
            lines.append(f"Rider {r.rider_id} (completed deliveries: {r.completed_count})")
            for entry in r.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = RIDER_STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  [t={entry['time']:>4}] {entry['event']:<20} order={order_text:<6} "
                    f"at ({entry['x']}, {entry['y']}) state={state}"
                )
        return "\n".join(lines)
