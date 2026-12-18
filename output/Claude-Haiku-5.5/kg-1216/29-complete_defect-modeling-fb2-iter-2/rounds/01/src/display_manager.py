"""Text rendering: status, orders, rider logs and the ASCII map.

Map legend:

* ``R`` rider, ``S`` restaurant, ``C`` customer
* ``#`` street, ``.`` empty block centre
* ``*`` route node, ``=`` / ``I`` route segments (horizontal / vertical)

The map is drawn on a 33x33 character canvas: lattice nodes every 50 units
occupy even positions and edges occupy odd positions.
"""

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from grid import (CELL_SIZE, MAP_SIZE, NODE_STEP, cell_index,
                  is_block_center)
from rider import STATE_NAMES

Point = Tuple[int, int]


def _fmt_pos(pos: Sequence[int]) -> str:
    """Format a coordinate pair as ``(x,y)``."""
    return f"({pos[0]},{pos[1]})"


def _to_canvas(x: int, y: int) -> Tuple[int, int]:
    """Convert a map point to (row, col) on the character canvas."""
    col = (x // NODE_STEP) * 2
    row = ((MAP_SIZE - y) // NODE_STEP) * 2
    return row, col


class DisplayManager:
    """Formats status information and renders the command-line map.

    Attributes:
        map_symbols: Symbols for rider, restaurant, customer, empty, street.
        symbols: Mapping from logical names to map characters.
    """

    def __init__(self, map_symbols: str = "RSC.#") -> None:
        """Create the display manager.

        Args:
            map_symbols: Five-character string ``rider, restaurant, customer,
                empty, street``.
        """
        self.map_symbols = map_symbols
        self.symbols = {
            "rider": map_symbols[0],
            "restaurant": map_symbols[1],
            "customer": map_symbols[2],
            "empty": map_symbols[3],
            "street": map_symbols[4],
        }

    @staticmethod
    def banner() -> str:
        """Return the start-up banner."""
        return ("=" * 60 + "\n"
                "  Food Delivery Order Dispatch System (8x8 grid, 800x800)\n"
                "  Type 'help' for commands, 'quit' to exit.\n"
                + "=" * 60)

    @staticmethod
    def format_help() -> str:
        """Return the command reference."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  place an order (restaurant then customer, 0-800)",
            "  status (st)          funds, tick and every rider's state and orders",
            "  orders (o)           details of all orders",
            "  riders (r)           status change log of every rider",
            "  tick [n] (t)         advance the simulation by n ticks (default 1)",
            "  map (m)              ASCII map with riders and active orders",
            "  history              recent commands",
            "  help (h, ?)          show this help",
            "  quit (q, exit)       save and exit",
            "Shortcuts: '!!' repeats the last command, '!n' repeats history item n.",
        ])

    def format_status(self, funds: int, tick: int, riders: Iterable[Any]) -> str:
        """Return a snapshot of funds, tick and all riders."""
        riders = list(riders)
        lines = [f"=== System status (tick {tick}) ===",
                 f"Funds: {funds}",
                 f"Riders: {len(riders)}"]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_ids = [o.id for o in rider.orders] or "[]"
            lines.append(
                f"  Rider #{rider.rider_id} | state: {STATE_NAMES[rider.state]}"
                f" | pos: {_fmt_pos((rider.x, rider.y))} | speed: {rider.speed}"
                f" | orders: {order_ids}")
        return "\n".join(lines)

    def format_orders(self, orders: Iterable[Any]) -> str:
        """Return a table with details of every order."""
        orders = list(orders)
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for o in orders:
            time_text = "-" if o.time_taken is None else str(o.time_taken)
            rider_text = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"Order #{o.id} | start tick: {o.start_time} | restaurant: "
                f"{_fmt_pos(o.res_pos)} | customer: {_fmt_pos(o.cus_pos)} | "
                f"status: {o.status} | distance: {o.distance:.1f} | "
                f"time taken: {time_text} | rider: {rider_text}")
        return "\n".join(lines)

    def format_rider_logs(self, riders: Iterable[Any]) -> str:
        """Return the status change records of every rider."""
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider status changes ==="]
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} (state: "
                         f"{STATE_NAMES[rider.state]}, pos: "
                         f"{_fmt_pos((rider.x, rider.y))})")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else entry["order_id"]
                lines.append(
                    f"  tick {entry['time']:>4} | {entry['event']:<22} | "
                    f"order {order} | at {_fmt_pos((entry['x'], entry['y']))} | "
                    f"state {STATE_NAMES[entry['state']]}")
        return "\n".join(lines)

    def format_order_received(self, order: Any, rider: Optional[Any],
                              new_rider_ids: Sequence[int], distance: float,
                              ticks: int) -> str:
        """Return the summary shown after an order is placed."""
        lines = [
            f"Order #{order.id} received.",
            f"  Restaurant: input {_fmt_pos(order.res_input)} -> grid cell "
            f"({cell_index(order.res_input[0])}, {cell_index(order.res_input[1])})"
            f" centre {_fmt_pos(order.res_pos)}",
            f"  Customer:   input {_fmt_pos(order.cus_input)} -> grid cell "
            f"({cell_index(order.cus_input[0])}, {cell_index(order.cus_input[1])})"
            f" centre {_fmt_pos(order.cus_pos)}",
        ]
        if new_rider_ids:
            ids = ", ".join(f"#{rid}" for rid in new_rider_ids)
            lines.append(f"  New rider added: {ids}")
        else:
            lines.append("  No new rider added.")
        if rider is None:
            lines.append("  No rider available yet; the order is queued until "
                         "a rider is recruited.")
        else:
            lines.append(
                f"  Assigned rider: #{rider.rider_id} | speed: {rider.speed} "
                f"units/tick | route distance: {distance:.0f} units | "
                f"estimated time: {ticks} tick(s)")
            lines.append(f"  Rider queue length (including this order): "
                         f"{len(rider.orders)}")
        return "\n".join(lines)

    def render_map(self, riders: Iterable[Any],
                   markers: Optional[Sequence[Tuple[str, Point]]] = None,
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 800x800 map as an ASCII picture.

        Args:
            riders: Riders whose positions are drawn as ``R``.
            markers: Extra ``(symbol, (x, y))`` markers, e.g. ``S``/``C``.
            route: Optional list of points forming a connected route. The
                first element should be the rider's current position.

        Returns:
            Multi-line string containing the map and a legend.
        """
        steps = MAP_SIZE // NODE_STEP
        size = steps * 2 + 1
        canvas = [[" "] * size for _ in range(size)]

        for i in range(steps + 1):
            for j in range(steps + 1):
                x, y = i * NODE_STEP, j * NODE_STEP
                row, col = _to_canvas(x, y)
                canvas[row][col] = (self.symbols["empty"]
                                    if is_block_center(x, y)
                                    else self.symbols["street"])
                if i < steps and y % CELL_SIZE == 0:
                    canvas[row][col + 1] = self.symbols["street"]
                if j < steps and x % CELL_SIZE == 0:
                    canvas[row - 1][col] = self.symbols["street"]

        if route and len(route) > 1:
            for a, b in zip(route, route[1:]):
                ra, ca = _to_canvas(*a)
                rb, cb = _to_canvas(*b)
                if ra == rb:
                    canvas[ra][(ca + cb) // 2] = "="
                elif ca == cb:
                    canvas[(ra + rb) // 2][ca] = "I"
            for point in route:
                row, col = _to_canvas(*point)
                canvas[row][col] = "*"

        for symbol, (x, y) in markers or []:
            row, col = _to_canvas(x, y)
            canvas[row][col] = symbol
        for rider in riders:
            row, col = _to_canvas(rider.x, rider.y)
            canvas[row][col] = self.symbols["rider"]

        lines = []
        for r, row_chars in enumerate(canvas):
            label = f"{MAP_SIZE - (r // 2) * NODE_STEP:>4} " if r % 2 == 0 else "     "
            lines.append(label + "".join(row_chars))
        lines.append("     x: 0 (left) .. 800 (right), y: 0 (bottom) .. 800 (top)")
        lines.append("Legend: R rider | S restaurant | C customer | # street | "
                     ". block centre | * route node | = / I route segment")
        return "\n".join(lines)
