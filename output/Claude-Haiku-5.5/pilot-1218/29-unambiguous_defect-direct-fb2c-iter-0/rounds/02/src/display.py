"""Status text and ASCII map rendering."""

import globalvar
import rider as rider_module
import system
from pathplanner import MAP_SIZE, CELL_SIZE

GRID_CELLS = (MAP_SIZE // CELL_SIZE) * 2 + 1  # 17 character cells per axis
SYM_EMPTY = "."
SYM_H_STREET = "-"
SYM_V_STREET = "|"
SYM_NODE = "+"
SYM_RESTAURANT = "M"
SYM_CUSTOMER = "C"
SYM_RIDER = "R"
SYM_ROUTE = "*"


class DisplayManager:
    """Renders the map, rider status, order list and rider event logs."""

    @staticmethod
    def to_cell(x, y):
        """Convert map coordinates to (row, col) indices on the character grid.

        Each intersection sits on an even row/column; odd indices are street
        segments (or empty blocks). The top row corresponds to y = 800.
        """
        col = (2 * x + CELL_SIZE // 2) // CELL_SIZE
        row = (2 * (MAP_SIZE - y) + CELL_SIZE // 2) // CELL_SIZE
        return row, col

    def render_map(self, route=None):
        """Render the 8x8 street grid as ASCII art.

        Args:
            route: Optional list of intersections to highlight as a connected
                line graph (used by the start command).

        Returns:
            Multi-line string containing the map and legend.
        """
        grid = []
        for row in range(GRID_CELLS):
            line = []
            for col in range(GRID_CELLS):
                if row % 2 == 0 and col % 2 == 0:
                    line.append(SYM_NODE)
                elif row % 2 == 0:
                    line.append(SYM_H_STREET)
                elif col % 2 == 0:
                    line.append(SYM_V_STREET)
                else:
                    line.append(SYM_EMPTY)
            grid.append(line)

        if route:
            points = list(route)
            for a, b in zip(points, points[1:]):
                ra, ca = self.to_cell(*a)
                rb, cb = self.to_cell(*b)
                grid[ra][ca] = SYM_ROUTE
                grid[rb][cb] = SYM_ROUTE
                grid[(ra + rb) // 2][(ca + cb) // 2] = SYM_ROUTE
            if points:
                r, c = self.to_cell(*points[0])
                grid[r][c] = SYM_ROUTE

        for order in globalvar.get_value("orders", []):
            if order.status == "completed":
                continue
            r, c = self.to_cell(*order.res_pos)
            grid[r][c] = SYM_RESTAURANT
            r, c = self.to_cell(*order.cus_pos)
            grid[r][c] = SYM_CUSTOMER

        for rider in globalvar.get_value("riders", []):
            r, c = self.to_cell(rider.x, rider.y)
            grid[r][c] = SYM_RIDER

        body = "\n".join("".join(line) for line in grid)
        legend = (
            f"Legend: {SYM_RIDER}=rider {SYM_RESTAURANT}=restaurant {SYM_CUSTOMER}=customer "
            f"{SYM_NODE}=intersection {SYM_H_STREET}/{SYM_V_STREET}=street "
            f"{SYM_EMPTY}=empty {SYM_ROUTE}=route\n"
            f"Coordinates: x=0 at left, y=800 at top; intersections every 100 units."
        )
        return body + "\n" + legend

    def status_text(self):
        """Return a snapshot of funds, riders and their current orders."""
        riders = globalvar.get_value("riders", [])
        lines = [
            f"Tick: {globalvar.get_value('tick', 0)}   Funds: {system.get_funds()}   "
            f"Riders: {len(riders)}/{system.get_config('max_riders')}",
            f"{'ID':<5}{'State':<13}{'Location':<14}{'Speed':<7}{'Orders':<8}Order IDs",
        ]
        for rider in riders:
            state = rider_module.STATE_NAMES.get(rider.state, "unknown")
            ids = ",".join(str(o.id) for o in rider.orders) or "-"
            lines.append(
                f"{rider.rider_id:<5}{state:<13}{f'({rider.x},{rider.y})':<14}"
                f"{rider.speed:<7}{len(rider.orders):<8}{ids}"
            )
        if not riders:
            lines.append("No riders on duty.")
        issues = system.check_consistency()
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        return "\n".join(lines)

    def orders_text(self):
        """Return a table of all orders with timing and assignment details."""
        orders = globalvar.get_value("orders", [])
        if not orders:
            return "No orders yet."
        lines = [
            f"{'ID':<5}{'Start':<7}{'Restaurant':<13}{'Customer':<13}{'Dist':<7}"
            f"{'Time':<7}{'Rider':<7}Status"
        ]
        for o in orders:
            time_text = "-" if o.time_taken is None else str(o.time_taken)
            rider_text = "-" if o.rider_id is None else str(o.rider_id)
            lines.append(
                f"{o.id:<5}{o.start_time:<7}{str(o.res_pos):<13}{str(o.cus_pos):<13}"
                f"{o.distance:<7}{time_text:<7}{rider_text:<7}{o.status}"
            )
        return "\n".join(lines)

    def riders_text(self):
        """Return the status-change log of every rider."""
        riders = globalvar.get_value("riders", [])
        if not riders:
            return "No riders on duty."
        lines = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (completed {rider.completed_count}):")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
                state = rider_module.STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick={entry['tick']:<5} event={entry['event']:<22} order={order_text:<5} "
                    f"pos=({entry['x']},{entry['y']}) state={state}"
                )
        return "\n".join(lines)
