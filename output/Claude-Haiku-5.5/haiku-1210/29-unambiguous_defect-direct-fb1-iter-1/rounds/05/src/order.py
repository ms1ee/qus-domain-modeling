"""Order creation, coordinate transformation and rider assignment."""

import logging

import globalvar
from config import CONFIG
from order_model import Order, STATUS_COMPLETED, STATUS_WAITING
from path_planner import PathPlanner
from rider import Rider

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


def _create_rider():
    """Create and register a new rider.

    Uses the system manager when available (so funds and caps apply);
    otherwise creates the rider directly and appends it to the global rider
    list.

    Returns:
        The new ``Rider``.
    """
    manager = globalvar.get_value("system_manager")
    if manager is not None:
        rider = manager.recruit_rider()
        if rider is not None:
            return rider
    counter = globalvar.get_value("rider_id_counter", 0) + 1
    globalvar.set_value("rider_id_counter", counter)
    rider = Rider(counter)
    riders = globalvar.get_value("riders")
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    riders.append(rider)
    return rider


def find_best_rider_for_order(order):
    """Select the nearest suitable rider for an order (distance-first).

    The primary criterion is the Manhattan distance from the rider to the
    restaurant. Ties are broken by the number of orders the rider already
    holds (load balancing), then by rider id. Riders below the order limit
    are preferred. If every rider is full, the least-loaded rider is
    returned. If no rider exists, a new one is created.

    Args:
        order: The ``Order`` that needs a rider.

    Returns:
        The best ``Rider`` (never ``None``).
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return _create_rider()

    limit = CONFIG["max_orders_per_rider"]
    candidates = [r for r in riders if len(r.orders) < limit]
    if not candidates:
        candidates = list(riders)
        return min(candidates,
                   key=lambda r: (len(r.orders),
                                  PathPlanner.manhattan(r.position,
                                                        order.res_pos),
                                  r.rider_id))

    return min(candidates,
               key=lambda r: (PathPlanner.manhattan(r.position,
                                                    order.res_pos),
                              len(r.orders),
                              r.rider_id))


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

    def dispatch(self, order):
        """Assign an order to the nearest suitable rider.

        A new rider is recruited when no rider is idle and the rider count
        is below ``min_riders``. ``find_best_rider_for_order`` creates a
        rider if none exists.

        Args:
            order: The ``Order`` to dispatch.

        Returns:
            Tuple ``(rider, new_rider)``. ``new_rider`` is True if a rider
            was recruited during this call.
        """
        riders = globalvar.get_value("riders", []) or []
        before = len(riders)
        no_idle = not any(not r.orders for r in riders)
        if no_idle and len(riders) < CONFIG["min_riders"]:
            _create_rider()

        rider = find_best_rider_for_order(order)
        if rider is None:
            return None, False
        new_rider = len(globalvar.get_value("riders", []) or []) > before

        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        LOGGER.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_rider
