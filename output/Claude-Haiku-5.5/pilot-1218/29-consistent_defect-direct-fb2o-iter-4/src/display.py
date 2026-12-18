"""Status displays and ASCII map visualisation."""

import config
import globalvar
from order_model import ORDER_COMPLETED
from rider import STATE_NAMES

LEGEND = "Legend: R=Rider  S=Restaurant  C=Customer  #=Street  .=Empty  *=Route"


class DisplayManager:
    """Formats system status, order tables, rider logs and the ASCII map."""

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"
    SYMBOL_STREET = "#"
    SYMBOL_EMPTY = "."
    SYMBOL_ROUTE = "*"

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, system):
        """Return a snapshot of funds, riders, states and order lists."""
        riders = system.riders
        lines = [
            "=== System Status ===",
            f"System funds : {system.funds}",
            f"Simulation tick : {system.tick_count}",
            f"Riders       : {len(riders)} (idle: {len(system.idle_riders())})",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id:<3} at ({rider.x},{rider.y})  "
                f"state: {STATE_NAMES[rider.state]:<11} "
                f"active orders: {rider.active_order_count()}  "
                f"total orders: {len(rider.orders)}  orders: {order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Return a table of all orders with timing and distance details."""
        if not orders:
            return "No orders have been created yet."
        header = (
            f"{'ID':>4}  {'start':>6}  {'restaurant':<12}  {'customer':<12}  "
            f"{'dist':>5}  {'time':>5}  {'eff':>6}  {'rider':>5}  status"
        )
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            time_taken = "-" if order.time_taken is None else str(order.time_taken)
            efficiency = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4}  {order.start_tick:>6}  "
                f"{str(order.restaurant):<12}  {str(order.customer):<12}  "
                f"{order.distance:>5}  {time_taken:>5}  {efficiency:>6}  "
                f"{rider:>5}  {order.status}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Return every recorded status change for every rider."""
        if not riders:
            return "No riders have been recruited yet."
        lines = ["=== Rider Status Log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed} units/tick):")
            if not rider.log:
                lines.append("  (no entries)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  tick {entry['tick']:>5}  {entry['event']:<20} "
                    f"order {order:<6} at ({entry['x']},{entry['y']})"
                )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Map rendering
    # ------------------------------------------------------------------
    def render_map(self, riders, orders):
        """Return the full ASCII map with active riders and orders."""
        markers = []
        for order in orders:
            if order.status == ORDER_COMPLETED:
                continue
            markers.append((order.restaurant, self.SYMBOL_RESTAURANT))
            markers.append((order.customer, self.SYMBOL_CUSTOMER))
        for rider in riders:
            markers.append((rider.position, self.SYMBOL_RIDER))
        grid = self.build_grid(markers=markers)
        return "=== Map ===\n" + self.format_grid(grid) + "\n" + LEGEND

    def render_route_map(self, trail, order, rider):
        """Return the route map for one order with its rider's trail drawn."""
        markers = [
            (order.restaurant, self.SYMBOL_RESTAURANT),
            (order.customer, self.SYMBOL_CUSTOMER),
            (rider.position, self.SYMBOL_RIDER),
        ]
        grid = self.build_grid(route=trail, markers=markers)
        return (
            f"Route map for order #{order.id} (rider #{rider.rider_id}, "
            f"speed {rider.speed} units/tick):\n"
            + self.format_grid(grid)
            + "\n"
            + LEGEND
        )

    def build_grid(self, route=None, markers=()):
        """Build the 16x16 character grid.

        Args:
            route: Optional list of (x, y) points drawn as a connected line.
            markers: Iterable of ((x, y), symbol) to place last.

        Returns:
            list[list[str]]: grid[row][col] characters.
        """
        size = config.DISPLAY_GRID
        grid = [
            [
                self.SYMBOL_STREET if (row % 2 == 0 or col % 2 == 0) else self.SYMBOL_EMPTY
                for col in range(size)
            ]
            for row in range(size)
        ]
        if route:
            cells = [self._cell(point) for point in route]
            if len(cells) == 1:
                self._mark_route(grid, cells[0][0], cells[0][1])
            for start, end in zip(cells, cells[1:]):
                self._draw_segment(grid, start, end)
        for point, symbol in markers:
            col, row = self._cell(point)
            grid[row][col] = symbol
        return grid

    def format_grid(self, grid):
        """Convert a character grid into printable lines with unit labels."""
        lines = ["      " + " ".join(f"{c:>1}" for c in range(len(grid[0])))]
        for row_index, row in enumerate(grid):
            label = f"{row_index * config.DISPLAY_UNIT:>4} "
            lines.append(label + " " + " ".join(row))
        lines.append("(x labels: column index; y labels: units from top)")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _cell(point):
        """Map a unit coordinate to (col, row) in the 16x16 display grid."""
        max_index = config.DISPLAY_GRID - 1
        x, y = point
        col = min(max(x, 0) // config.DISPLAY_UNIT, max_index)
        row = min(max(y, 0) // config.DISPLAY_UNIT, max_index)
        return col, row

    def _mark_route(self, grid, col, row):
        """Place a route symbol unless a marker already occupies the cell."""
        if grid[row][col] not in (
            self.SYMBOL_RIDER,
            self.SYMBOL_RESTAURANT,
            self.SYMBOL_CUSTOMER,
        ):
            grid[row][col] = self.SYMBOL_ROUTE

    def _draw_segment(self, grid, start, end):
        """Draw an L-shaped connection between two display cells."""
        c1, r1 = start
        c2, r2 = end
        for col in range(min(c1, c2), max(c1, c2) + 1):
            self._mark_route(grid, col, r1)
        for row in range(min(r1, r2), max(r1, r2) + 1):
            self._mark_route(grid, c2, row)


def current_orders_and_riders():
    """Return the (riders, orders) lists from the global store."""
    return (
        globalvar.get_value("riders") or [],
        globalvar.get_value("orders") or [],
    )
