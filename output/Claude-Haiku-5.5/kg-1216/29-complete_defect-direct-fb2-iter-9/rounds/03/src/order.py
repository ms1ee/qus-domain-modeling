"""Order assignment: closest-rider selection with load balancing and queueing."""

import logging

import globalvar
from order_model import Order
from path_planner import manhattan
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_MAX_ORDERS_PER_RIDER = 3
DEFAULT_LOAD_PENALTY = 200


def find_best_rider_for_order(order) -> Rider:
    """Select the best rider for an order.

    The score is the Manhattan distance from the rider's current position to
    the order's pickup node plus a penalty per order the rider already holds,
    which balances load between riders. Riders already at the maximum number
    of orders are skipped. Ties are broken by lower rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The chosen Rider, or None if no rider can accept the order.
    """
    max_orders = int(globalvar.get_config("max_orders_per_rider",
                                          DEFAULT_MAX_ORDERS_PER_RIDER))
    penalty = int(globalvar.get_config("load_penalty", DEFAULT_LOAD_PENALTY))
    best = None
    best_key = None
    for rider in globalvar.get_value("riders", []) or []:
        if len(rider.orders) >= max_orders:
            continue
        distance = manhattan(rider.position, order.pickup_node)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks the pending queue."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it in the global order list.

        Args:
            res_pos: Restaurant ``[x, y]``.
            cus_pos: Customer ``[x, y]``.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign(self, order: Order):
        """Assign an order to the best available rider.

        If no rider can take it the order is kept in the pending queue.

        Args:
            order: Order to assign.

        Returns:
            The rider the order was assigned to, or None if queued.

        Raises:
            ValueError: If the order is already completed.
        """
        if order.status == "completed":
            raise ValueError(f"order #{order.id} is already completed")
        rider = find_best_rider_for_order(order)
        if rider is None:
            pending = globalvar.get_value("pending_orders")
            if order not in pending:
                pending.append(order)
            logger.info("Order %s queued (no rider available)", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> list:
        """Try to assign every queued order.

        Returns:
            List of ``(order, rider)`` tuples for orders assigned this call.
        """
        results = []
        for order in list(globalvar.get_value("pending_orders", [])):
            rider = self.assign(order)
            if rider is not None:
                results.append((order, rider))
        return results

    @staticmethod
    def pending_orders() -> list:
        """Return the list of orders waiting for a rider."""
        return list(globalvar.get_value("pending_orders", []))

    @staticmethod
    def all_orders() -> list:
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self) -> list:
        """Return orders that have not been completed yet."""
        return [o for o in self.all_orders() if o.status != "completed"]

    def completed_orders(self) -> list:
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == "completed"]
