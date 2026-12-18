"""Display manager: ASCII maps, route graphs, status and order tables."""

from typing import Iterable, List, Optional

from order_model import Order
from path_planner import Grid, cell_index


class DisplayManager:
    """Renders the simulation state as plain text.

    Symbols: ``R`` rider, ``S`` restaurant, ``C`` customer, ``.`` empty
    block cell, ``#`` street cell.
    """

    symbol_rider = "R"
    symbol_restaurant = "S"
    symbol_customer = "C"
    symbol_empty = "."
    symbol_street = "#"

    def __init__(self, grid: Optional[Grid] = None) -> None:
        """Create a display bound to a grid.

        Args:
            grid: Grid to render; a default 8x8 grid is used if omitted.
        """
        self.grid = grid or Grid()

    def _base_rows(self) -> List[List[str]]:
        """Return the empty map as rows indexed ``[gy][gx]``."""
        rows = []
        for gy in range(self.grid.height):
            row = []
            for gx in range(self.grid.width):
                cell = self.grid.get_cell(gx, gy)
                row.append(
                    self.symbol_street if cell.is_street else self.symbol_empty
                )
            rows.append(row)
        return rows

    def _place(self, rows: List[List[str]], x: int, y: int, symbol: str) -> None:
        """Place a symbol at the grid cell containing map point ``(x, y)``."""
        rows[cell_index(y)][cell_index(x)] = symbol

    def render_map(
        self, riders: Iterable, orders: Iterable[Order] = ()
    ) -> str:
        """Render the 8x8 map with riders and open order locations.

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant (S) and customer (C) cells
                should be shown; completed orders are skipped.

        Returns:
            Multi-line string.
        """
        rows = self._base_rows()
        for order in orders:
            if order.status == "completed":
                continue
            self._place(rows, order.restaurant_x, order.restaurant_y,
                        self.symbol_restaurant)
            self._place(rows, order.customer_x, order.customer_y,
                        self.symbol_customer)
        for rider in riders:
            self._place(rows, rider.x, rider.y, self.symbol_rider)
        lines = ["    " + " ".join(str(gx) for gx in range(self.grid.width))]
        for gy in reversed(range(self.grid.height)):
            lines.append(f"{gy} | " + " ".join(rows[gy]))
        lines.append(
            "Legend: R=rider S=restaurant C=customer .=block #=street"
        )
        return "\n".join(lines)

    def render_route(self, rider, order: Optional[Order] = None) -> str:
        """Render the rider's travelled route as a connected line graph.

        Grid cells become nodes at even canvas positions; travelled
        segments are drawn with ``-`` (horizontal) and ``|`` (vertical).

        Args:
            rider: Rider whose trail is drawn.
            order: Optional order whose restaurant and customer are marked.

        Returns:
            Multi-line string.
        """
        width, height = self.grid.width, self.grid.height
        canvas_w, canvas_h = 2 * width - 1, 2 * height - 1
        canvas = [[" "] * canvas_w for _ in range(canvas_h)]
        for cell in self.grid.cells():
            canvas[2 * cell.grid_y][2 * cell.grid_x] = (
                self.symbol_street if cell.is_street else self.symbol_empty
            )

        points = []
        for x, y in rider.trail:
            point = (cell_index(x), cell_index(y))
            if not points or points[-1] != point:
                points.append(point)
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            if ax == bx:
                canvas[ay + by][2 * ax] = "|"
            elif ay == by:
                canvas[2 * ay][ax + bx] = "-"

        if order is not None:
            self._mark_node(canvas, order.restaurant_x, order.restaurant_y,
                            self.symbol_restaurant)
            self._mark_node(canvas, order.customer_x, order.customer_y,
                            self.symbol_customer)
        self._mark_node(canvas, rider.x, rider.y, self.symbol_rider)

        header = [" "] * canvas_w
        for gx in range(width):
            header[2 * gx] = str(gx)
        lines = [
            f"Route of rider #{rider.rider_id} "
            f"(speed {rider.speed} units/tick)",
            "  " + "".join(header),
        ]
        for row in reversed(range(canvas_h)):
            label = str(row // 2) if row % 2 == 0 else " "
            lines.append(f"{label} " + "".join(canvas[row]))
        lines.append(
            "Legend: S=restaurant C=customer R=rider -/| travelled route"
        )
        return "\n".join(lines)

    def _mark_node(self, canvas, x: int, y: int, symbol: str) -> None:
        """Mark a grid node on a route canvas."""
        canvas[2 * cell_index(y)][2 * cell_index(x)] = symbol

    def render_status(self, system) -> str:
        """Render the system snapshot: funds, riders, and the map.

        Args:
            system: The ``SystemManager`` instance.
        """
        active = system.order_manager.active_orders()
        lines = [
            f"System funds: {system.funds}",
            f"Simulated tick: {system.current_tick}",
            f"Riders: {len(system.riders)}",
            f"Active orders: {len(active)}",
            f"Pending (unassigned) orders: {len(system.order_manager.pending)}",
        ]
        names = {0: "idle", 1: "picking up", 2: "delivering"}
        for rider in system.riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: state={names.get(rider.state)}"
                f" pos=({rider.x},{rider.y}) speed={rider.speed}"
                f" special_case={rider.special_case} orders={order_ids}"
            )
        lines.append(self.render_map(system.riders, active))
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Order]) -> str:
        """Render a table of order details.

        Args:
            orders: Orders to display.
        """
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':<11}"
        )
        lines = [header, "-" * len(header)]
        count = 0
        for order in orders:
            count += 1
            time_text = "-" if order.time_taken is None else str(order.time_taken)
            rider_text = "-" if order.rider_id is None else f"#{order.rider_id}"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str((order.restaurant_x, order.restaurant_y)):>12} "
                f"{str((order.customer_x, order.customer_y)):>12} "
                f"{order.distance:>9.1f} {time_text:>6} {rider_text:>6} "
                f"{order.status:<11}"
            )
        if count == 0:
            lines.append("No orders yet.")
        return "\n".join(lines)

    def render_rider_logs(self, riders: Iterable) -> str:
        """Render every recorded status change for all riders.

        Args:
            riders: Riders whose logs are displayed.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (
                    "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                )
                lines.append(
                    f"  [tick {entry['tick']}] {entry['event']} "
                    f"order={order_text} at ({entry['x']},{entry['y']}) "
                    f"{entry['description']}"
                )
        return "\n".join(lines) if lines else "No riders."
