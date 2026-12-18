"""Order creation, coordinate transformation and rider assignment."""

import logging

import globalvar
from config import CONFIG
from order_model import Order, STATUS_COMPLETED, STATUS_WAITING
from path_planner import PathPlanner

LOGGER = logging.getLogger("dispatch.order")


def snap_coordinate(value):
    """Snap a raw coordinate to the nearest grid intersection.

    Values are clamped to ``[0, map_size]`` and rounded to the nearest
    multiple of ``grid_cell``. Restaurant and customer locations are
    therefore always integer hundreds.

    Args:
        value: Raw integer coordinate.

    Returns:
        Snapped integer coordinate.
    """
    size = CONFIG["map_size"]
    cell = CONFIG["grid_cell"]
    clamped = min(max(int(value), 0), size)
    snapped = ((clamped + cell // 2) // cell) * cell
    return min(max(snapped, 0), size)


def validate_coordinates(coords):
    """Validate the four order coordinates.

    Args:
        coords: Sequence ``[restaurant_x, restaurant_y, customer_x,
            customer_y]``.

    Returns:
        List of four integers.

    Raises:
        ValueError: If the length is wrong, a value is not an integer, or a
            value is outside ``[0, map_size]``.
    """
    if len(coords) != 4:
        raise ValueError("an order needs exactly 4 coordinates")
    size = CONFIG["map_size"]
    result = []
    for value in coords:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not 0 <= value <= size:
            raise ValueError(
                f"coordinate {value} is out of range 0-{size}")
        result.append(value)
    return result


def find_best_rider_for_order(order):
    """Select the nearest suitable rider for an order (distance-first).

    The primary criterion is the Manhattan distance from the rider to the
    restaurant. Ties are broken by the number of orders the rider already
    holds (load balancing), then by rider id. Riders already at their order
    limit are skipped.

    Args:
        order: The ``Order`` that needs a rider.

    Returns:
        The best ``Rider``, or ``None`` if no rider can take the order.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= CONFIG["max_orders_per_rider"]:
            continue
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, dispatches them to riders and tracks their status."""

    def __init__(self):
        """Ensure the global order list exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def orders(self):
        """The list of all orders ever created in this session."""
        return globalvar.get_value("orders")

    def create_order(self, coords):
        """Validate, snap and store a new order.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The created ``Order``.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = validate_coordinates(coords)
        rx, ry, cx, cy = [snap_coordinate(v) for v in values]
        order = Order((rx, ry), (cx, cy))
        self.orders.append(order)
        LOGGER.info("Created order %d", order.id)
        return order

    def pending_orders(self):
        """Return orders that are still waiting for a rider."""
        return [o for o in self.orders
                if o.rider_id is None and o.status == STATUS_WAITING]

    def active_orders(self):
        """Return orders that have not been completed yet."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def completed_orders(self):
        """Return completed orders."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]

    def _recruit(self):
        """Ask the system manager to recruit a rider, if possible."""
        manager = globalvar.get_value("system_manager")
        if manager is None:
            return None
        return manager.recruit_rider()

    def dispatch(self, order):
        """Assign an order to the nearest suitable rider.

        A new rider is recruited when no rider can take the order, or when
        no rider is idle and the rider count is below ``min_riders``, as
        long as funds and the rider cap allow it.

        Args:
            order: The ``Order`` to dispatch.

        Returns:
            Tuple ``(rider, new_rider)``. ``rider`` is ``None`` if no rider
            could be assigned; ``new_rider`` is True if a rider was recruited
            during this call.
        """
        new_rider = False
        riders = globalvar.get_value("riders", []) or []
        no_idle = not any(not r.orders for r in riders)
        if no_idle and len(riders) < CONFIG["min_riders"]:
            if self._recruit() is not None:
                new_rider = True

        rider = find_best_rider_for_order(order)
        if rider is None:
            rider = self._recruit()
            if rider is None:
                return None, False
            new_rider = True

        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        LOGGER.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_rider
