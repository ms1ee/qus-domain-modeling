"""Order management: creation, distance-first assignment and dispatch."""

import logging
from typing import List, Optional, Tuple

try:
    from . import globalvar
    from .order_model import Order
    from .rider import Rider
except ImportError:  # executed as a top-level module (src/ on sys.path)
    import globalvar
    from order_model import Order
    from rider import Rider

logger = logging.getLogger(__name__)

RECRUIT_THRESHOLD = 300
RECRUIT_COST = 500
# Initial speed of recruited riders (PRD section 2.1: 10 units/tick).
RECRUITED_RIDER_SPEED = 10


def _recruit_rider() -> Optional[Rider]:
    """Recruit a rider on demand when funds allow.

    Deducts the recruitment cost from the global funds, issues the next rider
    ID, and appends the new rider to the global rider list. The new rider
    starts at (400, 400) with speed 10 units/tick and state 0 (idle).

    Returns:
        The new Rider, or None if funds are below the recruitment threshold.
    """
    funds = int(globalvar.get_value("funds", 0))
    if funds < RECRUIT_THRESHOLD:
        return None
    riders = globalvar.get_value("riders", None)
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    globalvar.set_value("funds", funds - RECRUIT_COST)
    counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
    globalvar.set_value("rider_id_counter", counter)
    rider = Rider(counter, speed=RECRUITED_RIDER_SPEED)
    riders.append(rider)
    logger.info("rider %d recruited on demand", counter)
    return rider


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should serve ``order``.

    Strategy: distance first. The rider with the smallest Euclidean distance
    to the restaurant is chosen, using the formula
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
    Comparing squared distances gives the same ordering without the square
    root. Ties are broken by the smaller number of active orders, then by the
    lower rider ID.

    If no rider exists, a new rider is recruited when funds allow it.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None when no rider exists and none can be
        recruited.
    """
    riders = globalvar.get_value("riders", None) or []
    if not riders:
        recruited = _recruit_rider()
        if recruited is None:
            return None
        riders = globalvar.get_value("riders", [])

    def sort_key(rider: Rider) -> Tuple[int, int, int]:
        dx = rider.x - order.res_pos[0]
        dy = rider.y - order.res_pos[1]
        squared_distance = dx * dx + dy * dy
        return (squared_distance, len(rider.active_orders()), rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates orders, keeps the pending queue and assigns riders.

    Attributes:
        system: The SystemManager used for funds checks and recruitment.
    """

    def __init__(self, system) -> None:
        """Initialise the order and pending-order stores.

        Args:
            system: The owning SystemManager instance.
        """
        self.system = system
        globalvar.set_value("orders", [])
        globalvar.set_value("pending_orders", [])

    @property
    def orders(self) -> List[Order]:
        """All orders created in this session."""
        return globalvar.get_value("orders", [])

    @property
    def pending(self) -> List[Order]:
        """Orders that are waiting for a rider."""
        return globalvar.get_value("pending_orders", [])

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and place it in the pending queue.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        logger.info("order %d created restaurant=%s customer=%s", order.id, order.res_pos, order.cus_pos)
        return order

    def process_pending(self) -> List[Order]:
        """Assign pending orders to riders, recruiting riders when needed.

        For each pending order, a new rider is recruited if the number of
        pending orders exceeds the number of idle riders and funds allow it.
        The order is then assigned to the best rider.

        Returns:
            Orders assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(self.pending):
            self.system.try_recruit(len(self.pending))
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.assign(order, rider)
            self.pending.remove(order)
            assigned.append(order)
        return assigned

    def assign(self, order: Order, rider: Rider) -> None:
        """Assign ``order`` to ``rider`` by updating the order and the rider.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        rider.sync_orders()
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)

    def submit_order(self, res_pos, cus_pos) -> Tuple[Order, Optional[Rider], bool]:
        """Create an order, dispatch pending orders and report the outcome.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            Tuple of (order, assigned rider or None, whether a new rider was
            recruited during this call).
        """
        riders_before = len(self.system.riders)
        order = self.create_order(res_pos, cus_pos)
        self.process_pending()
        new_rider = len(self.system.riders) > riders_before
        rider = None
        if order.rider_id is not None:
            rider = next((r for r in self.system.riders if r.rider_id == order.rider_id), None)
        return order, rider, new_rider
