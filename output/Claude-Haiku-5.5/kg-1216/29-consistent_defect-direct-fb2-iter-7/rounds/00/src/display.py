"""Status display and ASCII map rendering."""

from typing import Iterable, List, Optional, Sequence

from config import CELL_SIZE, MAP_SIZE
from rider import STATE_NAMES, Rider

GRID_CELLS = MAP_SIZE // CELL_SIZE
CANVAS_SIZE = 2 * GRID_CELLS + 1  # 17x17 characters: nodes, streets and cells


class DisplayManager:
    """Formats system status, order tables, rider logs and maps as text."""

    def format_status(self, system) -> str:
        """Build the snapshot shown by the ``status`` command.

        Args:
            system: The :class:`system.SystemManager` instance.

        Returns:
            Multi-line status text.
        """
        riders = system.riders
        lines = [
            f"=== System status (tick {system.time}) ===",
            f"System funds: {system.funds}",
            f"Riders: {len(riders)} (idle: {system.idle_rider_count()})",
            f"Pending orders: {system.pending_order_count()}",
        ]
        for rider in riders:
            order_ids = [order.id for order in rider.orders]
            lines.append(
                f"  Rider {rider.rider_id}: position ({rider.x}, {rider.y}) | "
                f"status: {STATE_NAMES[rider.state]} | "
                f"active orders: {len(rider.active_orders())} | "
                f"order list: {order_ids if order_ids else '-'}"
            )
        return "\n".join(lines)

    def format_orders(self, orders: Sequence) -> str:
        """Build the order table shown by the ``orders`` command.

        Args:
            orders: Iterable of :class:`order_model.Order` objects.

        Returns:
            Multi-line table text.
        """
        if not orders:
            return "No orders yet."
        header = (
            f"{'ID':>4} {'start':>6} {'restaurant':>12} {'customer':>12} "
            f"{'distance':>9} {'time':>6} {'rider':>6} {'status':>12}"
        )
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = order.time_taken if order.time_taken is not None else "-"
            rider = order.rider_id if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} {order.start_time:>6} "
                f"{str((order.res_pos[0], order.res_pos[1])):>12} "
                f"{str((order.cus_pos[0], order.cus_pos[1])):>12} "
                f"{order.distance_travelled:>9} {str(taken):>6} "
                f"{str(rider):>6} {order.status:>12}"
            )
        return "\n".join(lines)

    def format_rider_log(self, riders: Iterable[Rider]) -> str:
        """Build the status-change history shown by the ``riders`` command.

        Args:
            riders: Riders whose logs should be printed.

        Returns:
            Multi-line log text.
        """
        lines: List[str] = []
        for rider in riders:
            lines.append(f"Rider {rider.rider_id}:")
            for entry in rider.log:
                order_text = f" order={entry['order_id']}" if entry["order_id"] is not None else ""
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22}{order_text} "
                    f"at ({entry['x']}, {entry['y']}) state={STATE_NAMES[entry['state']]}"
                )
        return "\n".join(lines) if lines else "No riders yet."

    def render_map(self, riders: Iterable[Rider] = (), orders: Iterable = (), route: Iterable = ()) -> str:
        """Render the 8x8-cell street map as ASCII art.

        Layout: 17x17 characters. Even row/column indices are streets ('#'),
        odd/odd indices are cell interiors ('.'). One character equals 50
        units; y grows downwards.

        Symbols: 'R' rider, 'S' restaurant, 'C' customer, '*' route,
        '#' street, '.' empty.

        Args:
            riders: Riders to mark.
            orders: Orders whose restaurant and customer to mark.
            route: Points of a route to draw as '*'.

        Returns:
            Multi-line map text including a legend.
        """
        canvas = [
            ["#" if (row % 2 == 0 or col % 2 == 0) else "." for col in range(CANVAS_SIZE)]
            for row in range(CANVAS_SIZE)
        ]

        def put(point: Optional[tuple], symbol: str) -> None:
            if point is None:
                return
            x, y = point
            col = min(CANVAS_SIZE - 1, max(0, x * (CANVAS_SIZE - 1) // MAP_SIZE))
            row = min(CANVAS_SIZE - 1, max(0, y * (CANVAS_SIZE - 1) // MAP_SIZE))
            canvas[row][col] = symbol

        for point in route:
            put(point, "*")
        for order in orders:
            put(order.res_pos, "S")
            put(order.cus_pos, "C")
        for rider in riders:
            put(rider.position, "R")

        lines = ["".join(row) for row in canvas]
        lines.append("Legend: R=rider S=restaurant C=customer *=route #=street .=empty")
        lines.append("x: 0 (left) to 800 (right), y: 0 (top) to 800 (bottom), 1 char = 50 units")
        return "\n".join(lines)

    def format_start_result(self, order, new_riders: Sequence[Rider], rider: Rider, ticks: int) -> str:
        """Build the report printed after the ``start`` command.

        Args:
            order: The processed order.
            new_riders: Riders recruited while handling the order.
            rider: The rider that served the order.
            ticks: Simulated ticks used to run the order.

        Returns:
            Multi-line report text.
        """
        new_text = (
            f"yes (rider ID {', '.join(str(r.rider_id) for r in new_riders)})"
            if new_riders else "no"
        )
        status_text = "completed" if order.status == "completed" else f"in progress ({order.status})"
        taken = order.time_taken if order.time_taken is not None else "-"
        lines = [
            f"Order #{order.id} {status_text} by rider {rider.rider_id}.",
            f"Restaurant grid coordinates: ({order.res_pos[0]}, {order.res_pos[1]})",
            f"Customer grid coordinates:   ({order.cus_pos[0]}, {order.cus_pos[1]})",
            f"New rider added: {new_text}",
            f"Rider speed: {rider.speed} units/tick",
            f"Time taken: {taken} ticks (simulated {ticks} ticks)",
            f"Distance travelled: {order.distance_travelled} units",
            "Route map:",
            self.render_map(riders=[rider], orders=[order], route=order.path),
        ]
        return "\n".join(lines)

    def format_help(self) -> str:
        """Return the command help text."""
        return "\n".join([
            "Commands (shortcut in parentheses):",
            "  start (s) x1 y1 x2 y2  Create an order: restaurant (x1,y1), customer (x2,y2), range 0-1000",
            "  status (st)            Show system funds, riders and their orders",
            "  orders (o)             Show all orders",
            "  riders (r)             Show every rider status change",
            "  map (m)                Show the ASCII map with riders and active orders",
            "  tick (t) [n]           Advance the simulation by n ticks (default 1)",
            "  check                  Run system state consistency checks",
            "  save (w) [file]        Save state to JSON (default dispatch_state.json)",
            "  history (hist)         Show command history",
            "  help (h, ?)            Show this help",
            "  quit (q) / exit        Leave the program",
            "History shortcuts: !! repeats the last command, !n repeats command n.",
        ])
