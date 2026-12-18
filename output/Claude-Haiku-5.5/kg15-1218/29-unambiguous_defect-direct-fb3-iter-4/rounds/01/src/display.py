"""Status display and ASCII map rendering."""

import config as cfg
from path_planner import snap_to_lattice
from rider import STATE_NAMES


class DisplayManager:
    """Builds text output for the status, order, rider and map views.

    Map symbols:

    * ``+`` intersection, ``-`` horizontal street, ``|`` vertical street.
    * ``.`` empty cell centre, ``R`` restaurant, ``C`` customer.
    * ``*`` planned route, digit ``0-9`` rider (rider id modulo 10).
    """

    def render_map(self, riders, orders, route=None):
        """Render the 8x8 grid as an ASCII map.

        Args:
            riders (list[Rider]): Riders to overlay.
            orders (list[Order]): Orders whose endpoints should be shown.
            route (list[tuple[int, int]] | None): Optional route to highlight.

        Returns:
            str: Multi-line map text.
        """
        step = cfg.LATTICE_STEP
        count = cfg.MAP_SIZE // step + 1
        grid = [[self._base_symbol(j * step, i * step) for j in range(count)]
                for i in range(count)]
        if route:
            for point in route:
                self._put(grid, point, "*")
        for order in orders:
            if order.status in ("completed", "cancelled"):
                continue
            self._put(grid, order.res_pos, "R")
            self._put(grid, order.cus_pos, "C")
        for rider in riders:
            self._put(grid, rider.position, str(rider.rider_id % 10))

        lines = []
        for i, row in enumerate(grid):
            y = i * step
            label = f"y={y:>3}" if y % cfg.CELL_SIZE == 0 else "     "
            lines.append(f"{label} " + " ".join(row))
        lines.append("Legend: + intersection  - |  street  . cell centre  "
                     "R restaurant  C customer  * route  0-9 riders")
        lines.append(f"Map: x and y range 0-{cfg.MAP_SIZE} "
                     f"(8x8 cells of {cfg.CELL_SIZE} units)")
        return "\n".join(lines)

    def render_status(self, funds, tick, riders):
        """Render the system snapshot.

        Args:
            funds (int): System fund balance.
            tick (int): Current simulated tick.
            riders (list[Rider]): Rider pool.

        Returns:
            str: Status text.
        """
        lines = [
            "=== System Status ===",
            f"Simulated tick : {tick}",
            f"System funds   : {funds}",
            f"Riders         : {len(riders)}",
        ]
        if not riders:
            lines.append("  (no riders recruited yet)")
        for rider in riders:
            order_text = ", ".join(
                f"#{o.id}({o.status})" for o in rider.orders) or "-"
            lines.append(
                f"  Rider {rider.rider_id:>2} | pos ({rider.x},{rider.y}) | "
                f"{STATE_NAMES[rider.state]:<11} | "
                f"orders {len(rider.orders)} | {order_text}")
        return "\n".join(lines)

    def render_orders(self, orders):
        """Render order details.

        Args:
            orders (list[Order]): Orders to display.

        Returns:
            str: Order table text.
        """
        if not orders:
            return "No orders yet."
        lines = ["=== Orders ==="]
        for order in orders:
            rider = (f"rider {order.rider_id}"
                     if order.rider_id is not None else "unassigned")
            time_taken = ("-" if order.time_taken is None
                          else str(order.time_taken))
            lines.append(
                f"  #{order.id:<4} start={order.start_tick:<5} "
                f"restaurant={order.res_pos} customer={order.cus_pos} "
                f"distance={order.distance} time={time_taken} "
                f"{rider} status={order.status}")
        return "\n".join(lines)

    def render_riders(self, riders):
        """Render the status-change log for every rider.

        Args:
            riders (list[Rider]): Riders whose logs should be shown.

        Returns:
            str: Rider log text.
        """
        if not riders:
            return "No riders recruited yet."
        lines = ["=== Rider Records ==="]
        for rider in riders:
            lines.append(f"Rider {rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                lines.append("  (no records)")
            for entry in rider.log:
                order = (f"order=#{entry['order_id']}"
                         if entry["order_id"] is not None else "order=-")
                lines.append(
                    f"  t={entry['time']:<5} {entry['event']:<22} {order:<12}"
                    f" pos=({entry['x']},{entry['y']}) "
                    f"state={STATE_NAMES[entry['state']]}")
        return "\n".join(lines)

    @staticmethod
    def _base_symbol(x, y):
        """Return the base map symbol for a lattice point.

        Args:
            x (int): Lattice x coordinate.
            y (int): Lattice y coordinate.

        Returns:
            str: Symbol for the empty map.
        """
        if x % cfg.CELL_SIZE == 0 and y % cfg.CELL_SIZE == 0:
            return "+"
        if y % cfg.CELL_SIZE == 0:
            return "-"
        if x % cfg.CELL_SIZE == 0:
            return "|"
        return "."

    @staticmethod
    def _put(grid, point, symbol):
        """Place a symbol at the lattice cell nearest to a point.

        Args:
            grid (list[list[str]]): Map cells indexed [row][col].
            point (tuple[float, float]): Point to mark.
            symbol (str): Character to place.
        """
        x, y = snap_to_lattice(point)
        step = cfg.LATTICE_STEP
        grid[y // step][x // step] = symbol
