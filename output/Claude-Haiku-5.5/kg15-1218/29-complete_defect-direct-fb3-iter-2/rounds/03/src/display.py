"""Status display and ASCII map visualisation."""

import math
from typing import Any, Iterable, List, Optional, Sequence, Tuple

import globalvar
from order_model import CELL_SIZE, GRID_SIZE, ORDER_STATUS_COMPLETED, Order
from rider import STATE_NAMES, Rider

Point = Tuple[int, int]
Cell = Tuple[int, int]

SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"

_PRIORITY = {SYMBOL_EMPTY: 0, SYMBOL_CUSTOMER: 1, SYMBOL_RESTAURANT: 2, SYMBOL_RIDER: 3}


def _fmt_pos(pos: Sequence[int]) -> str:
    """Format a coordinate pair as ``(x,y)``."""
    return f"({pos[0]},{pos[1]})"


class DisplayManager:
    """Renders the system status, order table, rider logs and ASCII map.

    The ASCII map is a 15x15 character canvas: the 8x8 grid cells sit on
    even rows and columns (``.``, ``S``, ``C``, ``R``), while the odd
    positions between two adjacent cells are street segments (``#``) drawn
    where a route passes.
    """

    def __init__(self) -> None:
        """Create a display manager with no internal state."""
        self._canvas_size = 2 * GRID_SIZE - 1

    # ------------------------------------------------------------------
    # Coordinate helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _to_cell(point: Sequence[int]) -> Cell:
        """Map a (possibly off-centre) position to the nearest grid cell."""
        gx = math.floor((point[0] - CELL_SIZE // 2) / CELL_SIZE + 0.5)
        gy = math.floor((point[1] - CELL_SIZE // 2) / CELL_SIZE + 0.5)
        return (min(max(gx, 0), GRID_SIZE - 1), min(max(gy, 0), GRID_SIZE - 1))

    def _canvas_pos(self, cell: Cell) -> Tuple[int, int]:
        """Return the canvas (row, column) of a grid cell."""
        gx, gy = cell
        return 2 * (GRID_SIZE - 1 - gy), 2 * gx

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    def render_map(self, riders: Optional[Iterable[Rider]] = None,
                   orders: Optional[Iterable[Order]] = None,
                   routes: Optional[Sequence[Sequence[Point]]] = None) -> str:
        """Render the ASCII map.

        Args:
            riders: Riders to show; defaults to all riders in the system.
            orders: Orders to show (completed orders are hidden); defaults to
                all orders in the system.
            routes: Optional polylines to draw as streets. Each polyline is a
                sequence of points in travel order.

        Returns:
            Multi-line string containing the map and a legend.
        """
        if riders is None:
            riders = globalvar.get_value("riders", []) or []
        if orders is None:
            orders = globalvar.get_value("orders", []) or []

        size = self._canvas_size
        canvas = [[" "] * size for _ in range(size)]
        for gy in range(GRID_SIZE):
            for gx in range(GRID_SIZE):
                row, col = self._canvas_pos((gx, gy))
                canvas[row][col] = SYMBOL_EMPTY

        for polyline in routes or []:
            previous: Optional[Cell] = None
            for point in polyline:
                cell = self._to_cell(point)
                if previous is not None and previous != cell:
                    row1, col1 = self._canvas_pos(previous)
                    row2, col2 = self._canvas_pos(cell)
                    canvas[(row1 + row2) // 2][(col1 + col2) // 2] = SYMBOL_STREET
                previous = cell

        marks = {}

        def mark(cell: Cell, symbol: str) -> None:
            current = marks.get(cell)
            if current is None or _PRIORITY[symbol] > _PRIORITY[current]:
                marks[cell] = symbol

        for order in orders:
            if order.status == ORDER_STATUS_COMPLETED:
                continue
            mark(self._to_cell(order.res_pos), SYMBOL_RESTAURANT)
            mark(self._to_cell(order.cus_pos), SYMBOL_CUSTOMER)
        for rider in riders:
            mark(self._to_cell(rider.position), SYMBOL_RIDER)

        for cell, symbol in marks.items():
            row, col = self._canvas_pos(cell)
            canvas[row][col] = symbol

        lines = ["Map (x: 0-800, y: 0-800, 8x8 cells of 100 units)"]
        for r in range(size):
            if r % 2 == 0:
                gy = GRID_SIZE - 1 - r // 2
                label = f"{gy * CELL_SIZE + CELL_SIZE // 2:>4} "
            else:
                label = "     "
            lines.append(label + "".join(canvas[r]))
        lines.append("Legend: R=rider S=restaurant C=customer .=cell #=street")
        lines.append("Columns left->right: x=50..750 | Rows top->bottom: y=750..50")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    def render_status(self, tick: int, funds: int, riders: Sequence[Rider],
                      pending_count: int, completed_count: int) -> str:
        """Render a snapshot of the system state.

        Args:
            tick: Current simulated tick.
            funds: Current fund balance.
            riders: All riders in the system.
            pending_count: Number of unassigned orders.
            completed_count: Number of completed orders.

        Returns:
            Multi-line status report.
        """
        lines = [
            "=== System Status ===",
            f"Tick: {tick}",
            f"Funds: {funds}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending_count} | Completed orders: {completed_count}",
        ]
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id} | state: {rider.state_name} "
                f"({rider.state}) | pos: {_fmt_pos(rider.position)} | "
                f"speed: {rider.speed} | orders: {order_ids} | "
                f"special_case: {rider.special_case}"
            )
        return "\n".join(lines)

    def render_orders(self, orders: Sequence[Order]) -> str:
        """Render a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':<12}")
        lines = ["=== Orders ===", header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken()
            rider = "-" if order.rider_id is None else str(order.rider_id)
            lines.append(
                f"{order.id:>4} {order.start_tick:>6} "
                f"{_fmt_pos(order.restaurant_raw):>12} "
                f"{_fmt_pos(order.customer_raw):>12} "
                f"{order.distance:>6} "
                f"{('-' if taken is None else str(taken)):>6} "
                f"{rider:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence[Rider]) -> str:
        """Render every recorded status change for every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log report.
        """
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider Status Log ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (speed {rider.speed}):")
            for entry in rider.log:
                order_text = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<20} "
                    f"order={order_text:<6} pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)
