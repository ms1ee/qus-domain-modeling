"""Order assignment: rider selection, recruitment and order creation."""

import logging
from typing import List, Tuple

import globalvar
from order_model import ACTIVE_STATUSES, Order
from path_planner import manhattan
from rider import Rider
from system import recruit_rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 300  # distance-equivalent penalty per active order on a rider


class DispatchError(Exception):
    """Raised when an order cannot be assigned to any rider."""


def _active_count(rider: Rider) -> int:
    """Return the number of unfinished orders held by ``rider``."""
    return sum(1 for o in rider.orders if o.status in ACTIVE_STATUSES)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per active order, so nearby idle riders are preferred and
    busy riders compete on distance, balancing the load.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider.

    Raises:
        DispatchError: If no rider exists.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        raise DispatchError("No riders are available.")

    def cost(rider: Rider) -> Tuple[int, int]:
        distance = manhattan(rider.location, order.res_pos)
        return distance + LOAD_PENALTY * _active_count(rider), rider.rider_id

    return min(riders, key=cost)


class OrderManager:
    """Creates, dispatches and tracks orders."""

    def create_order(self, res_x: int, res_y: int, cus_x: int, cus_y: int) -> Order:
        """Create an order from raw coordinates and store it in history.

        Args:
            res_x: Restaurant x coordinate.
            res_y: Restaurant y coordinate.
            cus_x: Customer x coordinate.
            cus_y: Customer y coordinate.

        Returns:
            The newly created Order.
        """
        order = Order((res_x, res_y), (cus_x, cus_y))
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order %s", order.id)
        return order

    def dispatch(self, order: Order) -> Tuple[Rider, bool]:
        """Assign an order to a rider, recruiting one if none is idle.

        Args:
            order: The order to dispatch.

        Returns:
            Tuple (assigned rider, whether a new rider was recruited).

        Raises:
            DispatchError: If no rider can be assigned.
        """
        riders = globalvar.get_value("riders", [])
        new_rider = False
        if not any(_active_count(r) == 0 for r in riders):
            if recruit_rider() is not None:
                new_rider = True
        if not globalvar.get_value("riders", []):
            raise DispatchError("No rider available and funds are insufficient.")
        rider = find_best_rider_for_order(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider, new_rider

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self) -> List[Order]:
        """Return orders that are still being served."""
        return [o for o in self.all_orders() if o.status in ACTIVE_STATUSES]
