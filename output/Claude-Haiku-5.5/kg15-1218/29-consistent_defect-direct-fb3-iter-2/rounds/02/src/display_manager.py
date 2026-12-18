"""Status text and ASCII map rendering for the command-line interface."""

from order_model import STATUS_COMPLETED
from rider import STATE_NAMES

MAP_CELLS = 16
MAP_CELL_UNITS = 50
MAX_CELL_INDEX = MAP_CELLS - 1

SYMBOL_RIDER = "R"
SYMBOL_RESTAURANT = "S"
SYMBOL_CUSTOMER = "C"
SYMBOL_EMPTY = "."
SYMBOL_STREET = "#"
SYMBOL_ROUTE = "*"

MAP_LEGEND = ("Legend: R=Rider S=Restaurant C=Customer "
              "#=Street .=Empty *=Route")


class DisplayManager:
    """Builds textual views of the system state."""

    @staticmethod
    def _cell_index(value):
        """Map a 0-800 coordinate to a 0-15 map index."""
        return min(max(int(value), 0) // MAP_CELL_UNITS, MAX_CELL_INDEX)

    def show_status(self, funds, riders, tick, problems):
        """Return the system snapshot shown by the ``status`` command.

        Args:
            funds: Current fund balance.
            riders: List of Rider objects.
            tick: Current simulated time.
            problems: Consistency problems list (empty when healthy).

        Returns:
            Multi-line string.
        """
        lines = [
            f"Simulated tick: {tick}",
            f"System funds: {funds}",
            f"Riders: {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders)")
        for rider in riders:
            active = rider.active_orders()
            lines.append(
                f"  Rider #{rider.rider_id}: position=({rider.x}, {rider.y}) "
                f"status={STATE_NAMES[rider.state]} speed={rider.speed} "
                f"active_orders={len(active)} "
                f"orders={[o.id for o in active]}")
        if problems:
            lines.append("Consistency: " + "; ".join(problems))
        else:
            lines.append("Consistency: OK")
        return "\n".join(lines)

    def show_orders(self, orders):
        """Return a table of all orders.

        Args:
            orders: List of Order objects.

        Returns:
            Multi-line string.
        """
        if not orders:
            return "No orders yet."
        lines = []
        for order in orders:
            time_taken = (order.time_taken
                          if order.status == STATUS_COMPLETED else "-")
            lines.append(
                f"Order #{order.id}: start_tick={order.start_time} "
                f"restaurant={order.res_pos} customer={order.cus_pos} "
                f"distance={order.distance} time_taken={time_taken} "
                f"rider={order.rider_id if order.rider_id else '-'} "
                f"status={order.status}")
        return "\n".join(lines)

    def show_rider_logs(self, riders):
        """Return every recorded status change for all riders.

        Args:
            riders: List of Rider objects.

        Returns:
            Multi-line string.
        """
        lines = []
        for rider in riders:
            lines.append(f"Rider #{rider.rider_id}:")
            if not rider.log:
                lines.append("  (no events)")
            for entry in rider.log:
                order_text = (f"order=#{entry['order_id']}"
                              if entry["order_id"] is not None else "")
                lines.append(
                    f"  [tick {entry['tick']}] {entry['event']} {order_text} "
                    f"at ({entry['x']}, {entry['y']})".rstrip())
        return "\n".join(lines) if lines else "No riders."

    def render_map(self, riders=None, orders=None, route=None):
        """Render the 16x16 ASCII map.

        Each map cell covers 50x50 units, so street lines fall on every
        second row and column. Symbol priority: R > S > C > route > street
        > empty.

        Args:
            riders: Riders to mark with ``R``.
            orders: Orders whose restaurant (``S``) and customer (``C``)
                should be marked.
            route: Iterable of ``(x, y)`` points drawn with ``*``.

        Returns:
            Multi-line string containing the map and a legend.
        """
        grid = [[SYMBOL_STREET if (col * MAP_CELL_UNITS) % 100 == 0 or
                 (row * MAP_CELL_UNITS) % 100 == 0 else SYMBOL_EMPTY
                 for col in range(MAP_CELLS)]
                for row in range(MAP_CELLS)]

        for x, y in route or []:
            grid[self._cell_index(y)][self._cell_index(x)] = SYMBOL_ROUTE
        for order in orders or []:
            rx, ry = order.res_pos
            cx, cy = order.cus_pos
            grid[self._cell_index(cy)][self._cell_index(cx)] = SYMBOL_CUSTOMER
            grid[self._cell_index(ry)][self._cell_index(rx)] = SYMBOL_RESTAURANT
        for rider in riders or []:
            grid[self._cell_index(rider.y)][self._cell_index(rider.x)] = \
                SYMBOL_RIDER

        header = "   " + "".join(f"{(c * MAP_CELL_UNITS) // 100:d}"
                                  if c % 2 == 0 else " "
                                  for c in range(MAP_CELLS))
        lines = [header]
        for row_index, row in enumerate(grid):
            label = f"{row_index * MAP_CELL_UNITS:>3}"
            lines.append(label + "".join(row))
        lines.append(MAP_LEGEND)
        return "\n".join(lines)
