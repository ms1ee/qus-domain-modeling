"""Order assignment and lifecycle management.

Assignment strategy: distance-first with load balancing. Each candidate rider
is scored by ``distance to restaurant + load_penalty * queued orders``; the
lowest score wins, with rider ID as a deterministic tie-breaker.
"""

import logging

import config
import globalvar
import grid
from order_model import STATUS_COMPLETED, Order

LOGGER = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Args:
        order: The ``Order`` that needs a rider.

    Returns:
        The chosen ``Rider``, or None when no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    penalty = config.get_param("load_penalty")
    best_rider = None
    best_key = None
    for rider in riders:
        distance = grid.manhattan(rider.position, order.res_pos)
        key = (distance + penalty * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best_rider = rider
    return best_rider


class OrderManager:
    """Creates orders, assigns them to riders and tracks open orders.

    Attributes:
        system: The ``SystemManager`` used for time and recruitment.
        pending: Orders waiting for a rider to become available.
        open_orders: Orders not yet completed.
    """

    def __init__(self, system):
        """Create the manager.

        Args:
            system: A ``SystemManager`` instance.
        """
        self.system = system
        self.pending = []
        self.open_orders = []

    def submit(self, res_pos, cus_pos):
        """Create an order from user coordinates and assign it.

        Recruitment is checked first so that a newly recruited rider can take
        the order.

        Args:
            res_pos: Restaurant ``[x, y]`` in map units.
            cus_pos: Customer ``[x, y]`` in map units.

        Returns:
            Dictionary with keys "order" (Order), "rider" (Rider or None) and
            "new_rider" (bool, True if a rider was recruited).

        Raises:
            ValueError: If a coordinate is invalid.
        """
        new_riders = self.system.check_recruitment()
        tick = globalvar.get_value("tick", 0)
        order = Order(res_pos, cus_pos, created_tick=tick)
        globalvar.get_value("orders").append(order)
        self.open_orders.append(order)
        rider = self.assign(order)
        LOGGER.info(
            "Order %s submitted; rider=%s new_rider=%s",
            order.id,
            rider.rider_id if rider else None,
            bool(new_riders),
        )
        return {"order": order, "rider": rider, "new_rider": bool(new_riders)}

    def assign(self, order):
        """Assign an order to the best available rider.

        Args:
            order: The ``Order`` to assign.

        Returns:
            The assigned ``Rider``, or None if the order was queued as pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            return None
        if order in self.pending:
            self.pending.remove(order)
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        LOGGER.debug("Order %s appended to rider %s", order.id, rider.rider_id)
        return rider

    def process_pending(self):
        """Try to assign every pending order to a rider."""
        for order in list(self.pending):
            self.assign(order)

    def step(self):
        """Advance the whole system by one tick.

        Returns:
            Dictionary with keys "new_riders" (list of Rider), "completed"
            (list of Order finished during this step) and "issues" (list of
            consistency problems repaired during this step).
        """
        new_riders = self.system.tick()
        self.process_pending()
        completed = [o for o in self.open_orders if o.status == STATUS_COMPLETED]
        self.open_orders = [
            o for o in self.open_orders if o.status != STATUS_COMPLETED
        ]
        issues = self.system.check_consistency(repair=True)
        return {"new_riders": new_riders, "completed": completed, "issues": issues}
