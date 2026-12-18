"""Status display and ASCII map rendering."""

import globalvar
from config import HALF_CELL, MAP_SIZE
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES

STEP = HALF_CELL
"""Units represented by one map character (50)."""

SIDE = MAP_SIZE // STEP + 1
"""Number of characters per map side (17)."""


class DisplayManager:
    """Renders status reports, order/rider tables and the ASCII map.

    Map symbols:
        '-' horizontal street, '|' vertical street, '+' intersection,
        ' ' empty space, 'M' restaurant, 'C' customer, '*' route,
        digits (rider_id % 10) riders.
    """

    def render_map(self, route=None):
        """Render the 8x8 grid as an ASCII map.

        Args:
            route (list[tuple[int, int]], optional): Points to highlight as a
                connected line.

        Returns:
            str: Multi-line map with legend.
        """
        grid = []
        for row in range(SIDE):
            y = (SIDE - 1 - row) * STEP
            line = []
            for col in range(SIDE):
                x = col * STEP
                line.append(self._street_symbol(x, y))
            grid.append(line)

        for order in globalvar.get_value("orders"):
            if order.status == STATUS_COMPLETED:
                continue
            self._place(grid, order.res_pos, "M")
            self._place(grid, order.cus_pos, "C")

        for point in route or []:
            self._place(grid, point, "*", overwrite_markers=False)

        for rider in globalvar.get_value("riders"):
            self._place(grid, rider.position, str(rider.rider_id % 10), overwrite_markers=True)

        lines = []
        for row in range(SIDE):
            label = (SIDE - 1 - row) * STEP
            lines.append(f"{label:>4} " + " ".join(grid[row]))
        lines.append("     " + "-" * (SIDE * 2 - 1))
        lines.append("x: 0 -> 800 (left to right), y: 0 -> 800 (bottom to top); 1 char = 50 units")
        lines.append("Legend: - | + street, M restaurant, C customer, * route, 0-9 rider id")
        return "\n".join(lines)

    @staticmethod
    def _street_symbol(x, y):
        """Return the base symbol for a map point.

        Args:
            x (int): X coordinate on the 50-unit lattice.
            y (int): Y coordinate on the 50-unit lattice.

        Returns:
            str: Street or empty symbol.
        """
        on_h = y % 100 == 0
        on_v = x % 100 == 0
        if on_h and on_v:
            return "+"
        if on_h:
            return "-"
        if on_v:
            return "|"
        return " "

    @staticmethod
    def _place(grid, point, symbol, overwrite_markers=True):
        """Place a symbol at the display cell nearest to a point.

        Args:
            grid (list[list[str]]): Mutable character grid.
            point (tuple[int, int]): Map coordinates.
            symbol (str): Symbol to place.
            overwrite_markers (bool): If False, keep M and C markers.
        """
        col = min(SIDE - 1, max(0, (point[0] + STEP // 2) // STEP))
        row = SIDE - 1 - min(SIDE - 1, max(0, (point[1] + STEP // 2) // STEP))
        current = grid[row][col]
        if not overwrite_markers and current in ("M", "C"):
            return
        grid[row][col] = symbol

    def format_status(self):
        """Build the status snapshot: funds, riders, states and orders.

        Returns:
            str: Multi-line status report.
        """
        riders = globalvar.get_value("riders")
        lines = [
            f"Simulated time: t={globalvar.current_time()}",
            f"System funds: {globalvar.get_value('funds')}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos=({rider.x},{rider.y}) | "
                f"state={STATE_NAMES[rider.state]} | speed={rider.speed} | "
                f"orders={len(rider.orders)} {order_ids}"
            )
        return "\n".join(lines)

    def format_orders(self):
        """Build a table of all orders.

        Returns:
            str: Formatted table of order details.
        """
        orders = globalvar.get_value("orders")
        if not orders:
            return "No orders yet."
        lines = [
            "ID   Start  Restaurant   Customer     Distance  Taken  Rider  Status",
        ]
        for order in orders:
            taken = order.time_taken()
            taken_text = "-" if taken is None else str(taken)
            rider_text = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:<4} {order.start_time:<6} "
                f"{str(order.res_pos):<12} {str(order.cus_pos):<12} "
                f"{order.distance:<9} {taken_text:<6} {rider_text:<6} {order.status}"
            )
        return "\n".join(lines)

    def format_rider_log(self):
        """Build the status-change history for all riders.

        Returns:
            str: Formatted event log per rider.
        """
        riders = globalvar.get_value("riders")
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} order={order_text:<5} "
                    f"pos=({entry['x']},{entry['y']}) state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines)
