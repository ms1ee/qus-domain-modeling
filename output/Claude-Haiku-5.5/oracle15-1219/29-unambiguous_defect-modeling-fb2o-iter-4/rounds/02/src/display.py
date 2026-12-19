"""ASCII rendering for the map, status, order and rider views."""

from grid import Grid
from rider import IDLE, STATE_NAMES


def _fmt_point(point):
    """Format an (x, y) tuple as '(x,y)'."""
    return f"({point[0]},{point[1]})"


class DisplayManager:
    """Builds text output for the command-line interface."""

    def __init__(self, grid=None):
        """Create a display manager.

        Args:
            grid: Optional :class:`Grid`. A default 8x8 grid is used if None.
        """
        self.grid = grid if grid is not None else Grid()
        self.map_symbols = {
            "rider": "M",
            "restaurant": "R",
            "customer": "C",
            "empty": ".",
            "street": "+",
            "horizontal": "-",
            "vertical": "|",
            "route": "*",
        }

    def _base_symbol(self, x, y):
        """Return the static map symbol for a lattice point."""
        cell = self.grid.cell_size
        on_vertical = x % cell == 0
        on_horizontal = y % cell == 0
        if on_vertical and on_horizontal:
            return self.map_symbols["street"]
        if on_vertical:
            return self.map_symbols["vertical"]
        if on_horizontal:
            return self.map_symbols["horizontal"]
        return self.map_symbols["empty"]

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Symbols: ``+`` intersection, ``-``/``|`` street, ``.`` empty cell
        center, ``R`` restaurant, ``C`` customer, ``M`` rider, ``*`` route.

        Args:
            riders: Iterable of Rider objects to display.
            orders: Iterable of Order objects. Active orders show their markers.
            route: Optional list of (x, y) waypoints to draw.

        Returns:
            str: Multi-line map text.
        """
        step = self.grid.half_cell
        xs = list(range(0, self.grid.map_width + 1, step))
        ys = list(range(0, self.grid.map_height + 1, step))
        canvas = {(x, y): self._base_symbol(x, y) for x in xs for y in ys}

        if route:
            for point in route:
                if point in canvas:
                    canvas[point] = self.map_symbols["route"]

        for order in orders:
            if order.status == "completed":
                continue
            if order.res_pos in canvas:
                canvas[order.res_pos] = self.map_symbols["restaurant"]
            if order.cus_pos in canvas:
                canvas[order.cus_pos] = self.map_symbols["customer"]

        for rider in riders:
            point = self.grid.snap_to_lattice(rider.x, rider.y)
            if point in canvas:
                canvas[point] = self.map_symbols["rider"]

        lines = []
        for y in reversed(ys):
            cells = " ".join(canvas[(x, y)] for x in xs)
            lines.append(f"{y:>4} {cells}")

        footer = " ".join(
            str(x // self.grid.cell_size) if x % self.grid.cell_size == 0 else " "
            for x in xs
        )
        lines.append("     " + footer)
        return "\n".join(lines)

    def legend(self):
        """Return a one-line legend for the map symbols."""
        s = self.map_symbols
        return (
            f"Legend: {s['rider']} rider, {s['restaurant']} restaurant, "
            f"{s['customer']} customer, {s['route']} route, {s['street']} intersection, "
            f"{s['horizontal']}/{s['vertical']} street, {s['empty']} cell center"
        )

    def render_status(self, system):
        """Render the system snapshot: funds, tick and every rider.

        Args:
            system: The :class:`SystemManager`.

        Returns:
            str: Status text.
        """
        riders = system.riders
        idle_count = sum(1 for rider in riders if rider.state == IDLE)
        lines = [
            f"Simulation tick : {system.current_tick}",
            f"System funds    : {system.funds}",
            f"Rider count     : {len(riders)} ({idle_count} idle)",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{order.id}" for order in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} at ({rider.x:>3},{rider.y:>3})  "
                f"{rider.state_name():<12} orders: {len(rider.orders)} [{order_ids}]"
            )
        if not riders:
            lines.append("  No riders on duty.")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders recorded."
        lines = [
            "ID    Start  Restaurant   Customer     Distance  Time  Rider  Status",
        ]
        for order in orders:
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            lines.append(
                f"{order.id:<5} {order.start_time:>5}  {_fmt_point(order.res_pos):<12} "
                f"{_fmt_point(order.cus_pos):<12} {order.distance:>8.1f}  "
                f"{time_taken:>4}  {rider:>5}  {order.status}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render every recorded status change for all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            str: Chronological event table.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda entry: (entry["tick"], entry["rider_id"]))
        lines = ["Tick  Rider  Event                 Order  Position        State"]
        for entry in entries:
            order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
            state_text = STATE_NAMES.get(entry["state"], "unknown")
            lines.append(
                f"{entry['tick']:>4}  #{entry['rider_id']:<4}  {entry['event']:<21} "
                f"{order_text:>5}  ({entry['x']:>3},{entry['y']:>3})  {state_text}"
            )
        return "\n".join(lines)
