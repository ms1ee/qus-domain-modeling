"""Status displays and ASCII map visualization."""

from path_planner import STREET_SPACING

MAP_CELLS = 16
CHAR_STEP = 50  # map units per character cell
DIM = MAP_CELLS + 1  # 17 characters so that street intersections are visible


def _to_cell(value):
    """Convert a map coordinate to a character index.

    Args:
        value: Coordinate in map units (0-800).

    Returns:
        Index clamped to the character grid.
    """
    return min(DIM - 1, max(0, round(value / CHAR_STEP)))


class DisplayManager:
    """Render system status, order details, rider logs and the map.

    Attributes:
        mapDisplaySize: Number of character cells per map side.
    """

    def __init__(self):
        """Create the display manager."""
        self.mapDisplaySize = DIM

    def render_map(self, system, order_manager, route=None):
        """Render the ASCII map with streets, riders, orders and route.

        Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``#`` street,
        ``.`` empty space and ``*`` planned route.

        Args:
            system: The SystemManager whose riders are displayed.
            order_manager: OrderManager whose active orders are displayed.
            route: Optional list of ``(x, y)`` waypoints to highlight.

        Returns:
            Multi-line string containing the map and legend.
        """
        grid = [["." for _ in range(DIM)] for _ in range(DIM)]
        for row in range(DIM):
            for col in range(DIM):
                px, py = col * CHAR_STEP, row * CHAR_STEP
                if px % STREET_SPACING == 0 or py % STREET_SPACING == 0:
                    grid[row][col] = "#"

        if route:
            for x, y in route:
                grid[_to_cell(y)][_to_cell(x)] = "*"

        for order in order_manager.history:
            if order.status == "completed":
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[_to_cell(ry)][_to_cell(rx)] = "S"
            grid[_to_cell(cy)][_to_cell(cx)] = "C"

        for rider in system.riders:
            grid[_to_cell(rider.y)][_to_cell(rider.x)] = "R"

        lines = [" ".join(row) for row in grid]
        legend = ("Legend: R=Rider S=Restaurant C=Customer "
                  "#=Street .=Empty *=Route (grid: 16x16 cells, 800x800 units)")
        return "\n".join(lines) + "\n" + legend

    def status_text(self, system):
        """Build the status snapshot text.

        Args:
            system: The SystemManager to describe.

        Returns:
            Multi-line status string.
        """
        lines = [
            "=== System Status ===",
            "Current tick: {}".format(system.currentTick),
            "System funds: {}".format(system.funds),
            "Riders: {} (idle: {})".format(len(system.riders),
                                           system.idle_rider_count()),
        ]
        state_names = {0: "Idle", 1: "Picking up", 2: "Delivering"}
        for rider in system.riders:
            order_ids = [str(o.id) for o in rider.orders]
            lines.append(
                "  Rider {} | pos ({}, {}) | {} | active orders: {} | "
                "orders: [{}]".format(
                    rider.rider_id, rider.x, rider.y,
                    state_names.get(rider.state, "Unknown"),
                    rider.active_order_count(),
                    ", ".join(order_ids) if order_ids else "none"))
        return "\n".join(lines)

    def orders_text(self, order_manager):
        """Build the order details table.

        Args:
            order_manager: OrderManager holding the order history.

        Returns:
            Multi-line string describing every order.
        """
        if not order_manager.history:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for order in order_manager.history:
            taken = "-" if order.timeTaken is None else str(order.timeTaken)
            rider = "unassigned" if order.rider_id is None else str(
                order.rider_id)
            lines.append(
                "Order {} | start tick {} | restaurant {} | customer {} | "
                "distance {} | time taken {} | status {} | rider {}".format(
                    order.id, order.startTime, order.res_pos, order.cus_pos,
                    order.distance, taken, order.status, rider))
        return "\n".join(lines)

    def riders_text(self, system):
        """Build the rider event log text.

        Args:
            system: The SystemManager whose riders are reported.

        Returns:
            Multi-line string with every recorded status change.
        """
        if not system.riders:
            return "No riders recruited yet."
        lines = ["=== Rider Event Log ==="]
        for rider in system.riders:
            lines.append("Rider {}:".format(rider.rider_id))
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(
                    entry["order_id"])
                lines.append(
                    "  tick {:>4} | {:<20} | order {:>4} | pos ({}, {}) | "
                    "state {}".format(entry["tick"], entry["event"], order,
                                      entry["x"], entry["y"],
                                      entry["state"]))
        return "\n".join(lines)
