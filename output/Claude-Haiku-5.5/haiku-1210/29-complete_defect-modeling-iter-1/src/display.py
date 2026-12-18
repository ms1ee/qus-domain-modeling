"""Text rendering for status, orders, rider logs and the ASCII street map.

Map legend: ``R`` rider, ``S`` restaurant, ``C`` customer, ``.`` intersection
(empty grid point) and ``#`` street segment.
"""

from typing import Any, Dict, Iterable, List, Sequence, Tuple

import globalvar
from grid_map import grid_index

Node = Tuple[int, int]


def _pos(x: int, y: int) -> str:
    """Format a coordinate pair."""
    return f"({x},{y})"


class DisplayManager:
    """Formats system state for the command line.

    Attributes:
        symbol_empty: Symbol for an intersection with nothing on it.
        symbol_street: Symbol for a street segment.
    """

    SYMBOL_RIDER = "R"
    SYMBOL_RESTAURANT = "S"
    SYMBOL_CUSTOMER = "C"

    def __init__(self, symbol_empty: str = ".", symbol_street: str = "#") -> None:
        self.symbol_empty = symbol_empty
        self.symbol_street = symbol_street

    # ------------------------------------------------------------ map helpers
    @staticmethod
    def _size() -> int:
        """Number of grid cells per side."""
        return int(globalvar.config_value("grid_size"))

    def _canvas_size(self) -> int:
        """Canvas dimension: nodes at even indices, segments at odd ones."""
        return 2 * self._size() - 1

    def _blank_canvas(self) -> List[List[str]]:
        """Create an empty canvas."""
        n = self._canvas_size()
        return [[" "] * n for _ in range(n)]

    @staticmethod
    def _node_of(x: int, y: int) -> Node:
        """Return the (row, col) grid node nearest to a map point."""
        return (grid_index(y), grid_index(x))

    @staticmethod
    def _place(canvas: List[List[str]], node: Node, symbol: str) -> None:
        """Place a symbol on a node."""
        row, col = node
        canvas[2 * row][2 * col] = symbol

    def _draw_segment(self, canvas: List[List[str]], a: Node, b: Node) -> None:
        """Draw a street segment between two adjacent nodes."""
        (r1, c1), (r2, c2) = a, b
        if r1 == r2 and c1 != c2:
            for c in range(min(c1, c2), max(c1, c2)):
                canvas[2 * r1][2 * c + 1] = self.symbol_street
        elif c1 == c2 and r1 != r2:
            for r in range(min(r1, r2), max(r1, r2)):
                canvas[2 * r + 1][2 * c1] = self.symbol_street

    def _format_canvas(self, canvas: List[List[str]], title: str,
                       legend: str) -> str:
        """Convert a canvas into labelled text lines."""
        n = len(canvas)
        lines = [title]
        header = "   " + "".join(
            str(j // 2) if j % 2 == 0 else " " for j in range(n))
        lines.append(header)
        for i, row in enumerate(canvas):
            prefix = f"{i // 2:>2} " if i % 2 == 0 else "   "
            lines.append(prefix + "".join(row))
        lines.append(legend)
        return "\n".join(lines)

    # --------------------------------------------------------------- renders
    def render_status(self, snapshot: Dict[str, Any]) -> str:
        """Render the system status snapshot."""
        lines = [
            f"System status (tick {snapshot['tick']})",
            f"  Funds:          {snapshot['funds']}",
            f"  Riders:         {snapshot['rider_count']}",
            f"  Active orders:  {snapshot['active_orders']}",
        ]
        if not snapshot["riders"]:
            lines.append("  No riders recruited yet.")
        for info in snapshot["riders"]:
            orders = ", ".join(str(o) for o in info["orders"]) or "-"
            flag = " [directly above/below target]" if info["special_case"] else ""
            lines.append(
                f"  Rider #{info['rider_id']}: {info['state_name']:<11} "
                f"pos={_pos(info['x'], info['y'])} speed={info['speed']} "
                f"orders=[{orders}]{flag}")
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Render the order table."""
        orders = list(orders)
        if not orders:
            return "No orders yet."
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':<12} {'Customer':<12} "
                  f"{'Distance':>9} {'Taken':>6} {'Rider':>6} {'Status':<12}")
        lines = [header, "-" * len(header)]
        for o in orders:
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else f"#{o.rider_id}"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} "
                f"{_pos(o.restaurant_x, o.restaurant_y):<12} "
                f"{_pos(o.customer_x, o.customer_y):<12} "
                f"{o.distance:>9.1f} {taken:>6} {rider:>6} {o.status:<12}")
        return "\n".join(lines)

    def render_riders(self, riders: Iterable[Any]) -> str:
        """Render every status change recorded for every rider."""
        riders = list(riders)
        if not riders:
            return "No riders recruited yet."
        lines: List[str] = []
        for rider in riders:
            orders = ", ".join(str(o.id) for o in rider.orders) or "-"
            lines.append(f"Rider #{rider.rider_id} ({rider.state_name()}) "
                         f"pos={_pos(rider.x, rider.y)} orders=[{orders}]")
            if not rider.log:
                lines.append("    (no events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"    tick {entry['tick']:>5}  {entry['event']:<22} "
                    f"order={order:<6} pos={_pos(entry['x'], entry['y'])}")
        return "\n".join(lines)

    def render_map(self, riders: Iterable[Any], orders: Iterable[Any]) -> str:
        """Render the 8x8 street map with riders and active order locations."""
        canvas = self._blank_canvas()
        size = self._size()
        for r in range(size):
            for c in range(size):
                self._place(canvas, (r, c), self.symbol_empty)
                if c + 1 < size:
                    self._draw_segment(canvas, (r, c), (r, c + 1))
                if r + 1 < size:
                    self._draw_segment(canvas, (r, c), (r + 1, c))
        for order in orders:
            if order.status == "completed":
                continue
            self._place(canvas, self._node_of(order.restaurant_x, order.restaurant_y),
                        self.SYMBOL_RESTAURANT)
            self._place(canvas, self._node_of(order.customer_x, order.customer_y),
                        self.SYMBOL_CUSTOMER)
        for rider in riders:
            self._place(canvas, self._node_of(rider.x, rider.y), self.SYMBOL_RIDER)
        legend = ("Legend: R rider, S restaurant, C customer, "
                  f"{self.symbol_empty} intersection, {self.symbol_street} street "
                  "(row = y grid index, col = x grid index)")
        return self._format_canvas(canvas, "Street map", legend)

    def render_route(self, trail: Sequence[Tuple[int, int]],
                     restaurant: Tuple[int, int], customer: Tuple[int, int],
                     speed: int = None) -> str:
        """Render a rider's route as a connected line-segment graph."""
        canvas = self._blank_canvas()
        nodes = [self._node_of(x, y) for x, y in trail]
        for node in nodes:
            self._place(canvas, node, self.symbol_empty)
        for a, b in zip(nodes, nodes[1:]):
            if a != b:
                self._draw_segment(canvas, a, b)
        if nodes:
            self._place(canvas, nodes[0], self.SYMBOL_RIDER)
        self._place(canvas, self._node_of(*restaurant), self.SYMBOL_RESTAURANT)
        self._place(canvas, self._node_of(*customer), self.SYMBOL_CUSTOMER)
        legend = ("Legend: R start, S restaurant, C customer, "
                  f"{self.symbol_street} route segment")
        if speed is not None:
            legend += f" | rider speed {speed} units/tick"
        return self._format_canvas(canvas, "Route map", legend)
