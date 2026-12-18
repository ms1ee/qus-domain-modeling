"""Order management: rider assignment and order intake."""

import logging

import globalvar
from order_model import Order
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)


def _assignment_score(rider, restaurant):
    """Score a rider for an order; lower is better.

    The score is the Manhattan distance from the rider to the restaurant plus
    a penalty per already-assigned order, which balances the load.
    """
    distance = abs(rider.x - restaurant[0]) + abs(rider.y - restaurant[1])
    return distance + _load_penalty() * rider.load


def _load_penalty():
    """Return the per-order load penalty from configuration."""
    import config
    return config.LOAD_PENALTY


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order``.

    If no idle rider is available, a new rider is recruited when the fleet is
    below capacity and the funds allow it. Among the eligible riders the one
    with the lowest distance-plus-load score is chosen (ties go to the lower
    rider id). The order is NOT appended to the rider; callers do that.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider.

    Raises:
        RuntimeError: If no rider can take the order.
    """
    import config

    system = SystemManager()
    riders = system.riders
    candidates = [r for r in riders if r.load < config.MAX_ORDERS_PER_RIDER]

    has_idle = any(r.is_available for r in riders)
    if not has_idle:
        recruited = system.recruit_rider()
        if recruited is not None:
            candidates.append(recruited)

    if not candidates:
        raise RuntimeError("no rider available and none could be recruited")

    best = min(candidates,
               key=lambda r: (_assignment_score(r, order.res_pos), r.rider_id))
    logger.info("Order %s matched to rider %s", order.id, best.rider_id)
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks their lifecycle."""

    def __init__(self, system=None):
        """Create the manager.

        Args:
            system: Optional SystemManager; a default one is created otherwise.
        """
        self.system = system or SystemManager()

    def create_order(self, coordinates):
        """Create an order from ``[res_x, res_y, cus_x, cus_y]`` and assign it.

        Args:
            coordinates: Sequence of four integers in [0, 800].

        Returns:
            Tuple ``(order, rider, new_rider_added)``.

        Raises:
            ValueError: If the coordinates are malformed.
            RuntimeError: If no rider can be assigned.
        """
        coords = list(coordinates)
        if len(coords) != 4:
            raise ValueError("order coordinates must contain exactly 4 values")
        order = Order((coords[0], coords[1]), (coords[2], coords[3]))

        orders = globalvar.get_value("orders")
        orders.append(order)
        riders_before = len(self.system.riders)
        try:
            rider = find_best_rider_for_order(order)
        except RuntimeError:
            orders.remove(order)
            raise
        new_rider_added = len(self.system.riders) > riders_before

        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s created and assigned to rider %s", order.id, rider.rider_id)
        return order, rider, new_rider_added

    def active_orders(self):
        """Return all orders that are not yet completed."""
        return [o for o in globalvar.get_value("orders", [])
                if o.status != Order.COMPLETED]

    def all_orders(self):
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []))
