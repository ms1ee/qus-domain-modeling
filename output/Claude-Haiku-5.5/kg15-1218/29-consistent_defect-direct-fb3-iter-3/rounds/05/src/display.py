"""Status displays and ASCII map visualisation.

The map covers the 800x800 unit area sampled every 50 units, giving a
17x17 character grid of 9x9 grid intersections with street lines between
them.  Symbols:
    R = rider, S = restaurant, C = customer,
    # = street, . = empty space, * = planned route.
"""

from typing import List, Optional, Sequence

import globalvar
from order_model import MAP_MAX, STATUS_COMPLETED
from path_planner import PathPlanner
from rider import Rider

STEP = 50
CELLS = MAP_MAX // STEP + 1


def _to_cell(value: int) -> int:
    """Map a coordinate to its character-grid index (nearest sample)."""
    return min(max((int(value) + STEP // 2) // STEP, 0), CELLS - 1)


class DisplayManager:
    """Produces text output for the command-line interface."""

    def status_text(self) -> str:
        """Return a summary of funds, clock, riders and pending orders."""
        funds = globalvar.get_value("funds", 0)
        tick = globalvar.get_value("tick", 0)
        riders = globalvar.get_value("riders") or []
        orders = globalvar.get_value("orders") or []
        pending = sum(1 for o in orders if o.status == "pending")
        lines = [
            f"System funds: {funds}",
            f"Tick: {tick}",
            f"Riders: {len(riders)}",
            f"Pending orders: {pending}",
        ]
        for rider in riders:
            lines.append(self.rider_line(rider))
        return "\n".join(lines)

    @staticmethod
    def rider_line(rider: Rider) -> str:
        """Return a one-line description of ``rider``."""
        active = [o.id for o in rider.active_orders()]
        return (
            f"  Rider #{rider.rider_id} | location ({rider.x},{rider.y}) | "
            f"status: {rider.state_name} | active orders: {active} | "
            f"total orders: {len(rider.orders)} | special: {rider.special_case}"
        )

    @staticmethod
    def orders_text() -> str:
        """Return a table of all orders with timing and distance details."""
        orders = globalvar.get_value("orders") or []
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
            f"{'Dist':>6} {'Time':>6} {'Rider':>6} {'Status':>10}"
        )
        lines = [header, "-" * len(header)]
        for o in orders:
            time_taken = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_tick:>6} {str(o.restaurant):>12} "
                f"{str(o.customer):>12} {o.distance:>6} {str(time_taken):>6} "
                f"{str(rider):>6} {o.status:>10}"
            )
        return "\n".join(lines)

    @staticmethod
    def riders_log_text() -> str:
        """Return every recorded status change of every rider."""
        riders = globalvar.get_value("riders") or []
        if not riders:
            return "No riders yet."
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            for entry in rider.history:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  [tick {entry['tick']:>4}] {entry['event']:<22} "
                    f"order={order} at ({entry['x']},{entry['y']}) "
                    f"state={entry['state']}"
                )
        return "\n".join(lines)

    def render_map(
        self,
        route: Optional[Sequence[tuple]] = None,
        rider: Optional[Rider] = None,
    ) -> str:
        """Render the ASCII map with riders, active orders and an optional route.

        Args:
            route: Sampled route points to draw as ``*``.
            rider: Rider to highlight (drawn as ``R`` with the rest of the riders).

        Returns:
            Multi-line string of the map.
        """
        grid = [
            [
                "#" if PathPlanner.is_street(c * STEP, r * STEP) else "."
                for c in range(CELLS)
            ]
            for r in range(CELLS)
        ]

        for x, y in route or []:
            row, col = _to_cell(y), _to_cell(x)
            if grid[row][col] in ".#":
                grid[row][col] = "*"

        orders = globalvar.get_value("orders") or []
        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            rx, ry = order.restaurant
            cx, cy = order.customer
            grid[_to_cell(ry)][_to_cell(rx)] = "S"
            grid[_to_cell(cy)][_to_cell(cx)] = "C"

        riders = list(globalvar.get_value("riders") or [])
        if rider is not None and rider not in riders:
            riders.append(rider)
        for r in riders:
            grid[_to_cell(r.y)][_to_cell(r.x)] = "R"

        header_chars = [str(c // 2) if c % 2 == 0 else " " for c in range(CELLS)]
        lines = ["     " + " ".join(header_chars)]
        for row_index, row in enumerate(grid):
            label = f"{row_index * STEP:>4} " if row_index % 2 == 0 else "     "
            lines.append(label + " ".join(row))
        lines.append(
            "Legend: R rider  S restaurant  C customer  # street  "
            ". empty  * route"
        )
        lines.append("Axes: column/row labels are in hundreds of units (0-8).")
        return "\n".join(lines)
