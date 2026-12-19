"""Status displays and ASCII map visualisation."""

import logging
from typing import Iterable, List, Optional

from rider import STATE_NAMES, Rider

logger = logging.getLogger(__name__)

MAP_CELLS = 17
MAP_UNIT = 50


def _cell_index(value: int) -> int:
    """Map a coordinate (0-800) to a map character index (0-16)."""
    return min(max(int(value), 0) // MAP_UNIT, MAP_CELLS - 1)


class DisplayManager:
    """Produces text output for the command-line interface."""

    def format_welcome(self) -> str:
        """Return the startup banner."""
        return (
            "=== Food Delivery Order Dispatch System ===\n"
            "Type 'help' for commands, 'quit' to exit.\n"
            "Each command advances the simulation by one tick."
        )

    def format_help(self) -> str:
        """Return the command reference."""
        return "\n".join([
            "Commands (shortcut in brackets):",
            "  start [rx ry cx cy]  (s)  Create an order; coordinates 0-1000 (prompted if omitted)",
            "  status               (t)  Funds, riders and their orders",
            "  orders               (o)  All orders with details",
            "  riders               (r)  Rider status change log",
            "  map                  (m)  ASCII map of riders and active orders",
            "  save [file]               Save state to JSON",
            "  load [file]               Load state from JSON",
            "  history                   Show command history ('!!' repeats the last command)",
            "  help                 (h)  Show this help",
            "  quit                 (q)  Exit (also: exit)",
        ])

    def render_map(self, riders: Iterable[Rider] = (), orders: Iterable = (),
                   route: Iterable = ()) -> str:
        """Render the street map as ASCII art.

        Symbols: ``#`` street, ``.`` block interior, ``S`` restaurant,
        ``C`` customer, ``R`` rider, ``*`` planned route. Row and column
        labels are street indices (0-8, one per 100 units).

        Args:
            riders: Riders to draw.
            orders: Orders whose restaurant and customer points are drawn.
            route: Points of a planned route to draw.

        Returns:
            Multi-line string containing the map.
        """
        size = MAP_CELLS
        grid: List[List[str]] = [
            ["#" if (r % 2 == 0 or c % 2 == 0) else "." for c in range(size)]
            for r in range(size)
        ]
        for x, y in route:
            grid[_cell_index(y)][_cell_index(x)] = "*"
        for order in orders:
            rx, ry = order.res_pos
            grid[_cell_index(ry)][_cell_index(rx)] = "S"
            cx, cy = order.cus_pos
            grid[_cell_index(cy)][_cell_index(cx)] = "C"
        for rider in riders:
            grid[_cell_index(rider.y)][_cell_index(rider.x)] = "R"

        header = "    " + " ".join(str(c // 2) if c % 2 == 0 else " " for c in range(size))
        lines = [header]
        for r, row in enumerate(grid):
            label = f"{r // 2:>3} " if r % 2 == 0 else "    "
            lines.append(label + " ".join(row))
        lines.append("Legend: R rider  S restaurant  C customer  # street  * route  . block")
        lines.append("Labels show street index (each step = 100 units).")
        return "\n".join(lines)

    def format_status(self, funds: int, riders: List[Rider]) -> str:
        """Return the system status snapshot.

        Args:
            funds: Current system funds.
            riders: All riders in service.

        Returns:
            Multi-line status text.
        """
        lines = ["=== System Status ===", f"System funds: {funds}", f"Riders: {len(riders)}"]
        for rider in riders:
            active = rider.active_orders()
            lines.append(
                f"  Rider {rider.rider_id}: position ({rider.x}, {rider.y}) | "
                f"status: {rider.state_name} | active orders: {len(active)} | "
                f"orders: {[o.id for o in rider.orders]}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: List) -> str:
        """Return a table of all orders.

        Args:
            orders: Orders to display.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                  f"{'Distance':>9} {'Time':>6} {'Rider':>6} {'Status':>12}")
        lines = ["=== Orders ===", header]
        for o in orders:
            restaurant = f"({o.res_pos[0]},{o.res_pos[1]})"
            customer = f"({o.cus_pos[0]},{o.cus_pos[1]})"
            time_text = str(o.time_taken) if o.time_taken is not None else "-"
            rider_text = str(o.rider_id) if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {restaurant:>12} {customer:>12} "
                f"{o.distance:>9} {time_text:>6} {rider_text:>6} {o.status:>12}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: List[Rider]) -> str:
        """Return the status change history of every rider.

        Args:
            riders: Riders whose logs should be shown.

        Returns:
            Multi-line log text.
        """
        if not riders:
            return "No riders."
        lines = ["=== Rider Status Log ==="]
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_part = (f"order {entry.get('order_id')}"
                              if entry.get("order_id") is not None else "-")
                lines.append(
                    f"  tick {entry.get('tick', 0):>4} | {entry.get('event', ''):<20} | "
                    f"{order_part:<10} | ({entry.get('x')},{entry.get('y')}) | "
                    f"{entry.get('state', '')}"
                )
        return "\n".join(lines)

    def format_start_summary(self, order, rider: Optional[Rider], new_rider: bool,
                             eta: Optional[int]) -> str:
        """Return the summary printed after an order is created.

        Args:
            order: The created order.
            rider: Assigned rider, or None.
            new_rider: Whether a rider was recruited for this order.
            eta: Estimated ticks to delivery, or None.

        Returns:
            Multi-line summary text.
        """
        lines = [
            f"Order {order.id} created.",
            f"Restaurant grid coordinate: ({order.res_pos[0]}, {order.res_pos[1]})",
            f"Customer grid coordinate:   ({order.cus_pos[0]}, {order.cus_pos[1]})",
            f"New rider added: {'yes' if new_rider else 'no'}",
        ]
        if rider is not None:
            lines.append(
                f"Assigned rider: {rider.rider_id} (speed {rider.speed} units/tick)"
            )
            lines.append(f"Estimated time to delivery: {eta} ticks")
            lines.append("Route map (* route, S restaurant, C customer, R rider):")
        else:
            lines.append("No rider is available and funds are insufficient to recruit one.")
            lines.append("The order is pending and will be dispatched when a rider is available.")
        return "\n".join(lines)
