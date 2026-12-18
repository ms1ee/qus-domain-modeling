"""Status display and ASCII map rendering."""

import logging
from typing import Any, Dict, Iterable, List, Optional, Sequence

import config
from path_planner import PathPlanner
from rider import STATE_NAMES

logger = logging.getLogger(__name__)

MAP_SYMBOLS: Dict[str, str] = {
    "empty": " ",
    "road_node": "+",
    "road_h": "-",
    "road_v": "|",
    "restaurant": "R",
    "customer": "C",
    "both": "X",
    "rider": "O",
    "route_node": "*",
    "route_seg": "*",
}


def _format_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Render a plain-text table with aligned columns."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    fmt = "  ".join("{:<%d}" % w for w in widths)
    lines = [fmt.format(*headers), fmt.format(*["-" * w for w in widths])]
    lines.extend(fmt.format(*row) for row in rows)
    return "\n".join(lines)


class DisplayManager:
    """Renders system status, order tables, rider logs and the ASCII map.

    The 800x800 map is drawn as an 8x8 cell grid with 4 characters per cell.
    Rows run from y=0 (top) to y=800 (bottom); columns run from x=0 (left)
    to x=800 (right).
    """

    def __init__(self, map_symbols: Optional[Dict[str, str]] = None) -> None:
        """Create a display manager.

        Args:
            map_symbols: Optional overrides for the default map symbols.
        """
        self.map_symbols: Dict[str, str] = dict(MAP_SYMBOLS)
        if map_symbols:
            self.map_symbols.update(map_symbols)
        self.planner = PathPlanner()

    def render_map(self, riders: Iterable[Any] = (), route: Optional[Sequence] = None,
                   orders: Iterable[Any] = ()) -> str:
        """Render the ASCII map with streets, orders, riders and a route.

        Args:
            riders: Riders whose positions are marked with the rider symbol.
            route: Optional list of route points drawn as a connected line.
            orders: Orders whose restaurant (R) and customer (C) are marked.

        Returns:
            The map as a multi-line string.
        """
        step = config.LATTICE_STEP
        max_index = config.LATTICE_MAX_INDEX
        dim = 2 * max_index + 1
        sym = self.map_symbols
        canvas: List[List[str]] = [[sym["empty"]] * dim for _ in range(dim)]

        def put(point, symbol: str) -> None:
            cx = point[0] * 2 // step
            cy = point[1] * 2 // step
            if 0 <= cx < dim and 0 <= cy < dim:
                canvas[cy][cx] = symbol

        def midpoint(a, b):
            return (a[0] + b[0]) // 2, (a[1] + b[1]) // 2

        # Streets
        for ix in range(max_index + 1):
            for iy in range(max_index + 1):
                p = (ix * step, iy * step)
                if not self.planner.is_on_road(p):
                    continue
                put(p, sym["road_node"])
                if ix < max_index:
                    q = (p[0] + step, p[1])
                    if self.planner.is_on_road(q):
                        put(midpoint(p, q), sym["road_h"])
                if iy < max_index:
                    q = (p[0], p[1] + step)
                    if self.planner.is_on_road(q):
                        put(midpoint(p, q), sym["road_v"])

        # Route as a connected line
        if route:
            for a, b in zip(route, route[1:]):
                put(midpoint(a, b), sym["route_seg"])
            for point in route:
                put(point, sym["route_node"])

        # Orders
        for order in orders:
            res = (order.restaurant_x, order.restaurant_y)
            cus = (order.customer_x, order.customer_y)
            if res == cus:
                put(res, sym["both"])
            else:
                put(res, sym["restaurant"])
                put(cus, sym["customer"])

        # Riders
        for rider in riders:
            put((rider.x, rider.y), sym["rider"])

        lines = [f"Map 0-{config.MAP_SIZE} (x across, y down)"]
        lines.extend("".join(row).rstrip() for row in canvas)
        lines.append(f"Legend: {sym['rider']}=rider {sym['restaurant']}=restaurant "
                     f"{sym['customer']}=customer {sym['road_h']}/{sym['road_v']}=street "
                     f"{sym['route_node']}=route {sym['road_node']}=intersection")
        return "\n".join(lines)

    def render_status(self, system: Any) -> str:
        """Render funds, tick, and the state of every rider.

        Args:
            system: A SystemManager instance.
        """
        riders = system.riders
        lines = [
            f"Tick: {system.current_tick}",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)}",
        ]
        for rider in riders:
            order_ids = [str(o.id) for o in rider.orders] or ["-"]
            lines.append(
                f"  Rider {rider.rider_id:>3} | pos=({rider.x},{rider.y}) | "
                f"state={STATE_NAMES[rider.state]:<10} | speed={rider.speed} | "
                f"orders={','.join(order_ids)}"
                + (" | off-street" if rider.special_case else "")
            )
        return "\n".join(lines)

    def render_orders(self, orders: Iterable[Any]) -> str:
        """Render a table with details for every order."""
        headers = ["ID", "Start", "Restaurant", "Customer", "Distance", "Time", "Rider", "Status"]
        rows = []
        for o in orders:
            rows.append([
                str(o.id),
                str(o.start_time),
                f"({o.restaurant_x},{o.restaurant_y})",
                f"({o.customer_x},{o.customer_y})",
                f"{o.distance:.0f}",
                "-" if o.time_taken is None else str(o.time_taken),
                "-" if o.rider_id is None else str(o.rider_id),
                o.status,
            ])
        if not rows:
            return "No orders yet."
        return _format_table(headers, rows)

    def render_rider_log(self, riders: Iterable[Any]) -> str:
        """Render the status-change history for every rider."""
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} ({len(rider.log)} events)")
            for entry in rider.log:
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                lines.append(
                    f"  t={entry['tick']:<5} {entry['event']:<20} order={order:<6} "
                    f"pos=({entry['x']},{entry['y']}) state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines) if lines else "No riders yet."

    def render_help(self) -> str:
        """Return the list of available commands."""
        return "\n".join([
            "Commands:",
            "  start [rx ry cx cy]  (s)  Submit an order: restaurant then customer (0-800)",
            "  status               (st) Show funds, riders and their orders",
            "  orders               (o)  Show all orders",
            "  riders               (r)  Show rider status-change log",
            "  map                  (m)  Show the ASCII map",
            "  tick [n]             (t)  Advance the simulation by n ticks (default 1)",
            "  save [path]               Save state as JSON",
            "  history              (h)  Show command history",
            "  help                 (?)  Show this help",
            "  quit / exit          (q)  Exit the program",
            "  !!                        Repeat the last command",
        ])

    def render_route(self, result: Dict[str, Any]) -> str:
        """Render the summary of a newly accepted order."""
        order = result["order"]
        rider = result["rider"]
        rx, ry = result["restaurant"]
        cx, cy = result["customer"]
        lines = [
            f"Order #{order.id} accepted.",
            f"  Restaurant cell center: ({rx},{ry})  grid cell (col {rx // 100}, row {ry // 100})",
            f"  Customer cell center:   ({cx},{cy})  grid cell (col {cx // 100}, row {cy // 100})",
            f"  Rider {rider.rider_id} (new rider recruited: {'yes' if result['new_rider'] else 'no'})"
            f" speed={rider.speed} units/tick",
            f"  Estimated route distance: {result['distance']} units, "
            f"ETA: {result['eta_ticks']} ticks",
        ]
        return "\n".join(lines)
