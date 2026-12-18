"""Order dispatch: rider selection and order lifecycle entry point.

Assignment uses a distance-first strategy: the score of a rider is the
Manhattan distance to the restaurant plus a load penalty per active order,
which balances load among riders. A new rider is recruited when no rider is
available or the best candidate is overloaded and funds allow recruitment.
"""

import logging
from typing import List, Tuple

import globalvar
import system as system_module
from order_model import STATUS_REJECTED, Order
from path_planner import manhattan
from rider import Rider

LOGGER = logging.getLogger(__name__)

DEFAULT_LOAD_PENALTY = 200
DEFAULT_OVERLOAD_THRESHOLD = 2


class NoRiderAvailableError(RuntimeError):
    """Raised when no rider can be assigned and none can be recruited."""


def _score(rider: Rider, order: Order, penalty: int) -> int:
    """Compute the assignment score of a rider for an order (lower is better).

    Args:
        rider: Candidate rider.
        order: Order to be assigned.
        penalty: Score added per already-assigned order.

    Returns:
        Distance plus load penalty.
    """
    return manhattan(rider.position, order.res_pos) + penalty * len(rider.orders)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for an order.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected rider (possibly newly recruited).

    Raises:
        NoRiderAvailableError: If no rider exists and recruitment fails.
    """
    riders = globalvar.get_value("riders", []) or []
    penalty = int(globalvar.get_value("load_penalty", DEFAULT_LOAD_PENALTY)
                  or DEFAULT_LOAD_PENALTY)
    threshold = int(globalvar.get_value("overload_threshold",
                                        DEFAULT_OVERLOAD_THRESHOLD)
                    or DEFAULT_OVERLOAD_THRESHOLD)
    best = None
    best_key: Tuple[int, int, int] = (0, 0, 0)
    for rider in riders:
        key = (_score(rider, order, penalty), len(rider.orders), rider.rider_id)
        if best is None or key < best_key:
            best = rider
            best_key = key
    if best is None or len(best.orders) >= threshold:
        recruited = system_module.try_recruit_rider()
        if recruited is not None:
            LOGGER.info("Recruited rider %s for order %s",
                        recruited.rider_id, order.id)
            best = recruited
    if best is None:
        raise NoRiderAvailableError(
            "no rider is available and funds are insufficient to recruit one")
    return best


class OrderManager:
    """Creates, dispatches and tracks orders."""

    def __init__(self) -> None:
        """Ensure the global order list exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order created so far.

        Returns:
            List of Order objects in creation order.
        """
        return list(globalvar.get_value("orders", []) or [])

    def pending_orders(self) -> List[Order]:
        """Return orders that are neither completed nor rejected.

        Returns:
            List of active orders.
        """
        return [o for o in self.all_orders()
                if o.status not in ("completed", STATUS_REJECTED)]

    def create_order(self, restaurant: Tuple[int, int],
                     customer: Tuple[int, int]) -> Order:
        """Create an order from raw coordinates and register it.

        Args:
            restaurant: ``(x, y)`` of the restaurant (0-800).
            customer: ``(x, y)`` of the customer (0-800).

        Returns:
            The created Order.
        """
        order = Order(restaurant, customer)
        globalvar.get_value("orders").append(order)
        LOGGER.info("Created order %s", order.id)
        return order

    def dispatch(self, order: Order) -> Tuple[Rider, bool]:
        """Assign an order to the best rider.

        Args:
            order: Order to dispatch.

        Returns:
            Tuple ``(rider, new_rider_added)``.

        Raises:
            NoRiderAvailableError: If the order cannot be assigned.
        """
        before = len(globalvar.get_value("riders", []) or [])
        try:
            rider = find_best_rider_for_order(order)
        except NoRiderAvailableError:
            order.update_status(STATUS_REJECTED)
            raise
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        after = len(globalvar.get_value("riders", []) or [])
        return rider, after > before
