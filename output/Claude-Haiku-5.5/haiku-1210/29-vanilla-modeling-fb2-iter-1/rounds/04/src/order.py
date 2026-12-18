"""Order assignment: nearest-rider selection and the OrderManager."""

import logging
import math
from typing import Any, List, Optional, Tuple

import globalvar
from grid_map import validate_coordinate
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Idle riders (no assigned orders) are preferred. Among the candidates the
    rider with the fewest assigned orders wins (load balancing), and ties are
    broken by Euclidean distance to the restaurant:
        sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    idle = [r for r in riders if r.state == 0 and not r.orders]
    candidates = idle if idle else riders

    def key(rider: Rider) -> Tuple[int, float]:
        distance = math.hypot(rider.x - order.restaurant_x,
                              rider.y - order.restaurant_y)
        return len(rider.orders), distance

    return min(candidates, key=key)


class OrderManager:
    """Creates orders, dispatches them to riders and tracks their status.

    Attributes:
        system: The SystemManager used for recruitment and funds.
        orders: Every order created in this session.
        pending: Orders not yet assigned to a rider.
    """

    def __init__(self, system: Any) -> None:
        """Create an order manager bound to a SystemManager."""
        self.system = system
        self.orders: List[Order] = []
        self.pending: List[Order] = []
        globalvar.set_value("orders", self.orders)

    def create_order(self, restaurant_x: int, restaurant_y: int,
                     customer_x: int, customer_y: int) -> Order:
        """Validate coordinates, create an order and queue it as pending.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        validate_coordinate(restaurant_x, "restaurant_x")
        validate_coordinate(restaurant_y, "restaurant_y")
        validate_coordinate(customer_x, "customer_x")
        validate_coordinate(customer_y, "customer_y")
        order = Order((restaurant_x, restaurant_y), (customer_x, customer_y))
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %d created", order.id)
        return order

    def dispatch_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign every pending order that can be matched to a rider.

        Returns:
            List of ``(order, rider)`` pairs assigned in this call.
        """
        assigned: List[Tuple[Order, Rider]] = []
        for order in list(self.pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            self.pending.remove(order)
            assigned.append((order, rider))
        return assigned

    def submit_order(self, restaurant_x: int, restaurant_y: int,
                     customer_x: int, customer_y: int) -> dict:
        """Create an order, recruit riders if needed, and dispatch it.

        Returns:
            A dict with keys "order", "rider" (or None), "new_rider" (bool),
            "recruited" (int) and "assigned" (bool).
        """
        order = self.create_order(restaurant_x, restaurant_y,
                                  customer_x, customer_y)
        recruited = self.system.try_recruit(len(self.pending))
        assigned = self.dispatch_pending()
        rider = next((r for o, r in assigned if o is order), None)
        return {
            "order": order,
            "rider": rider,
            "new_rider": recruited > 0,
            "recruited": recruited,
            "assigned": rider is not None,
        }

    def process_pending(self) -> None:
        """Retry recruitment and dispatch for orders still waiting."""
        if not self.pending:
            return
        self.system.try_recruit(len(self.pending))
        self.dispatch_pending()

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]
