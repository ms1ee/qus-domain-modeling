"""Text output: status panels, order and rider logs, and the ASCII map."""

from __future__ import annotations

from typing import Any, Iterable, Optional, Sequence

from grid_map import (LATTICE_DIM, LATTICE_STEP, MAP_SIZE, Point,
                      is_location)
from order_model import STATUS_COMPLETED, Order
from rider import STATE_NAMES, Rider
from system import SystemManager


class DisplayManager:
    """Formats and prints simulation information."""

    def __init__(self, map_width: int = MAP_SIZE,
                 map_height: int = MAP_SIZE) -> None:
        """Create the display.

        Args:
            map_width: Width of the map in units.
            map_height: Height of the map in units.
        """
        self.map_width = map_width
        self.map_height = map_height

    def show_status(self, system: SystemManager) -> None:
        """Print funds, rider count, each rider and order summary."""
        riders = system.riders
        active = system.order_manager.active_orders()
        waiting = [o for o in active if o.rider_id is None]
        print("=== System status ===")
        print(f"Simulated time : {system.simulated_time} tick(s)")
        print(f"System funds   : {system.funds}")
        print(f"Recruit cost   : {system.recruitment_cost}")
        print(f"Riders         : {len(riders)}")
        for rider in riders:
            ids = ", ".join(str(o.id) for o in rider.orders) or "-"
            print(f"  Rider {rider.rider_id:>3} | pos ({rider.x:>3},{rider.y:>3})"
                  f" | {STATE_NAMES[rider.state]:<10} | orders: "
                  f"{len(rider.orders)} [{ids}]")
        print(f"Active orders  : {len(active)} (waiting for rider: "
              f"{len(waiting)})")
        for order in active:
            print(f"  Order {order.id:>4} | {order.status:<10} | rider: "
                  f"{order.rider_id if order.rider_id is not None else '-'}")

    def show_orders(self, orders: Sequence[Order]) -> None:
        """Print a table with details for every order."""
        if not orders:
            print("No orders have been placed yet.")
            return
        header = (f"{'ID':>4} {'Start':>6} {'Restaurant':>12} "
                  f"{'Customer':>12} {'Distance':>9} {'Time':>6} "
                  f"{'Rider':>6} {'Status':<11}")
        print(header)
        print("-" * len(header))
        for o in orders:
            rest = f"({o.restaurant_x},{o.restaurant_y})"
            cust = f"({o.customer_x},{o.customer_y})"
            taken = "-" if o.time_taken is None else str(o.time_taken)
            rider = "-" if o.rider_id is None else str(o.rider_id)
            print(f"{o.id:>4} {o.start_time:>6} {rest:>12} {cust:>12} "
                  f"{o.distance:>9} {taken:>6} {rider:>6} {o.status:<11}")

    def show_rider_logs(self, riders: Iterable[Rider]) -> None:
        """Print every recorded status change for all riders."""
        any_rider = False
        for rider in riders:
            any_rider = True
            print(f"Rider {rider.rider_id} (speed {rider.speed}):")
            if not rider.log:
                print("  (no events)")
            for entry in rider.log:
                order = ("order " + str(entry["order_id"])
                         if entry["order_id"] is not None else "-")
                print(f"  t={entry['time']:>4} | {entry['event']:<20} | "
                      f"{order:<10} | pos ({entry['x']},{entry['y']}) | "
                      f"{STATE_NAMES[entry['state']]}")
        if not any_rider:
            print("No riders have been recruited yet.")

    def render_map(self, riders: Sequence[Rider] = (),
                   orders: Sequence[Order] = (),
                   route: Optional[Sequence[Point]] = None) -> str:
        """Render the 8x8 cell map as ASCII art.

        Symbols:
            ``+``  street intersection     ``-`` / ``|``  street segment
            ``.``  empty cell centre       ``M``  restaurant
            ``C``  customer                ``0``-``9``  rider id (mod 10)
            ``*``  planned route           (blank)  off-street space

        Args:
            riders: Riders to place on the map.
            orders: Orders whose restaurant/customer are marked.
            route: Optional list of points to draw as a route.

        Returns:
            The multi-line map string.
        """
        n = LATTICE_DIM
        size = 2 * n - 1
        canvas = [[" "] * size for _ in range(size)]

        def pos(point: Point) -> tuple[int, int]:
            x, y = point
            i = x // LATTICE_STEP
            j = y // LATTICE_STEP
            return 2 * (n - 1 - j), 2 * i

        for j in range(n):
            for i in range(n):
                x, y = i * LATTICE_STEP, j * LATTICE_STEP
                r, c = pos((x, y))
                canvas[r][c] = "." if is_location(x, y) else "+"

        for j in range(n):
            for i in range(n):
                x, y = i * LATTICE_STEP, j * LATTICE_STEP
                if is_location(x, y):
                    continue
                r, c = pos((x, y))
                if i + 1 < n and not is_location(x + LATTICE_STEP, y):
                    canvas[r][c + 1] = "-"
                if j + 1 < n and not is_location(x, y + LATTICE_STEP):
                    r2, _ = pos((x, y + LATTICE_STEP))
                    canvas[(r + r2) // 2][c] = "|"

        if route:
            for a, b in zip(route, route[1:]):
                pa, pb = pos(a), pos(b)
                canvas[(pa[0] + pb[0]) // 2][(pa[1] + pb[1]) // 2] = "*"
            for point in route:
                r, c = pos(point)
                canvas[r][c] = "*"

        for order in orders:
            if order.status == STATUS_COMPLETED:
                continue
            r, c = pos(order.restaurant)
            canvas[r][c] = "M"
            r, c = pos(order.customer)
            canvas[r][c] = "C"

        for rider in riders:
            r, c = pos(rider.position)
            canvas[r][c] = str(rider.rider_id % 10)

        lines = []
        for row_index, row in enumerate(canvas):
            label = "    "
            if row_index % 2 == 0:
                j = n - 1 - row_index // 2
                label = f"{j * LATTICE_STEP:>3} "
            lines.append(label + "".join(row).rstrip())
        lines.append("    x: 0 ... 800 (left to right), y: 800 (top) ... 0 (bottom)")
        lines.append("Legend: + street  - | street  . cell centre  M restaurant"
                     "  C customer  0-9 rider id  * route")
        return "\n".join(lines)

    def show_order_result(self, result: dict[str, Any],
                          riders: Sequence[Rider]) -> None:
        """Print the outcome of a ``start`` command with its route map."""
        print(f"Order #{result['order_id']} created.")
        rc = result["restaurant_cell"]
        cc = result["customer_cell"]
        print(f"  Restaurant: {result['restaurant']} (grid cell {rc})")
        print(f"  Customer  : {result['customer']} (grid cell {cc})")
        order: Order = result["order"]
        if result["assigned"]:
            tag = " (newly recruited)" if result["new_rider"] else ""
            print(f"  Assigned to rider {result['rider_id']}{tag}")
            length = max(0, len(result["route"]) - 1) * LATTICE_STEP
            print(f"  Speed: {result['speed']} units/tick | Route length: "
                  f"{length} units | ETA: {result['eta_ticks']} tick(s)")
            print(self.render_map(riders, [order], result["route"]))
        else:
            print("  No rider is available right now. The order is waiting and "
                  "will be assigned on a future tick.")
            print(self.render_map(riders, [order]))
