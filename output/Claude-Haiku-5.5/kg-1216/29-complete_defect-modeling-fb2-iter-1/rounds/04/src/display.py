"""Status display and ASCII map rendering."""

from typing import Iterable, List, Sequence

from path_planner import GRID_SIZE, Point, cell_indices, is_street_cell
from rider import STATE_NAMES


class DisplayManager:
    """Renders the map, route graphs, status snapshots and order tables.

    Attributes:
        map_symbols: Mapping of element names to ASCII symbols.
    """

    def __init__(self) -> None:
        """Create the display manager with the standard symbol set."""
        self.map_symbols = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
        }

    def _background(self, grid_x: int, grid_y: int) -> str:
        """Return the background symbol for a cell (street or empty)."""
        if is_street_cell(grid_x, grid_y):
            return self.map_symbols["street"]
        return self.map_symbols["empty"]

    def render_map(self, riders: Iterable, orders: Iterable = ()) -> str:
        """Render the 8x8 ASCII map with riders and active order locations.

        Args:
            riders: Riders to mark with 'R'.
            orders: Orders whose restaurants ('S') and customers ('C') are
                shown while they are not completed.

        Returns:
            Multi-line map string.
        """
        grid = [[self._background(gx, gy) for gx in range(GRID_SIZE)] for gy in range(GRID_SIZE)]
        for order in orders:
            if order.status == "completed":
                continue
            gx, gy = cell_indices(order.restaurant_pos)
            grid[gy][gx] = self.map_symbols["restaurant"]
            gx, gy = cell_indices(order.customer_pos)
            grid[gy][gx] = self.map_symbols["customer"]
        for rider in riders:
            gx, gy = cell_indices(rider.pos)
            grid[gy][gx] = self.map_symbols["rider"]
        lines = [
            "Map (rows: grid y, top = 7; columns: grid x, left = 0)",
            "    " + " ".join(str(gx) for gx in range(GRID_SIZE)),
        ]
        for gy in reversed(range(GRID_SIZE)):
            lines.append(f"{gy} | " + " ".join(grid[gy]))
        lines.append("Legend: R=rider S=restaurant C=customer .=empty #=street")
        return "\n".join(lines)

    @staticmethod
    def _row(grid_y: int) -> int:
        """Return the canvas row used for a grid row (connector rows are odd)."""
        return 2 * (GRID_SIZE - 1 - grid_y)

    def render_route(
        self,
        start: Point,
        waypoints: Sequence[Point],
        restaurant: Point,
        customer: Point,
    ) -> str:
        """Render a route as a connected line graph on the ASCII map.

        Cells are placed on even canvas positions and route segments are drawn
        with '-' and '|' in between, with '+' at turns.

        Args:
            start: Rider starting position ('R').
            waypoints: Ordered waypoints from the start to the customer.
            restaurant: Restaurant point ('S').
            customer: Customer point ('C').

        Returns:
            Multi-line string containing the route graph.
        """
        width = 2 * GRID_SIZE - 1
        canvas = [[" "] * width for _ in range(width)]
        for gy in range(GRID_SIZE):
            for gx in range(GRID_SIZE):
                canvas[self._row(gy)][2 * gx] = self._background(gx, gy)

        points = [start] + list(waypoints)
        for a, b in zip(points, points[1:]):
            ax, ay = cell_indices(a)
            bx, by = cell_indices(b)
            if ay == by and ax != bx:
                row = self._row(ay)
                for col in range(2 * min(ax, bx) + 1, 2 * max(ax, bx)):
                    canvas[row][col] = "-"
            elif ax == bx and ay != by:
                col = 2 * ax
                top = self._row(max(ay, by))
                bottom = self._row(min(ay, by))
                for row in range(top + 1, bottom):
                    canvas[row][col] = "|"

        for point in waypoints:
            if point not in (restaurant, customer):
                gx, gy = cell_indices(point)
                canvas[self._row(gy)][2 * gx] = "+"
        for point, symbol in (
            (restaurant, self.map_symbols["restaurant"]),
            (customer, self.map_symbols["customer"]),
            (start, self.map_symbols["rider"]),
        ):
            gx, gy = cell_indices(point)
            canvas[self._row(gy)][2 * gx] = symbol

        lines = ["  " + "".join(str(c // 2) if c % 2 == 0 else " " for c in range(width))]
        for row_index, row in enumerate(canvas):
            label = str(GRID_SIZE - 1 - row_index // 2) if row_index % 2 == 0 else " "
            lines.append(f"{label} " + "".join(row))
        lines.append("Route legend: R=rider S=restaurant C=customer +=turn -=street |=street")
        return "\n".join(lines)

    def render_status(self, funds: int, tick: int, riders: Sequence) -> str:
        """Render a snapshot of funds, time and every rider.

        Args:
            funds: Current system funds.
            tick: Current simulated tick.
            riders: Riders to describe.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = ", ".join(f"#{order.id}" for order in rider.orders) or "none"
            special = " (straight route)" if rider.special_case else ""
            lines.append(
                f"  Rider #{rider.rider_id}: position ({rider.x},{rider.y}) "
                f"status={rider.state_name} speed={rider.speed} "
                f"orders=[{order_ids}]{special}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders with efficiency data.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table string.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':>11}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            restaurant = f"({order.restaurant_x},{order.restaurant_y})"
            customer = f"({order.customer_x},{order.customer_y})"
            taken = str(order.time_taken) if order.time_taken is not None else "-"
            rider = str(order.rider_id) if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{order.distance:>9.1f} {taken:>6} {rider:>6} {order.status:>11}"
            )
        return "\n".join(lines)

    def render_rider_logs(self, riders: Sequence) -> str:
        """Render the status-change log of every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = f"order #{entry['order_id']}" if entry["order_id"] is not None else "-"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | {order:<12} | "
                    f"pos ({entry['x']},{entry['y']}) | {state}"
                )
        return "\n".join(lines)
