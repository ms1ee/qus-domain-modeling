"""Order management: creation, rider selection and dispatch."""

import logging

import globalvar
from grid_map import manhattan
from order_model import Order, STATUS_REJECTED
from system import recruit_rider

logger = logging.getLogger(__name__)


class DispatchError(RuntimeError):
    """Raised when no rider can accept an order."""


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order``.

    A new rider is recruited first if no rider is idle and funds allow.
    Candidates are riders with spare order capacity. Each candidate is
    scored by the Manhattan distance from its planned position to the
    restaurant plus a load penalty per assigned order, which balances work
    across riders.

    Args:
        order: The ``Order`` that needs a rider.

    Returns:
        The selected ``Rider``.

    Raises:
        DispatchError: If no rider has capacity for the order.
    """
    riders = globalvar.get_value("riders", [])
    if not any(rider.is_idle() for rider in riders):
        new_rider = recruit_rider()
        if new_rider is not None:
            logger.info("recruited rider %s for order %s", new_rider.rider_id, order.id)

    max_load = int(globalvar.get_value("max_orders_per_rider", 3))
    penalty = int(globalvar.get_value("load_penalty", 100))
    candidates = [r for r in riders if len(r.orders) < max_load]
    if not candidates:
        raise DispatchError("no rider has capacity for this order")

    def cost(rider):
        distance = manhattan(rider.planning_position(), order.res_pos)
        return distance + penalty * len(rider.orders)

    return min(candidates, key=cost)


class OrderManager:
    """Creates, dispatches and tracks orders."""

    @property
    def orders(self):
        """Every order created in this session."""
        return globalvar.get_value("orders", [])

    def create_order(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``[x, y]`` restaurant location (0-800).
            cus_pos: ``[x, y]`` customer location (0-800).

        Returns:
            The new ``Order``, already registered with the manager.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        return order

    def dispatch(self, order):
        """Assign ``order`` to the best rider and return that rider.

        Raises:
            DispatchError: If the order cannot be assigned. The order status
                is set to rejected before the error is re-raised.
        """
        try:
            rider = find_best_rider_for_order(order)
        except DispatchError:
            order.status = STATUS_REJECTED
            raise
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        rider.plan_pending_orders()
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def active_orders(self):
        """Return orders that are assigned but not yet completed."""
        return [o for o in self.orders if o.status in ("assigned", "picked_up")]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]
