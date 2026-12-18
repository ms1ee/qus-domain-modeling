"""Display manager: status panels, tables, logs and ASCII map rendering."""

import math

from config import (CELL_SIZE, LATTICE_STEP, MAP_SIZE, RIDER_STATE_NAMES)
from grid_map import is_cell_center_point
from order_model import ORDER_STATUS_COMPLETED
from path_planner import route_length


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def _trace(points):
    """Expand a waypoint list so every lattice point along it is included.

    Args:
        points: Ordered waypoints.

    Returns:
        list[tuple[int, int]]: Lattice points along the polyline.
    """
    traced = []
    previous = None
    for point in points:
        if previous is not None:
            dx = point[0] - previous[0]
            dy = point[1] - previous[1]
            steps = max(abs(dx), abs(dy)) // LATTICE_STEP
            for k in range(1, steps):
                traced.append((
                    previous[0] + _sign(dx) * min(abs(dx), k * LATTICE_STEP),
                    previous[1] + _sign(dy) * min(abs(dy), k * LATTICE_STEP),
                ))
        traced.append((int(point[0]), int(point[1])))
        previous = point
    return traced


class DisplayManager:
    """Renders simulation state as text for the command line.

    Attributes:
        map_symbols: Mapping of element names to single-character symbols.
    """

    DEFAULT_SYMBOLS = {
        "intersection": "+",
        "street_h": "-",
        "street_v": "|",
        "empty": ".",
        "restaurant": "M",
        "customer": "C",
        "rider": "@",
        "route": "*",
    }

    def __init__(self, map_symbols=None):
        """Create a display manager.

        Args:
            map_symbols: Optional symbol overrides.
        """
        self.map_symbols = dict(self.DEFAULT_SYMBOLS)
        if map_symbols:
            self.map_symbols.update(map_symbols)

    @staticmethod
    def _index(value, side):
        """Map a coordinate to a map grid index, rounding to the nearest lattice point."""
        index = (int(value) + LATTICE_STEP // 2) // LATTICE_STEP
        return max(0, min(side - 1, index))

    def render_map(self, riders=(), orders=(), route=None):
        """Render the 8x8 grid as an ASCII map.

        Legend: ``+`` intersection, ``-``/``|`` street, ``.`` empty cell centre,
        ``M`` restaurant, ``C`` customer, ``@`` rider, ``*`` route.
        Labels show y values in units and x values in hundreds.

        Args:
            riders: Riders to plot.
            orders: Orders whose restaurant/customer spots are plotted.
            route: Optional list of waypoints drawn as a connected line.

        Returns:
            str: Multi-line map.
        """
        side = MAP_SIZE // LATTICE_STEP + 1
        symbols = self.map_symbols
        grid = [[" "] * side for _ in range(side)]
        for i in range(side):
            for j in range(side):
                x = i * LATTICE_STEP
                y = j * LATTICE_STEP
                if is_cell_center_point(x, y):
                    symbol = symbols["empty"]
                elif x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
                    symbol = symbols["intersection"]
                elif y % CELL_SIZE == 0:
                    symbol = symbols["street_h"]
                else:
                    symbol = symbols["street_v"]
                grid[j][i] = symbol

        if route:
            for x, y in _trace(route):
                grid[self._index(y, side)][self._index(x, side)] = symbols["route"]

        for order in orders:
            if order.status == ORDER_STATUS_COMPLETED:
                continue
            rx, ry = order.restaurant_pos
            cx, cy = order.customer_pos
            grid[self._index(ry, side)][self._index(rx, side)] = symbols["restaurant"]
            grid[self._index(cy, side)][self._index(cx, side)] = symbols["customer"]

        for rider in riders:
            grid[self._index(rider.y, side)][self._index(rider.x, side)] = symbols["rider"]

        header = "     " + "".join(
            (str((i * LATTICE_STEP) // CELL_SIZE) if (i * LATTICE_STEP) % CELL_SIZE == 0 else " ") + " "
            for i in range(side))
        lines = [header]
        for j in reversed(range(side)):
            y = j * LATTICE_STEP
            label = f"{y:>4} " if y % CELL_SIZE == 0 else "     "
            lines.append(label + "".join(symbol + " " for symbol in grid[j]).rstrip())
        lines.append("Legend: + intersection  - |  street  . cell centre  "
                     "M restaurant  C customer  @ rider  * route")
        return "\n".join(lines)

    def render_status(self, system):
        """Render the system snapshot: funds, fleet and rider details.

        Args:
            system: The SystemManager instance.

        Returns:
            str: Status report.
        """
        riders = system.riders
        lines = [
            f"=== System status (tick {system.current_tick}) ===",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)} / max {system.max_riders} "
            f"(recruitment cost {system.recruitment_cost})",
            f"Active orders: {len(system.order_manager.active_orders())}",
        ]
        if not riders:
            lines.append("No riders on duty.")
        for rider in riders:
            order_text = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"Rider #{rider.rider_id}: position ({rider.x}, {rider.y}) | "
                f"state: {rider.state_name} | speed {rider.speed} | "
                f"orders: {len(rider.orders)} [{order_text}]")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders: Iterable of Order objects.

        Returns:
            str: Order table.
        """
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = ["ID   Start  Restaurant  Customer    Distance  Taken  Rider  Status"]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:<4} {o.start_time:<6} {str(o.restaurant_pos):<11} "
                f"{str(o.customer_pos):<11} {o.distance:<9.1f} {taken:<6} "
                f"{rider:<6} {o.status}")
        return "\n".join(lines)

    def render_rider_logs(self, riders):
        """Render all recorded rider status changes in chronological order.

        Args:
            riders: Iterable of Rider objects.

        Returns:
            str: Chronological event log.
        """
        entries = []
        for rider in riders:
            for entry in rider.log:
                entries.append((entry["tick"], rider.rider_id, entry))
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda item: (item[0], item[1]))
        lines = []
        for tick, rider_id, entry in entries:
            order_text = "-" if entry["order_id"] is None else str(entry["order_id"])
            state = RIDER_STATE_NAMES.get(entry["state"], "unknown")
            lines.append(
                f"[tick {tick:>5}] Rider #{rider_id:<3} {entry['event']:<20} "
                f"order {order_text:<5} pos ({entry['x']}, {entry['y']}) state={state}")
        return "\n".join(lines)

    def render_order_result(self, order, rider, route, new_rider):
        """Render the response to a successful ``start`` command.

        Args:
            order: The newly created order.
            rider: The assigned rider.
            route: Planned waypoints from the rider's position through the
                restaurant to the customer.
            new_rider: Whether a rider was recruited for this order.

        Returns:
            str: Confirmation text with route map.
        """
        distance = route_length(route) if route else 0
        ticks = math.ceil(distance / rider.speed) if rider.speed else 0
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant grid position: {order.restaurant_pos}",
            f"Customer grid position: {order.customer_pos}",
            f"New rider recruited: {'yes' if new_rider else 'no'}",
            f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"state: {rider.state_name}, speed: {rider.speed} units/tick, "
            f"queued orders: {len(rider.orders) - 1}",
            f"Estimated route: {distance} units, about {ticks} ticks.",
            "Route map:",
            self.render_map([rider], [order], route),
        ]
        return "\n".join(lines)

    def render_help(self):
        """Return the command reference text.

        Returns:
            str: Help text.
        """
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  Submit an order (restaurant, then customer; 0-800)",
            "  status (st)          Funds, riders and their orders",
            "  orders (o)           All order details",
            "  riders (r)           Rider status-change log",
            "  map (m)              ASCII map with riders and open orders",
            "  tick [n] (t)         Advance the simulation n ticks",
            "  save [path]          Save state to JSON",
            "  load [path]          Load state from JSON",
            "  check                Run system consistency checks",
            "  history (hist)       Show command history",
            "  !! / !n              Repeat last / n-th command",
            "  help (h, ?)          Show this help",
            "  quit (q) / exit (x)  Leave the simulator",
            "Each command input advances the simulation by one tick.",
        ])
