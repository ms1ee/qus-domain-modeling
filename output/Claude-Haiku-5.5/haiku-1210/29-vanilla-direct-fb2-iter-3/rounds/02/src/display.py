"""Status displays and ASCII map rendering."""

from order_model import STATUS_COMPLETED
from rider import STATE_NAMES
import grid

SCALE = 50
SIZE = grid.MAP_SIZE // SCALE + 1  # 17 canvas cells per axis


def _to_cell(x, y):
    """Map a map coordinate to canvas (row, column) indices."""
    col = max(0, min(SIZE - 1, int(x / SCALE + 0.5)))
    row = max(0, min(SIZE - 1, int(y / SCALE + 0.5)))
    return row, col


class DisplayManager:
    """Produce text output for status, orders, rider logs and the map."""

    def render_map(self, riders=(), orders=(), route=None):
        """Render the ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty cell interior, '*' planned route.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant/customer markers are drawn
                (completed orders are skipped).
            route: Optional list of (x, y) points drawn as a connected line.

        Returns:
            str: Multi-line map text.
        """
        canvas = [
            ["#" if grid.is_road(col * SCALE, row * SCALE) else "."
             for col in range(SIZE)]
            for row in range(SIZE)
        ]
        for x, y in route or []:
            row, col = _to_cell(x, y)
            canvas[row][col] = "*"
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            row, col = _to_cell(*order.res_pos)
            canvas[row][col] = "S"
            row, col = _to_cell(*order.cus_pos)
            canvas[row][col] = "C"
        for rider in riders:
            row, col = _to_cell(rider.x, rider.y)
            canvas[row][col] = "R"

        header = "    " + " ".join(
            str(col * SCALE // 100) if col % 2 == 0 else " "
            for col in range(SIZE))
        lines = ["Map (labels show grid lines in 100-unit steps; x ->, y down):",
                 header]
        for row in range(SIZE):
            label = str(row * SCALE // 100) if row % 2 == 0 else ""
            lines.append(f"{label:>3} " + " ".join(canvas[row]))
        lines.append("Legend: R rider  S restaurant  C customer  "
                     "# street  . cell  * route")
        return "\n".join(lines)

    def format_status(self, funds, tick, riders):
        """Format the system status snapshot.

        Args:
            funds: Current system funds.
            tick: Current simulated time.
            riders: List of riders.

        Returns:
            str: Status text.
        """
        lines = [f"Tick: {tick}", f"System funds: {funds}",
                 f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            order_ids = ", ".join(f"#{o.id}" for o in rider.orders) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y})"
                f" | state: {rider.state_name}"
                f" | orders: {len(rider.orders)} [{order_ids}]")
        return "\n".join(lines)

    def format_orders(self, orders):
        """Format a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Table text.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Taken':>6} {'Eff':>6} {'Rider':>6} "
                  f"{'Status':<11}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken()
            eff = order.efficiency()
            rider = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} "
                f"{str(order.res_pos):>12} {str(order.cus_pos):>12} "
                f"{order.distance:>9.2f} "
                f"{'-' if taken is None else taken:>6} "
                f"{'-' if eff is None else eff:>6} "
                f"{rider:>6} {order.status:<11}")
        lines.append("Positions are cell centres. Taken and Start are in ticks; "
                     "Eff is distance per tick.")
        return "\n".join(lines)

    def format_rider_log(self, riders):
        """Format the status-change history of every rider.

        Args:
            riders: List of riders.

        Returns:
            str: Log text.
        """
        if not riders:
            return "No riders have been recruited."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}, "
                         f"{len(rider.log)} events)")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_id = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<20} "
                    f"order {order_id:<5} at ({entry['x']}, {entry['y']}) "
                    f"state={state}")
        return "\n".join(lines)
