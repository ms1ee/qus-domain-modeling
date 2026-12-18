"""Order management: creation, rider assignment and load balancing."""

import logging

import globalvar
from order_model import STATUS_COMPLETED, Order
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200
MIN_COORD = 0
MAX_COORD = 800


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order``.

    The score of each rider is the Manhattan distance from its current
    position to the restaurant plus ``LOAD_PENALTY`` per already assigned
    order. The rider with the lowest score wins, which balances the load
    between nearby riders. Ties are broken by the lower rider id.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None if there are no riders.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.manhattan((rider.x, rider.y), order.res_pos)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks their lifecycle."""

    def __init__(self, system=None):
        """Create a manager bound to a SystemManager (created if omitted)."""
        self.system = system or SystemManager()

    @staticmethod
    def validate_coordinates(coords):
        """Validate four integer coordinates in the range 0-800.

        Returns:
            List of four ints.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(coords) != 4:
            raise ValueError(f"an order needs 4 coordinates, got {len(coords)}")
        values = []
        for value in coords:
            try:
                number = int(value)
            except (TypeError, ValueError):
                raise ValueError(f"'{value}' is not an integer") from None
            if not MIN_COORD <= number <= MAX_COORD:
                raise ValueError(f"coordinate {number} is out of range {MIN_COORD}-{MAX_COORD}")
            values.append(number)
        return values

    def create_order(self, coords):
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The new Order, recorded in the global order history.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = self.validate_coordinates(coords)
        order = Order([values[0], values[1]], [values[2], values[3]])
        globalvar.get_value("orders").append(order)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the best rider, recruiting one if none is idle.

        Returns:
            Tuple ``(rider, recruited)`` where ``recruited`` is True when a new
            rider was hired for this order.

        Raises:
            RuntimeError: If no rider can take the order. The order is removed
                from the history in that case.
        """
        recruited = None
        best = find_best_rider_for_order(order)
        if not self.system.has_idle_rider() and self.system.can_recruit():
            recruited = self.system.recruit_rider(near=order.res_pos)
            if recruited is not None:
                best = recruited
        if best is None:
            self._discard(order)
            raise RuntimeError("no rider is available and recruitment is not possible")
        order.assign_to(best.rider_id)
        best.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, best.rider_id)
        return best, recruited is not None

    def _discard(self, order):
        """Remove an order that could not be assigned from the history."""
        history = globalvar.get_value("orders")
        if order in history:
            history.remove(order)

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in globalvar.get_value("orders", []) if o.status != STATUS_COMPLETED]

    def all_orders(self):
        """Return every order recorded in the history."""
        return list(globalvar.get_value("orders", []))
