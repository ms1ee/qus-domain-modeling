"""Status display and ASCII map visualization.

Symbols on the compact 8x8 map: ``R`` rider, ``S`` restaurant, ``C`` customer,
``.`` empty cell, ``#`` street cell used by an active route.

The route graph is a 15x15 character canvas where intersections are drawn as
nodes and traversed street segments are drawn as ``#``.
"""

from typing import Dict, Iterable, List, Sequence, Tuple

import grid

STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}


class DisplayManager:
    """Formats status text and renders the ASCII maps."""

    def __init__(self) -> None:
        """Create the display manager with the standard symbol mapping."""
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
        }

    def render_grid_map(self, riders: Iterable) -> str:
        """Render the 8x8 map with riders, active orders and streets.

        Args:
            riders: Riders whose positions and active orders are drawn.

        Returns:
            Multi-line string representing the map (north at the top).
        """
        size = grid.GRID_SIZE
        canvas = [[self.map_symbols["empty"]] * size for _ in range(size)]
        riders = list(riders)
        for rider in riders:
            for order in rider.orders:
                for gx, gy in grid.expand_path_cells([rider.position(), order.res_pos, order.cus_pos]):
                    canvas[gy][gx] = self.map_symbols["street"]
        for rider in riders:
            for order in rider.orders:
                rx, ry = grid.cell_index(order.res_pos[0]), grid.cell_index(order.res_pos[1])
                cx, cy = grid.cell_index(order.cus_pos[0]), grid.cell_index(order.cus_pos[1])
                canvas[ry][rx] = self.map_symbols["restaurant"]
                canvas[cy][cx] = self.map_symbols["customer"]
        for rider in riders:
            gx, gy = grid.cell_index(rider.x), grid.cell_index(rider.y)
            canvas[gy][gx] = self.map_symbols["rider"]

        lines = ["     " + " ".join(str(x) for x in range(size))]
        for gy in reversed(range(size)):
            lines.append(f"y={gy:<2} " + " ".join(canvas[gy]))
        lines.append("Legend: R=Rider S=Restaurant C=Customer .=Empty #=Street")
        return "\n".join(lines)

    def render_route(self, waypoints: Sequence[Tuple[int, int]], markers: Dict[str, Tuple[int, int]]) -> str:
        """Render a route as a connected line-segment graph on an ASCII canvas.

        Intersections are drawn as ``.`` nodes, traversed street segments as
        ``#``, and the given markers (e.g. ``R``, ``S``, ``C``) replace nodes.

        Args:
            waypoints: Ordered route corner points in map units.
            markers: Mapping from symbol to map point.

        Returns:
            Multi-line string of the route graph.
        """
        n = grid.GRID_SIZE
        size = 2 * n - 1
        canvas: List[List[str]] = [[" "] * size for _ in range(size)]
        for gx in range(n):
            for gy in range(n):
                canvas[size - 1 - 2 * gy][2 * gx] = "."
        cells = grid.expand_path_cells(waypoints)
        for a, b in zip(cells, cells[1:]):
            row = size - 1 - (a[1] + b[1])
            col = a[0] + b[0]
            canvas[row][col] = self.map_symbols["street"]
        for symbol, point in markers.items():
            gx, gy = grid.cell_index(point[0]), grid.cell_index(point[1])
            canvas[size - 1 - 2 * gy][2 * gx] = symbol
        lines = ["".join(row).rstrip() for row in canvas]
        lines.append("Legend: R=Rider S=Restaurant C=Customer .=Intersection #=Route segment")
        return "\n".join(lines)

    def format_status(self, funds: int, riders: Sequence, simulated_time: int, active_orders: int) -> str:
        """Build the status snapshot text.

        Args:
            funds: Current system funds.
            riders: Rider list.
            simulated_time: Current tick.
            active_orders: Number of orders not yet delivered.

        Returns:
            Multi-line status text.
        """
        lines = [
            f"Simulated time : {simulated_time} ticks",
            f"System funds   : {funds}",
            f"Active orders  : {active_orders}",
            f"Riders         : {len(riders)}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id:<3} pos=({rider.x},{rider.y}) "
                f"speed={rider.speed} state={STATE_NAMES.get(rider.state, rider.state)} "
                f"orders={order_ids} special_case={rider.special_case}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Build a table of order details.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line text, or a notice when there are no orders.
        """
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            time_taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"Order #{o.id:<3} start={o.start_time:<5} restaurant={o.res_pos} "
                f"customer={o.cus_pos} distance={o.distance:.1f} time_taken={time_taken} "
                f"rider={rider} status={o.status}"
            )
        return "\n".join(lines)

    def format_rider_logs(self, riders: Sequence) -> str:
        """Build the status-change history for all riders.

        Args:
            riders: Riders whose logs should be displayed.

        Returns:
            Multi-line text with one line per recorded status change.
        """
        lines: List[str] = []
        for rider in riders:
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else str(entry["order_id"])
                lines.append(
                    f"t={entry['time']:<5} rider #{rider.rider_id:<3} {entry['event']:<22} "
                    f"order={order:<4} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], entry['state'])}"
                )
        return "\n".join(lines) if lines else "No rider events recorded."
