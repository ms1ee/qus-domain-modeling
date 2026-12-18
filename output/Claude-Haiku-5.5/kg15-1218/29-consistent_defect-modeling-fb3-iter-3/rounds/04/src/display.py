"""Status display and ASCII map visualisation."""

from constants import (
    CELL_SIZE,
    DISPLAY_CELLS,
    DISPLAY_STEP,
    ORDER_COMPLETED,
    STATE_NAMES,
)
from path_planner import PathPlanner


class DisplayManager:
    """Renders system status, order lists, rider logs and the ASCII map.

    Map symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
    '.' empty space, '*' route line.
    """

    def __init__(self, system, planner=None):
        """Create a display bound to a SystemManager.

        Args:
            system: The SystemManager whose state is displayed.
            planner: Optional PathPlanner (used for routing helpers).
        """
        self.system = system
        self.planner = planner or PathPlanner()
        self.map_dimension = DISPLAY_CELLS

    def _cell(self, value):
        """Convert a coordinate to a map index, clamped to the map."""
        index = int(value) // DISPLAY_STEP
        return max(0, min(self.map_dimension - 1, index))

    def render_map(self, route=None):
        """Render the 16x16 ASCII map.

        Args:
            route: Optional list of (x, y) points drawn as '*'.

        Returns:
            The map as a multi-line string with a legend.
        """
        size = self.map_dimension
        grid = [["." for _ in range(size)] for _ in range(size)]
        for row in range(size):
            for col in range(size):
                x = col * DISPLAY_STEP
                y = row * DISPLAY_STEP
                if x % CELL_SIZE == 0 or y % CELL_SIZE == 0:
                    grid[row][col] = "#"
        if route:
            for x, y in route:
                grid[self._cell(y)][self._cell(x)] = "*"
        for order in self.system.order_manager.orders:
            if order.status == ORDER_COMPLETED:
                continue
            grid[self._cell(order.restaurant_y)][self._cell(order.restaurant_x)] = "S"
            grid[self._cell(order.customer_y)][self._cell(order.customer_x)] = "C"
        for rider in self.system.riders:
            grid[self._cell(rider.y)][self._cell(rider.x)] = "R"

        lines = [
            f"y={row * DISPLAY_STEP:>3} " + "".join(grid[row]) for row in range(size)
        ]
        lines.append(f"x: 0..{(size - 1) * DISPLAY_STEP} (step {DISPLAY_STEP})")
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street .=Empty *=Route")
        return "\n".join(lines)

    def render_status(self):
        """Render funds, rider count and each rider's state and orders."""
        system = self.system
        riders = system.riders
        lines = [
            f"Tick: {system.current_tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {len(system.pending_orders)}",
        ]
        for rider in riders:
            order_list = ", ".join(
                f"#{o.id}[{o.status}]" for o in rider.orders
            ) or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {STATE_NAMES.get(rider.state, 'unknown')}, "
                f"active orders {len(rider.active_orders())}, "
                f"orders: {order_list}"
            )
        return "\n".join(lines)

    def render_orders(self):
        """Render details of all orders."""
        orders = self.system.order_manager.orders
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            rider_text = f"#{o.rider_id}" if o.rider_id is not None else "unassigned"
            lines.append(
                f"Order #{o.id}: start tick={o.start_time}, "
                f"restaurant=({o.restaurant_x}, {o.restaurant_y}), "
                f"customer=({o.customer_x}, {o.customer_y}), "
                f"distance={o.distance}, time taken={o.time_taken}, "
                f"rider={rider_text}, status={o.status}"
            )
        return "\n".join(lines)

    def render_rider_logs(self):
        """Render every recorded status change for all riders."""
        riders = self.system.riders
        if not riders:
            return "No riders yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.log:
                order_text = (
                    f"order #{entry['order_id']}"
                    if entry["order_id"] is not None else "-"
                )
                lines.append(
                    f"  [tick {entry['tick']}] {entry['event']} {order_text} "
                    f"at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines)
