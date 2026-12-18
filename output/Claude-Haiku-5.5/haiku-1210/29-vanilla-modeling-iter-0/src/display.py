"""Status text formatting and ASCII map visualisation."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

from config import GRID_SIZE
from path_planner import PathPlanner, grid_cell_of, manhattan

Cell = Tuple[int, int]


def _row(gy: int) -> int:
    """Return the canvas row for grid row ``gy`` (y=0 at the bottom)."""
    return 2 * (GRID_SIZE - 1 - gy)


def _col(gx: int) -> int:
    """Return the canvas column for grid column ``gx``."""
    return 2 * gx


class DisplayManager:
    """Renders the map and formats status information.

    Attributes:
        map_symbols: Mapping of element names to ASCII symbols.
    """

    def __init__(self) -> None:
        """Create the display manager with the standard symbol set."""
        self.map_symbols: Dict[str, str] = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }
        self._planner = PathPlanner()

    def render_canvas(self, markers: Dict[Cell, str], route: Optional[Sequence[Cell]] = None) -> str:
        """Render the 8x8 grid as a connected line graph.

        Cells are drawn at even canvas positions, streets between adjacent
        cells, and the route as ``*`` along the connecting segments.

        Args:
            markers: Mapping of grid cell to symbol (R, S, C).
            route: Optional ordered list of grid cells forming a route.

        Returns:
            Multi-line string of the rendered map.
        """
        size = 2 * GRID_SIZE - 1
        sym = self.map_symbols
        canvas = [[" "] * size for _ in range(size)]
        for gy in range(GRID_SIZE):
            for gx in range(GRID_SIZE):
                r, c = _row(gy), _col(gx)
                canvas[r][c] = sym["empty"]
                if gx + 1 < GRID_SIZE:
                    canvas[r][c + 1] = sym["street"]
                if gy + 1 < GRID_SIZE:
                    canvas[r - 1][c] = sym["street"]

        route = list(route or [])
        for a, b in zip(route, route[1:]):
            ra, ca = _row(a[1]), _col(a[0])
            rb, cb = _row(b[1]), _col(b[0])
            canvas[(ra + rb) // 2][(ca + cb) // 2] = sym["route"]
        for gx, gy in route:
            r, c = _row(gy), _col(gx)
            if canvas[r][c] == sym["empty"]:
                canvas[r][c] = sym["route"]

        for (gx, gy), symbol in markers.items():
            canvas[_row(gy)][_col(gx)] = symbol

        lines = ["   " + "".join(str(i // 2) if i % 2 == 0 else " " for i in range(size))]
        for r in range(size):
            if r % 2 == 0:
                label = f"{GRID_SIZE - 1 - r // 2} |"
            else:
                label = "  |"
            lines.append(label + "".join(canvas[r]))
        lines.append("Legend: R rider, S restaurant, C customer, . intersection, "
                     "# street, * route (each cell 100x100 units)")
        return "\n".join(lines)

    def render_map(self, riders: Sequence, orders: Sequence) -> str:
        """Render the current map with riders and active order locations.

        Args:
            riders: Rider objects to show.
            orders: Orders; completed orders are not displayed.

        Returns:
            Rendered map string.
        """
        markers: Dict[Cell, str] = {}
        for order in orders:
            if order.status == "completed":
                continue
            markers[grid_cell_of(*order.restaurant_pos)] = self.map_symbols["restaurant"]
            markers[grid_cell_of(*order.customer_pos)] = self.map_symbols["customer"]
        for rider in riders:
            markers[grid_cell_of(rider.x, rider.y)] = self.map_symbols["rider"]
        return self.render_canvas(markers)

    def render_route(self, rider, order) -> str:
        """Render the route a rider follows to fulfil an order.

        Args:
            rider: Assigned Rider.
            order: The Order being served.

        Returns:
            Multi-line text with the route map, speed and time estimate.
        """
        points = [rider.position, order.restaurant_pos, order.customer_pos]
        route = self._planner.cell_route(points)
        markers = {
            grid_cell_of(*rider.position): self.map_symbols["rider"],
            grid_cell_of(*order.restaurant_pos): self.map_symbols["restaurant"],
            grid_cell_of(*order.customer_pos): self.map_symbols["customer"],
        }
        pickup_distance = manhattan(rider.x, rider.y, *order.restaurant_pos)
        total_distance = pickup_distance + manhattan(*order.restaurant_pos, *order.customer_pos)
        speed = max(1, rider.speed)
        estimated_ticks = math.ceil(total_distance / speed)
        header = (
            f"Route for rider {rider.rider_id}: speed {rider.speed} units/tick, "
            f"route length {total_distance} units, "
            f"estimated time {estimated_ticks} tick(s), "
            f"pickup distance {pickup_distance} units"
        )
        return header + "\n" + self.render_canvas(markers, route)

    def format_status(self, funds: int, riders: Sequence, tick: int) -> str:
        """Format a system snapshot.

        Args:
            funds: Current system funds.
            riders: All riders.
            tick: Current simulated tick.

        Returns:
            Multi-line status text.
        """
        lines: List[str] = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_desc = ", ".join(f"#{o.id}({o.status})" for o in rider.orders) or "none"
            lines.append(
                f"  Rider {rider.rider_id}: position ({rider.x}, {rider.y}), "
                f"status {rider.state_name}, orders {len(rider.orders)} [{order_desc}]"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Format a table of order details.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders."
        lines = [
            "ID  | Start | Restaurant    | Customer      | Distance | Time taken | Rider | Status",
        ]
        for o in orders:
            rider = o.rider_id if o.rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:<3} | {o.start_time:<5} | "
                f"{str(o.restaurant_input):<13} | {str(o.customer_input):<13} | "
                f"{o.distance:>8.1f} | {str(taken):>10} | {str(rider):>5} | {o.status}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: Sequence) -> str:
        """Format the status change history of every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | order {order} | "
                    f"position ({entry['x']}, {entry['y']}) | state {entry['state']}"
                )
        return "\n".join(lines)
