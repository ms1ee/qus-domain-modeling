"""Text rendering: ASCII map, status, order table, rider logs and routes.

Map scale: one character per 50 units. Cell index labels appear at cell
centres. Symbols:
    +   street intersection          -   horizontal street
    |   vertical street              (blank) cell interior
    R   restaurant                   C   customer
    0-9 rider (rider_id mod 10)      *   planned route
"""

import math
from typing import Iterable, List, Optional, Sequence

from order_model import STATUS_COMPLETED
from pathplanner import GRID_SIZE, STREET_STEP, Point


class DisplayManager:
    """Builds human-readable text for every command output."""

    SYMBOL_ROUTE = "*"
    SYMBOL_RESTAURANT = "R"
    SYMBOL_CUSTOMER = "C"

    # ------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------
    @staticmethod
    def _base_symbol(i: int, j: int) -> str:
        """Return the static map symbol at lattice indices (i, j)."""
        even_i = i % 2 == 0
        even_j = j % 2 == 0
        if even_i and even_j:
            return "+"
        if not even_i and not even_j:
            return " "
        if not even_i and even_j:
            return "-"
        return "|"

    def render_map(
        self,
        riders: Optional[Iterable] = None,
        orders: Optional[Iterable] = None,
        route: Optional[Sequence[Point]] = None,
    ) -> str:
        """Render the 8x8 grid as ASCII.

        Args:
            riders: Riders to draw at their current positions.
            orders: Orders whose restaurant (R) and customer (C) cells are
                drawn. Completed orders are skipped.
            route: Route points drawn with ``*``.

        Returns:
            A multi-line string.
        """
        size = GRID_SIZE // STREET_STEP + 1
        canvas = [
            [self._base_symbol(i, j) for i in range(size)] for j in range(size)
        ]
        for x, y in route or []:
            canvas[y // STREET_STEP][x // STREET_STEP] = self.SYMBOL_ROUTE
        for order in orders or []:
            if order.status == STATUS_COMPLETED:
                continue
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[ry // STREET_STEP][rx // STREET_STEP] = self.SYMBOL_RESTAURANT
            canvas[cy // STREET_STEP][cx // STREET_STEP] = self.SYMBOL_CUSTOMER
        for rider in riders or []:
            canvas[rider.y // STREET_STEP][rider.x // STREET_STEP] = str(
                rider.rider_id % 10
            )

        header = "   " + " ".join(
            str(i // 2) if i % 2 else " " for i in range(size)
        )
        lines = [header]
        for j in range(size):
            label = str(j // 2) if j % 2 else " "
            lines.append(f"{label} " + " ".join(canvas[j]))
        lines.append(
            "Legend: + intersection, - | streets, R restaurant, "
            "C customer, 0-9 rider id, * route"
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Text reports
    # ------------------------------------------------------------------
    @staticmethod
    def format_cell(point: Point) -> str:
        """Return a readable description of a grid location."""
        x, y = point
        return f"({x},{y}) cell[col={x // 100}, row={y // 100}]"

    def render_order_confirmation(self, order, rider, added: bool) -> str:
        """Describe a newly accepted order and its assigned rider."""
        lines = [
            f"Order #{order.id} accepted.",
            f"  Restaurant: {self.format_cell(order.res_pos)}",
            f"  Customer:   {self.format_cell(order.cus_pos)}",
            f"  Assigned rider: #{rider.rider_id} "
            f"(new rider added: {'yes' if added else 'no'})",
        ]
        return "\n".join(lines)

    def render_route(self, rider, order) -> str:
        """Render route details and the route map for a dispatched order."""
        eta = math.ceil(order.distance / rider.speed) if rider.speed else 0
        lines = [
            f"Route for rider #{rider.rider_id} "
            f"(state: {rider.state_name}, position: ({rider.x},{rider.y})):",
            f"  Speed: {rider.speed} units/tick",
            f"  Route distance: {order.distance} units",
            f"  Estimated time: {eta} ticks",
            self.render_map(
                riders=[rider], orders=[order], route=order.route
            ),
        ]
        return "\n".join(lines)

    def render_status(self, tick: int, funds: int, riders: Sequence,
                      issues: Sequence[str]) -> str:
        """Render the system snapshot: funds, riders, and orders in hand."""
        lines = [
            f"Tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if riders:
            lines.append(
                f"{'ID':>4} {'Position':>12} {'Speed':>6} "
                f"{'State':<12} {'Orders':>6}  Order IDs"
            )
            for rider in riders:
                order_ids = ", ".join(str(o.id) for o in rider.orders) or "-"
                lines.append(
                    f"{rider.rider_id:>4} "
                    f"{f'({rider.x},{rider.y})':>12} "
                    f"{rider.speed:>6} {rider.state_name:<12} "
                    f"{len(rider.orders):>6}  {order_ids}"
                )
        if issues:
            lines.append("Consistency issues:")
            lines.extend(f"  - {issue}" for issue in issues)
        else:
            lines.append("Consistency check: OK")
        return "\n".join(lines)

    def render_orders(self, orders: Sequence) -> str:
        """Render a table of all orders with timing and efficiency data."""
        if not orders:
            return "No orders yet."
        lines = [
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Time':>6} {'Eff':>6} {'Rider':>6} {'Status':<12}"
        ]
        for order in orders:
            time_taken = order.time_taken
            efficiency = order.efficiency
            rider = f"#{order.rider_id}" if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.created_tick:>6} "
                f"{f'({order.res_pos[0]},{order.res_pos[1]})':>12} "
                f"{f'({order.cus_pos[0]},{order.cus_pos[1]})':>12} "
                f"{order.distance:>6} "
                f"{(str(time_taken) if time_taken is not None else '-'):>6} "
                f"{(str(efficiency) if efficiency is not None else '-'):>6} "
                f"{rider:>6} {order.status:<12}"
            )
        return "\n".join(lines)

    def render_rider_log(self, riders: Sequence) -> str:
        """Render every recorded status change for all riders."""
        if not riders:
            return "No riders in the system."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_id = (
                    entry["order_id"] if entry["order_id"] is not None else "-"
                )
                state_name = {0: "idle", 1: "picking_up", 2: "delivering"}.get(
                    entry["state"], "unknown"
                )
                lines.append(
                    f"  t={entry['time']:>4} {entry['event']:<20} "
                    f"order={order_id:<4} pos=({entry['x']},{entry['y']}) "
                    f"state={state_name}"
                )
        return "\n".join(lines)

    @staticmethod
    def render_help() -> str:
        """Return the command reference shown by the help command."""
        return "\n".join(
            [
                "Commands:",
                "  start [rx ry cx cy]  Create an order (restaurant, customer).",
                "                       Prompts for the four values if omitted.",
                "  status (st)          System funds, riders and their state.",
                "  orders (o)           All orders with timing data.",
                "  riders (r)           Event log for every rider.",
                "  map (m)              ASCII map with riders and orders.",
                "  save [path]          Save a JSON snapshot of the system.",
                "  history              Show previously entered commands.",
                "  help (h, ?)          Show this help.",
                "  quit (q) / exit (e)  Leave the program.",
                "Shortcuts: !! repeats the last command. Each command advances",
                "the simulation by one tick. Coordinates range from 0 to 800.",
            ]
        )
