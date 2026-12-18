"""ASCII rendering of the map, rider status, orders and rider records."""

from typing import Iterable, List, Optional, Sequence, Tuple

from config import CELL_SIZE, GRID_CELLS, MAP_SIZE
from path_planner import PathPlanner
from rider import STATE_NAMES


class DisplayManager:
    """Builds text views of the simulation for the command line.

    The map is drawn on a canvas of ``2 * GRID_CELLS + 1`` characters per
    side: street junctions sit on even positions and street segments and
    cell interiors fill the odd positions.

    Attributes:
        MAP_SYMBOLS: Symbol used for each map element.
    """

    MAP_SYMBOLS = {
        "junction": "+",
        "street_h": "-",
        "street_v": "|",
        "empty": " ",
        "restaurant": "R",
        "customer": "C",
        "rider": "@",
        "route": "*",
    }

    def __init__(self, system) -> None:
        """Bind the display to a :class:`system.SystemManager`."""
        self.system = system

    @staticmethod
    def to_canvas(x: int, y: int) -> Tuple[int, int]:
        """Convert map coordinates to ``(row, column)`` canvas indices."""
        size = 2 * GRID_CELLS
        col = min(max((x + CELL_SIZE // 4 * 2 - 0) // (CELL_SIZE // 2), 0), size)
        row = min(max((MAP_SIZE - y + CELL_SIZE // 4 * 2) // (CELL_SIZE // 2), 0), size)
        return row, col

    def render_map(self, route: Optional[Sequence[Tuple[int, int]]] = None) -> str:
        """Render the street map with riders, orders and an optional route.

        Args:
            route: Ordered junction list to highlight with ``*``.

        Returns:
            Multi-line string containing the map.
        """
        sym = self.MAP_SYMBOLS
        n = 2 * GRID_CELLS + 1
        canvas = [[sym["empty"]] * n for _ in range(n)]
        step = CELL_SIZE
        nodes = [(gx * step, gy * step)
                 for gy in range(GRID_CELLS + 1)
                 for gx in range(GRID_CELLS + 1)]
        for x, y in nodes:
            r, c = self.to_canvas(x, y)
            canvas[r][c] = sym["junction"]
            if x < MAP_SIZE:
                r2, c2 = self.to_canvas(x + step, y)
                canvas[(r + r2) // 2][(c + c2) // 2] = sym["street_h"]
            if y < MAP_SIZE:
                r2, c2 = self.to_canvas(x, y + step)
                canvas[(r + r2) // 2][(c + c2) // 2] = sym["street_v"]

        if route:
            for a, b in zip(route, route[1:]):
                if a == b:
                    continue
                ra, ca = self.to_canvas(*a)
                rb, cb = self.to_canvas(*b)
                canvas[ra][ca] = sym["route"]
                canvas[rb][cb] = sym["route"]
                canvas[(ra + rb) // 2][(ca + cb) // 2] = sym["route"]

        for order in self.system.order_manager.pending_orders():
            r, c = self.to_canvas(*order.restaurant_pos)
            canvas[r][c] = sym["restaurant"]
            r, c = self.to_canvas(*order.customer_pos)
            canvas[r][c] = sym["customer"]

        for rider in self.system.riders:
            r, c = self.to_canvas(rider.x, rider.y)
            canvas[r][c] = sym["rider"]

        rows = []
        for r in range(n):
            label = f"{MAP_SIZE - r * 50:>4} " if r % 2 == 0 else " " * 5
            rows.append(label + "".join(canvas[r]))
        return "\n".join(rows)

    def render_legend(self) -> str:
        """Return a one-line legend for the map symbols."""
        s = self.MAP_SYMBOLS
        return (f"Legend: {s['junction']} junction  {s['street_h']}/{s['street_v']} street  "
                f"{s['restaurant']} restaurant  {s['customer']} customer  "
                f"{s['rider']} rider  {s['route']} route  "
                "(x: 0->800 left to right, y: 800->0 top to bottom)")

    def render_status(self) -> str:
        """Return the system snapshot: funds, riders, states and orders."""
        sm = self.system
        riders = sm.riders
        idle = sum(1 for r in riders if r.state == 0 and not r.orders)
        lines = [
            f"Simulation tick : {sm.current_tick}",
            f"System funds    : {sm.funds}",
            f"Riders          : {len(riders)} (idle: {idle})",
            "",
        ]
        if not riders:
            lines.append("No riders on duty.")
            return "\n".join(lines)
        lines.append(f"{'ID':>4} {'Position':>11} {'Speed':>6} {'Status':<12} "
                     f"{'Orders':>6}  Order list")
        for r in riders:
            ids = ", ".join(f"#{o.id}" for o in r.orders) or "-"
            lines.append(f"{r.rider_id:>4} {f'({r.x},{r.y})':>11} {r.speed:>6} "
                         f"{STATE_NAMES.get(r.state, '?'):<12} {len(r.orders):>6}  {ids}")
        return "\n".join(lines)

    def render_orders(self) -> str:
        """Return a table of every order created in this session."""
        orders = self.system.order_manager.order_list
        if not orders:
            return "No orders yet."
        lines = [f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
                 f"{'Distance':>9} {'Ticks':>6} {'Rider':>6} {'Status':<10}"]
        for o in orders:
            rider = f"#{o.rider_id}" if o.rider_id is not None else "-"
            taken = o.time_taken if o.time_taken is not None else "-"
            lines.append(
                f"{o.id:>4} {o.start_time:>6} {f'({o.restaurant_x},{o.restaurant_y})':>12} "
                f"{f'({o.customer_x},{o.customer_y})':>12} {o.distance:>9} {str(taken):>6} "
                f"{rider:>6} {o.status:<10}"
            )
        return "\n".join(lines)

    def render_rider_records(self) -> str:
        """Return every recorded status change for every rider."""
        riders = self.system.riders
        if not riders:
            return "No riders on duty."
        lines: List[str] = []
        for r in riders:
            lines.append(f"Rider #{r.rider_id}:")
            for entry in r.log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  tick {entry['tick']:>5} | {entry['event']:<20} | order {order!s:>4} | "
                    f"pos ({entry['x']},{entry['y']}) | {STATE_NAMES.get(entry['state'], '?')}"
                )
        return "\n".join(lines)
