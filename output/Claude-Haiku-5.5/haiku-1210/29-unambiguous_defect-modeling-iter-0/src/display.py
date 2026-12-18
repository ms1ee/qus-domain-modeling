"""Status, order and map rendering for the command-line interface."""

import math

from grid_map import GridMap
from rider import STATE_NAMES


class DisplayManager:
    """Render the simulation state as text.

    Attributes:
        map_symbols (dict): Symbols used on the ASCII map.
        grid_map (GridMap): Map geometry used for rendering.
    """

    def __init__(self, grid_map=None):
        """Create a display manager.

        Args:
            grid_map (GridMap | None): Map geometry; defaults to 8x8 map.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()
        self.map_symbols = {
            "empty": ".",
            "street_h": "-",
            "street_v": "|",
            "intersection": "+",
            "restaurant": "R",
            "customer": "C",
            "rider": "@",
            "route": "*",
        }

    def _base_symbol(self, x, y):
        """Return the background symbol for a point of the map.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            str: Symbol for the terrain at this point.
        """
        cell = self.grid_map.cell_size
        on_x_street = x % cell == 0
        on_y_street = y % cell == 0
        if on_x_street and on_y_street:
            return self.map_symbols["intersection"]
        if on_y_street:
            return self.map_symbols["street_h"]
        if on_x_street:
            return self.map_symbols["street_v"]
        return self.map_symbols["empty"]

    def render_map(self, riders, orders, route=None):
        """Render the ASCII map with riders, orders and an optional route.

        Each character represents a 50x50 unit step. Cell centers appear
        as ``.`` and street nodes as ``+``, ``-`` or ``|``.

        Args:
            riders (list[Rider]): Riders to display.
            orders (list[Order]): Orders; only uncompleted ones are shown.
            route (list[tuple[int, int]] | None): Optional route waypoints.

        Returns:
            str: Multi-line map text.
        """
        step = self.grid_map.road_step
        size = self.grid_map.map_size // step + 1
        canvas = [[self._base_symbol(i * step, j * step) for i in range(size)]
                  for j in range(size)]

        def put(point, symbol):
            col, row = point[0] // step, point[1] // step
            if 0 <= row < size and 0 <= col < size:
                canvas[row][col] = symbol

        for point in route or []:
            put(point, self.map_symbols["route"])
        for order in orders:
            if order.is_completed:
                continue
            put(order.res_pos, self.map_symbols["restaurant"])
            put(order.cus_pos, self.map_symbols["customer"])
        for rider in riders:
            put(rider.position, self.map_symbols["rider"])

        cell = self.grid_map.cell_size
        lines = ["    " + "".join(str(i * step // cell) if (i * step) % cell == 0 else " "
                                  for i in range(size))]
        for j in range(size):
            label = str(j * step // cell) if (j * step) % cell == 0 else " "
            lines.append("%3s %s" % (label, "".join(canvas[j])))
        lines.append("Axes: column/row labels show hundreds of units (0-8).")
        lines.append("Legend: @ rider  R restaurant  C customer  * route  "
                     "+ intersection  - / | street  . empty")
        return "\n".join(lines)

    def render_status(self, system):
        """Render funds, rider count and per-rider status.

        Args:
            system (SystemManager): The system to describe.

        Returns:
            str: Multi-line status text.
        """
        riders = system.riders
        lines = [
            "System funds: %d" % system.funds,
            "Tick: %d" % system.tick,
            "Riders: %d" % len(riders),
        ]
        if not riders:
            lines.append("No riders on duty.")
            return "\n".join(lines)
        lines.append("%-6s %-12s %-13s %s" % ("ID", "Position", "State", "Orders"))
        for rider in riders:
            order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            position = "(%d,%d)" % (rider.x, rider.y)
            lines.append("%-6d %-12s %-13s %d [%s]" % (
                rider.rider_id, position, STATE_NAMES[rider.state],
                len(rider.orders), order_ids))
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of order details.

        Args:
            orders (list[Order]): Orders to display.

        Returns:
            str: Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = "%-5s %-6s %-12s %-12s %-9s %-7s %-6s %s" % (
            "ID", "Start", "Restaurant", "Customer", "Distance", "Time",
            "Rider", "Status")
        lines = [header]
        for order in orders:
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append("%-5d %-6d %-12s %-12s %-9d %-7s %-6s %s" % (
                order.id, order.start_time,
                "(%d,%d)" % order.res_pos, "(%d,%d)" % order.cus_pos,
                order.distance, time_taken, rider, order.status))
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render the status change history of every rider.

        Args:
            riders (list[Rider]): Riders whose logs are shown.

        Returns:
            str: Multi-line log text.
        """
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append("Rider #%d" % rider.rider_id)
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append("  t=%-5d %-20s order=%-4s pos=(%d,%d) state=%s" % (
                    entry["tick"], entry["event"], order_text,
                    entry["x"], entry["y"], STATE_NAMES[entry["state"]]))
        return "\n".join(lines)
