"""Status reports and ASCII map visualisation."""

from geo import MAP_SIZE, is_road_point
from order_model import STATUS_COMPLETED
from rider import IDLE

SYMBOLS = {
    "empty": " ",
    "street": ".",
    "restaurant": "R",
    "customer": "C",
    "rider": "@",
    "route": "*",
}

CELL_STEP = 50  # one map character represents 50 units


class DisplayManager:
    """Builds textual reports and the command-line map."""

    def __init__(self, system, symbols=None):
        """Create a display bound to a system manager.

        Args:
            system: The :class:`system.SystemManager` to visualise.
            symbols: Optional overrides for :data:`SYMBOLS`.
        """
        self.system = system
        self.map_symbols = dict(SYMBOLS)
        if symbols:
            self.map_symbols.update(symbols)

    # ----- map ---------------------------------------------------------
    @staticmethod
    def _cell(value):
        """Map a coordinate to a character column/row index."""
        return (value + CELL_STEP // 2) // CELL_STEP

    def _put(self, cells, x, y, key):
        """Place the symbol for ``key`` at map point ``(x, y)``."""
        size = len(cells)
        col = min(max(self._cell(x), 0), size - 1)
        row = min(max(self._cell(y), 0), size - 1)
        cells[row][col] = self.map_symbols[key]

    def render_map(self, route=None, show_orders=True):
        """Render the 8x8 grid map as ASCII art.

        Args:
            route: Optional list of ``(x, y)`` points drawn as a connected line.
            show_orders: Whether to show restaurants and customers of active orders.

        Returns:
            Multi-line string.
        """
        size = MAP_SIZE // CELL_STEP + 1
        cells = [[self.map_symbols["empty"]] * size for _ in range(size)]
        for row in range(size):
            for col in range(size):
                if is_road_point(col * CELL_STEP, row * CELL_STEP):
                    cells[row][col] = self.map_symbols["street"]
        if route:
            for x, y in route:
                self._put(cells, x, y, "route")
        if show_orders:
            for order in self.system.order_manager.active_orders():
                self._put(cells, order.res_pos[0], order.res_pos[1], "restaurant")
                self._put(cells, order.cus_pos[0], order.cus_pos[1], "customer")
        for rider in self.system.riders:
            self._put(cells, rider.x, rider.y, "rider")

        lines = []
        for row in range(size - 1, -1, -1):
            label = f"{row * CELL_STEP:>4} " if row % 2 == 0 else "     "
            body = "".join(cells[row][col] + " " for col in range(size)).rstrip()
            lines.append(label + body)
        lines.append("     " + "-" * (size * 2))
        lines.append("     x: 0 .. 800 (one column = 50 units), y: 0 .. 800 (top = 800)")
        lines.append(
            "Legend: "
            f"{self.map_symbols['rider']} rider  "
            f"{self.map_symbols['restaurant']} restaurant  "
            f"{self.map_symbols['customer']} customer  "
            f"{self.map_symbols['street']} street  "
            f"{self.map_symbols['route']} route  "
            f"'{self.map_symbols['empty']}' empty"
        )
        return "\n".join(lines)

    # ----- reports -----------------------------------------------------
    def status_report(self):
        """Return the system status snapshot."""
        system = self.system
        active = system.order_manager.active_orders()
        lines = [
            f"System funds : {system.funds}",
            f"Current tick : {system.current_tick}",
            f"Riders       : {len(system.riders)} / {system.max_riders}",
            f"Active orders: {len(active)}",
        ]
        for rider in system.riders:
            ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id:>2} | pos ({rider.x:>3},{rider.y:>3}) | "
                f"{rider.state_name:<11} | speed {rider.speed:>3} | "
                f"orders {len(rider.orders)} [{ids}]"
            )
        if not system.riders:
            lines.append("  (no riders)")
        return "\n".join(lines)

    def orders_report(self):
        """Return a table of every order."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'start':>6} {'restaurant':>12} {'customer':>12} "
            f"{'distance':>9} {'taken':>6} {'rider':>6} {'status':<12}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = str(order.time_taken) if order.status == STATUS_COMPLETED else "-"
            rider = str(order.rider_id) if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9.1f} {taken:>6} {rider:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def riders_report(self):
        """Return the status-change log of every rider."""
        lines = []
        for rider in self.system.riders:
            lines.append(f"Rider {rider.rider_id} ({rider.state_name}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>4} | {entry['event']:<20} | "
                    f"order {order} | pos ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines) if lines else "No riders yet."

    def assignment_report(self, result):
        """Return a text summary of a freshly created assignment plus its route map.

        Args:
            result: Dictionary returned by ``SystemManager.start_order``.
        """
        lines = [
            f"Order #{result['order_id']} accepted.",
            f"Restaurant: point {result['restaurant']} | grid cell {result['restaurant_cell']} "
            f"| cell centre {result['restaurant_center']}",
            f"Customer  : point {result['customer']} | grid cell {result['customer_cell']} "
            f"| cell centre {result['customer_center']}",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}",
            f"Assigned rider : {result['rider_id']} | speed {result['speed']} units/tick "
            f"| estimated time {result['eta_ticks']} ticks | "
            f"trip distance {result['distance']:.0f} units",
            "Route map (*):",
            self.render_map(route=result["route"]),
        ]
        return "\n".join(lines)
