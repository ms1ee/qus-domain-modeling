"""Order creation, assignment and the best-rider selection algorithm."""

import logging
from typing import Optional, Tuple

import globalvar
from order_model import Order
from path_planner import manhattan
from rider import Rider
from system import SystemManager

logger = logging.getLogger("dispatch.order")

MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 150


class AssignmentError(RuntimeError):
    """Raised when an order cannot be assigned to any rider."""


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per already-assigned order, so nearby idle riders win and
    busy riders are used only when they are clearly closer. Ties are broken by
    rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The best Rider, or None if no rider has spare capacity.
    """
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in globalvar.get_value("riders", []) or []:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan((rider.x, rider.y), order.restaurant_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self, system: SystemManager) -> None:
        """Create the manager.

        Args:
            system: The system manager used for recruitment decisions.
        """
        self.system = system
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def orders(self) -> list:
        """All orders that have been accepted by the system."""
        return globalvar.get_value("orders")

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order from raw coordinates without assigning it.

        Args:
            res_pos: ``[x, y]`` restaurant location.
            cus_pos: ``[x, y]`` customer location.

        Returns:
            A new Order with grid-centred coordinates.
        """
        return Order(res_pos, cus_pos)

    def submit_order(self, order: Order) -> Tuple[Rider, bool]:
        """Assign an order to a rider, recruiting one when needed.

        Recruitment happens when no rider is idle and the system can afford
        and has capacity for another rider. Otherwise the best existing rider
        is chosen.

        Args:
            order: The order to assign.

        Returns:
            Tuple ``(rider, recruited)`` where ``recruited`` indicates whether a
            new rider was created for this order.

        Raises:
            AssignmentError: If no rider is available and none can be recruited.
        """
        idle_riders = [r for r in globalvar.get_value("riders", []) if not r.orders]
        recruited = False
        if not idle_riders and self.system.can_recruit():
            rider = self.system.recruit_rider()
            recruited = True
        else:
            rider = find_best_rider_for_order(order)
            if rider is None:
                if not self.system.can_recruit():
                    raise AssignmentError(
                        "No rider available and recruitment is not possible "
                        "(insufficient funds or capacity)."
                    )
                rider = self.system.recruit_rider()
                recruited = True
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        self.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, recruited

    def completed_orders(self) -> list:
        """Return all orders with status ``"completed"``."""
        return [o for o in self.orders if o.status == "completed"]
