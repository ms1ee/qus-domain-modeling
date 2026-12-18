"""Status displays and ASCII map visualisation."""

from rider import STATE_NAMES
from order_model import ORDER_COMPLETED

MAP_CELLS = 17          # 800 units / 50 units per character, inclusive
CELL_UNITS = 50         # each character covers 50x50 map units
STREET_CHAR = "#"
EMPTY_CHAR = "."
ROUTE_CHAR = "*"


class DisplayManager:
    """Renders status text, order tables and the command-line map."""

    @staticmethod
    def _cell(value):
        """Convert a map coordinate to a character index, clamped to the map."""
        index = int(round(value / CELL_UNITS))
        return min(max(index, 0), MAP_CELLS - 1)

    def _segment_cells(self, start, end):
        """Return ``(row, col)`` cells covered by an axis-aligned segment."""
        c0, r0 = self._cell(start[0]), self._cell(start[1])
        c1, r1 = self._cell(end[0]), self._cell(end[1])
        cells = []
        if c0 == c1:
            step = 1 if r1 >= r0 else -1
            for row in range(r0, r1 + step, step):
                cells.append((row, c0))
        else:
            step = 1 if c1 >= c0 else -1
            for col in range(c0, c1 + step, step):
                cells.append((r0, col))
        return cells

    def render_map(self, route=None, markers=None):
        """Render the 17x17 ASCII map (800x800 units at 50 units per char).

        Symbols: ``#`` street, ``.`` empty space, ``*`` route line,
        ``R`` rider, ``S`` restaurant, ``C`` customer.

        Args:
            route (list[tuple[int, int]] | None): Polyline to draw.
            markers (list[tuple[int, int, str]] | None): ``(x, y, symbol)``
                entries drawn on top of the map.

        Returns:
            str: Multi-line map text.
        """
        grid = []
        for row in range(MAP_CELLS):
            line = []
            for col in range(MAP_CELLS):
                x = col * CELL_UNITS
                y = row * CELL_UNITS
                on_street = x % 100 == 0 or y % 100 == 0
                line.append(STREET_CHAR if on_street else EMPTY_CHAR)
            grid.append(line)

        if route:
            for start, end in zip(route, route[1:]):
                for row, col in self._segment_cells(start, end):
                    if grid[row][col] == STREET_CHAR:
                        grid[row][col] = ROUTE_CHAR

        for x, y, symbol in markers or []:
            grid[self._cell(y)][self._cell(x)] = symbol

        lines = ["".join(row) for row in grid]
        legend = ("Legend: R=rider S=restaurant C=customer "
                  "#=street .=empty *=route  (each char = 50 units)")
        return "\n".join(lines + [legend])

    def render_status(self, funds, riders, tick, pending_count):
        """Render the system snapshot shown by the ``status`` command.

        Args:
            funds (int): Current fund balance.
            riders (list[Rider]): All riders.
            tick (int): Current simulated time.
            pending_count (int): Number of orders awaiting assignment.

        Returns:
            str: Formatted status text.
        """
        idle = sum(1 for r in riders if not r.active_orders())
        lines = [
            f"=== System Status (tick {tick}) ===",
            f"System funds: {funds}",
            f"Riders: {len(riders)} (idle: {idle})",
            f"Pending orders: {pending_count}",
        ]
        for rider in riders:
            active = rider.active_orders()
            order_ids = [o.id for o in rider.orders]
            lines.append(
                f"  Rider #{rider.rider_id} | location ({rider.x}, {rider.y}) "
                f"| status: {STATE_NAMES.get(rider.state, 'unknown')} "
                f"| assigned orders: {len(active)} | order list: {order_ids}")
        if not riders:
            lines.append("  No riders in service.")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render a table of all orders.

        Args:
            orders (list[Order]): Orders to display.

        Returns:
            str: Formatted table text.
        """
        if not orders:
            return "No orders recorded."
        header = (f"{'ID':>4} | {'Start':>6} | {'Restaurant':>12} | "
                  f"{'Customer':>12} | {'Dist':>5} | {'Taken':>6} | "
                  f"{'Rider':>6} | {'Status':<12} | {'Eff':>5}")
        lines = [header, "-" * len(header)]
        for order in orders:
            taken = (str(order.time_taken)
                     if order.status == ORDER_COMPLETED else "-")
            eff = (f"{order.efficiency:.2f}"
                   if order.efficiency is not None else "-")
            rider = str(order.rider_id) if order.rider_id is not None else "-"
            lines.append(
                f"{order.id:>4} | {order.start_time:>6} | "
                f"{str(order.res_pos):>12} | {str(order.cus_pos):>12} | "
                f"{order.distance:>5} | {taken:>6} | {rider:>6} | "
                f"{order.status:<12} | {eff:>5}")
        return "\n".join(lines)

    def render_rider_log(self, riders):
        """Render the detailed status-change history of every rider.

        Args:
            riders (list[Rider]): Riders whose histories should be shown.

        Returns:
            str: Formatted log text.
        """
        if not riders:
            return "No riders in service."
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id} history:")
            for entry in rider.detail_log:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                lines.append(
                    f"  t={entry['time']:>5} | {entry['event']:<20} | "
                    f"order {order!s:>4} | ({entry['x']}, {entry['y']}) | "
                    f"state {STATE_NAMES.get(entry['state'], '?')}")
        return "\n".join(lines)
