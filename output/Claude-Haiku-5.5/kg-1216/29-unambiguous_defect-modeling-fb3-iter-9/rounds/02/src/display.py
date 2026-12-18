"""Status text rendering and ASCII map visualisation."""

from typing import Any, Iterable, List, Optional, Sequence

from path_planner import (
    CELL_SIZE,
    LATTICE_STEP,
    MAP_SIZE,
    is_cell_center,
    is_street_point,
)


class DisplayManager:
    """Renders the system status, order list, rider log and ASCII map.

    Attributes:
        symbol_rider: Symbol for riders on the map.
        symbol_restaurant: Symbol for restaurants with active orders.
        symbol_customer: Symbol for customers with active orders.
        symbol_street: Symbol for street segments (horizontal/vertical).
        symbol_intersection: Symbol for street intersections.
        symbol_empty: Symbol for empty cell centres.
        symbol_route: Symbol for planned route segments.
    """

    def __init__(self) -> None:
        """Create a display manager with default symbols."""
        self.symbol_rider = "@"
        self.symbol_restaurant = "R"
        self.symbol_customer = "C"
        self.symbol_street = "-"
        self.symbol_intersection = "+"
        self.symbol_empty = "."
        self.symbol_route = "*"

    # ----------------------------------------------------------------- status
    def render_status(self, funds: int, current_tick: int, riders: Sequence[Any]) -> str:
        """Render a snapshot of system funds and every rider.

        Args:
            funds: Current system funds.
            current_tick: Current simulated time.
            riders: All riders.

        Returns:
            Multi-line string.
        """
        lines = [
            "=== System Status ===",
            f"Tick: {current_tick}",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in sorted(riders, key=lambda r: r.rider_id):
            order_ids = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={rider.state_name} speed={rider.speed} "
                f"orders={len(rider.orders)} [{order_ids}]"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Any]) -> str:
        """Render a table of all orders.

        Args:
            orders: All orders.

        Returns:
            Multi-line string.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':<12}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            start = "-" if order.start_time is None else str(order.start_time)
            taken = "-" if order.time_taken is None else str(order.time_taken)
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {start:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>6} {taken:>6} {rider:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Any]) -> str:
        """Render every recorded status change of every rider in time order.

        Args:
            riders: All riders.

        Returns:
            Multi-line string.
        """
        entries = []
        for rider in riders:
            entries.extend(rider.log)
        if not entries:
            return "No rider events recorded."
        entries.sort(key=lambda e: (e["time"], e["rider_id"]))
        lines = ["=== Rider Events ==="]
        for entry in entries:
            order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
            lines.append(
                f"[t={entry['time']:>4}] Rider {entry['rider_id']:>2} | "
                f"{entry['event']:<20} | order {order:>4} | "
                f"pos=({entry['x']}, {entry['y']}) | state={entry['state']} "
                f"({entry['description']})"
            )
        return "\n".join(lines)

    # -------------------------------------------------------------------- map
    def render_map(self, riders: Iterable[Any] = (), orders: Iterable[Any] = (),
                   route: Optional[List[Any]] = None) -> str:
        """Render the 8x8 grid as an ASCII map.

        The canvas has one character per 50-unit lattice step doubled, so each
        street, intersection, cell centre, rider, order endpoint and route
        segment has its own position. Streets are drawn as ``-`` and ``|``,
        intersections as ``+``, empty cell centres as ``.``, restaurants as
        ``R``, customers as ``C``, riders as ``@`` and routes as ``*``.

        Args:
            riders: Riders to display.
            orders: Orders whose restaurant and customer should be marked.
            route: Optional list of waypoints drawn as a connected line.

        Returns:
            Multi-line string including axis labels and a legend.
        """
        steps = MAP_SIZE // LATTICE_STEP
        size = 2 * steps + 1
        canvas = [[" "] * size for _ in range(size)]

        def put(x: int, y: int, symbol: str) -> None:
            canvas[2 * (int(y) // LATTICE_STEP)][2 * (int(x) // LATTICE_STEP)] = symbol

        for j in range(steps + 1):
            for i in range(steps + 1):
                x, y = i * LATTICE_STEP, j * LATTICE_STEP
                if is_cell_center(x, y):
                    put(x, y, self.symbol_empty)
                if not is_street_point(x, y):
                    continue
                if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
                    put(x, y, self.symbol_intersection)
                if i < steps and is_street_point(x + LATTICE_STEP, y):
                    canvas[2 * j][2 * i + 1] = self.symbol_street
                if j < steps and is_street_point(x, y + LATTICE_STEP):
                    canvas[2 * j + 1][2 * i] = "|"

        for order in orders:
            if order.status == "completed":
                continue
            put(order.restaurant_x, order.restaurant_y, self.symbol_restaurant)
            put(order.customer_x, order.customer_y, self.symbol_customer)

        if route:
            points = [(int(p[0]), int(p[1])) for p in route]
            for a, b in zip(points, points[1:]):
                ra, ca = 2 * (a[1] // LATTICE_STEP), 2 * (a[0] // LATTICE_STEP)
                rb, cb = 2 * (b[1] // LATTICE_STEP), 2 * (b[0] // LATTICE_STEP)
                canvas[(ra + rb) // 2][(ca + cb) // 2] = self.symbol_route
            for p in points:
                if is_street_point(*p):
                    put(p[0], p[1], self.symbol_route)

        for rider in riders:
            put(rider.x, rider.y, self.symbol_rider)

        lines = []
        ruler = [" "] * size
        for x in range(0, MAP_SIZE + 1, CELL_SIZE):
            label = str(x)
            start = 2 * (x // LATTICE_STEP) - len(label) // 2
            for offset, char in enumerate(label):
                if 0 <= start + offset < size:
                    ruler[start + offset] = char
        lines.append("     " + "".join(ruler).rstrip())
        for row in range(size):
            y = (row * LATTICE_STEP) // 2
            label = f"{y:>4} " if row % 4 == 0 and y % CELL_SIZE == 0 else "     "
            lines.append(label + "".join(canvas[row]).rstrip())
        lines.append("")
        lines.append("Legend: @ rider  R restaurant  C customer  . empty cell  "
                     "+ intersection  - | street  * route")
        return "\n".join(lines)
