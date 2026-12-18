"""Display helpers: status text, order tables, rider logs and the ASCII map."""

from config import CONFIG
from path_planner import PathPlanner
from rider import STATE_NAMES


def _sample_segment(start, end):
    """Yield points sampled every 10 units along an axis-aligned segment.

    Args:
        start: (x, y) start point.
        end: (x, y) end point.

    Yields:
        Integer (x, y) tuples from start to end inclusive.
    """
    start_x, start_y = start
    end_x, end_y = end
    distance = abs(end_x - start_x) + abs(end_y - start_y)
    steps = max(1, distance // 10)
    for index in range(steps + 1):
        px = round(start_x + (end_x - start_x) * index / steps)
        py = round(start_y + (end_y - start_y) * index / steps)
        yield px, py


class DisplayManager:
    """Builds textual status displays and the command-line map."""

    def __init__(self):
        """Read map layout parameters from configuration."""
        self.step = CONFIG["map_char_step"]
        self.size = CONFIG["map_chars"]
        self.cell = CONFIG["cell_size"]

    def _index(self, value):
        """Convert a map coordinate to a character index clamped to the map."""
        return min(max(int(value) // self.step, 0), self.size - 1)

    def _blank_grid(self):
        """Create the base grid with streets ('#') and empty space ('.')."""
        grid = []
        for row in range(self.size):
            line = []
            for col in range(self.size):
                px = col * self.step
                py = row * self.step
                on_street = px % self.cell == 0 or py % self.cell == 0
                line.append("#" if on_street else ".")
            grid.append(line)
        return grid

    def render_map(self, riders, orders, route=None):
        """Render the 16x16 ASCII map.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '#' street,
        '.' empty space, '*' planned route (drawn as connected segments).

        Args:
            riders: Iterable of Rider objects.
            orders: Iterable of active Order objects (restaurants and customers are shown).
            route: Optional list of (x, y) waypoints to draw.

        Returns:
            Multi-line string containing the map and legend.
        """
        grid = self._blank_grid()

        if route:
            for start, end in zip(route, route[1:]):
                for px, py in _sample_segment(start, end):
                    row, col = self._index(py), self._index(px)
                    if grid[row][col] in "#.":
                        grid[row][col] = "*"

        for order in orders:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[self._index(ry)][self._index(rx)] = "S"
            grid[self._index(cy)][self._index(cx)] = "C"

        for rider in riders:
            grid[self._index(rider.y)][self._index(rider.x)] = "R"

        span = (self.size - 1) * self.step
        border = "+" + "-" * self.size + "+"
        lines = [f"Map: x 0..{span} (left to right), y 0..{span} (top to bottom), "
                 f"1 char = {self.step} units"]
        lines.append(border)
        for row in grid:
            lines.append("|" + "".join(row) + "|")
        lines.append(border)
        lines.append("Legend: R=Rider S=Restaurant C=Customer #=Street "
                     ".=Empty *=Route")
        return "\n".join(lines)

    def render_status(self, funds, time_now, riders):
        """Render the system snapshot shown by the 'status' command.

        Args:
            funds: Current system funds.
            time_now: Current simulated tick.
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        riders = list(riders)
        lines = [
            f"System funds: {funds}",
            f"Simulated time: {time_now} tick(s)",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [str(order.id) for order in rider.active_orders()]
            lines.append(
                f"  R{rider.rider_id}: location=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES.get(rider.state, 'unknown')} "
                f"active orders={len(order_ids)} "
                f"[{', '.join(order_ids) if order_ids else '-'}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render the order table shown by the 'orders' command.

        Args:
            orders: Iterable of Order objects.

        Returns:
            Multi-line string.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            taken = order.time_taken()
            taken_text = f"{taken} tick(s)" if taken is not None else "in progress"
            rider_text = f"R{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"Order #{order.id}: start_tick={order.start_time} "
                f"restaurant=({order.res_pos[0]}, {order.res_pos[1]}) "
                f"customer=({order.cus_pos[0]}, {order.cus_pos[1]}) "
                f"distance={order.distance} time_taken={taken_text} "
                f"status={order.status} rider={rider_text}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render every recorded status change of all riders.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            Multi-line string.
        """
        lines = []
        for rider in riders:
            lines.append(f"R{rider.rider_id} history ({len(rider.log)} event(s)):")
            for entry in rider.log:
                order_text = (f"order #{entry['order_id']}"
                              if entry["order_id"] is not None else "no order")
                lines.append(
                    f"  tick {entry['time']}: {entry['event']} {order_text} "
                    f"at ({entry['x']}, {entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], 'unknown')}"
                )
        return "\n".join(lines) if lines else "No riders yet."

    def render_route_summary(self, rider, restaurant, customer):
        """Describe the planned route for a rider serving one order.

        Args:
            rider: The assigned Rider.
            restaurant: Restaurant grid point (x, y).
            customer: Customer grid point (x, y).

        Returns:
            Multi-line string with speed, distances and estimated ticks.
        """
        pickup = PathPlanner.manhattan(rider.position(), restaurant)
        delivery = PathPlanner.manhattan(restaurant, customer)
        pickup_ticks = PathPlanner.travel_ticks(pickup, rider.speed)
        delivery_ticks = PathPlanner.travel_ticks(delivery, rider.speed)
        return "\n".join([
            f"Route for R{rider.rider_id}: speed {rider.speed} units/tick",
            f"  to restaurant: {pickup} units, about {pickup_ticks} tick(s)",
            f"  to customer:   {delivery} units, about {delivery_ticks} tick(s)",
            f"  total estimate: about {pickup_ticks + delivery_ticks} tick(s) "
            "(queued orders not included)",
        ])
