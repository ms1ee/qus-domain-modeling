"""Status display and ASCII map visualisation."""

from typing import Optional

from globalvar import get_value
from grid_map import GRID_DIMENSION, cell_index, is_street_col, is_street_row
from order_model import Order
from rider import STATE_NAMES


class DisplayManager:
    """Renders status reports, order tables, rider logs and the ASCII map."""

    def __init__(self, system) -> None:
        """Attach the display to a SystemManager.

        Args:
            system: The SystemManager whose state is displayed.
        """
        self.system = system
        self.map_symbols = {
            "rider": "R",
            "restaurant": "S",
            "customer": "C",
            "empty": ".",
            "street": "#",
            "route": "*",
        }

    def render_map(self, focus_order: Optional[Order] = None) -> str:
        """Render the 8x8 ASCII map.

        Symbols: R rider, S restaurant, C customer, '.' empty cell,
        '#' street cell, '*' route travelled by the focus order.

        Args:
            focus_order: Optional order whose route and endpoints are drawn.

        Returns:
            A multi-line string.
        """
        dim = GRID_DIMENSION
        canvas = [[None] * dim for _ in range(dim)]
        for r in range(dim):
            for c in range(dim):
                street = is_street_row(r) or is_street_col(c)
                canvas[r][c] = self.map_symbols["street" if street else "empty"]

        if focus_order is not None:
            for x, y in focus_order.trace:
                r, c = cell_index(y), cell_index(x)
                if canvas[r][c] in (self.map_symbols["street"], self.map_symbols["empty"]):
                    canvas[r][c] = self.map_symbols["route"]

        shown = [o for o in self.system.orders if o.status not in ("completed", "cancelled")]
        if focus_order is not None and focus_order not in shown:
            shown.append(focus_order)
        for order in shown:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            canvas[cell_index(ry)][cell_index(rx)] = self.map_symbols["restaurant"]
            canvas[cell_index(cy)][cell_index(cx)] = self.map_symbols["customer"]

        for rider in self.system.riders:
            canvas[cell_index(rider.y)][cell_index(rider.x)] = self.map_symbols["rider"]

        lines = ["    " + " ".join(str(c) for c in range(dim)), "y\\x"]
        lines = ["    " + " ".join(str(c) for c in range(dim))]
        for r in range(dim):
            lines.append(f"{r:>3} " + " ".join(canvas[r]))
        lines.append(
            "Legend: R=rider S=restaurant C=customer #=street .=empty *=route "
            "(rows = y cell index, columns = x cell index)"
        )
        return "\n".join(lines)

    def render_status(self) -> str:
        """Return the status snapshot: funds, tick, riders and their orders."""
        orders = get_value("orders") or []
        active = [o for o in orders if o.status not in ("completed", "cancelled")]
        riders = self.system.riders
        lines = [
            f"Tick: {self.system.current_tick}",
            f"System funds: {self.system.funds}",
            f"Riders: {len(riders)}",
            f"Active orders: {len(active)}",
        ]
        if not riders:
            lines.append("No riders recruited yet.")
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "none"
            lines.append(
                f"  Rider #{rider.rider_id}: status={rider.state_name} "
                f"pos=({rider.x},{rider.y}) speed={rider.speed} orders={order_ids}"
            )
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Return a table of all orders with timing and assignment data."""
        orders = get_value("orders") or []
        if not orders:
            return "No orders yet."
        lines = []
        for o in orders:
            done = o.time_taken if o.time_taken is not None else "-"
            rider = o.rider_id if o.rider_id is not None else "-"
            lines.append(
                f"Order #{o.id}: status={o.status} start_tick={o.start_time} "
                f"restaurant={tuple(o.res_raw)} customer={tuple(o.cus_raw)} "
                f"distance={o.distance:.0f} time_taken={done} rider={rider}"
            )
        return "\n".join(lines)

    def render_rider_log(self) -> str:
        """Return every recorded status change for all riders."""
        riders = self.system.riders
        if not riders:
            return "No riders recruited yet."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} log:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                oid = entry["order_id"] if entry["order_id"] is not None else "-"
                state = STATE_NAMES.get(entry["state"], "unknown")
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<22} | "
                    f"order {oid} | pos ({entry['x']},{entry['y']}) | state {state}"
                )
        return "\n".join(lines)
