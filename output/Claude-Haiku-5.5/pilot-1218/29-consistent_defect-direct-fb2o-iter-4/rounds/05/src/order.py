"""Order management: creation, dispatch, best-rider selection and simulation."""

import logging

import config
import globalvar
from order_model import (
    ORDER_COMPLETED,
    ORDER_PENDING,
    Order,
    manhattan,
    validate_coordinates,
)
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for ``order``.

    Strategy: the rider with the fewest active orders is preferred. Ties are
    broken by the Manhattan distance to the restaurant (closest first), then
    by rider ID.

    Args:
        order: The Order that needs a rider.

    Returns:
        Rider | None: The selected rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    def sort_key(rider):
        return (
            rider.active_order_count(),
            manhattan(rider.position, order.restaurant),
            rider.rider_id,
        )

    return min(riders, key=sort_key)


class OrderManager:
    """Handles order creation, assignment, completion and simulation runs."""

    def __init__(self, system=None):
        """Create the manager.

        Args:
            system: Optional SystemManager. A new one is created if omitted.
        """
        self.system = system or SystemManager()

    @staticmethod
    def validate_coordinates(values):
        """Validate four raw coordinate values (see order_model)."""
        return validate_coordinates(values)

    def all_orders(self):
        """Return every order created in this session."""
        return list(globalvar.get_value("orders") or [])

    def pending_orders(self):
        """Return orders not yet assigned to a rider."""
        return [o for o in self.all_orders() if o.status == ORDER_PENDING]

    def create_order(self, values):
        """Create and register an order from four coordinate values.

        Args:
            values: Four integers [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            Order: The new order (status "pending").

        Raises:
            ValueError: If the coordinates are invalid.
        """
        coords = validate_coordinates(values)
        order = Order((coords[0], coords[1]), (coords[2], coords[3]))
        globalvar.get_value("orders").append(order)
        logger.info("Created order #%d", order.id)
        return order

    def dispatch(self, order):
        """Recruit if needed and assign ``order`` to the best rider.

        Args:
            order: A pending Order.

        Returns:
            dict: {"rider": Rider | None, "new_rider": Rider | None}.
                "rider" is the assigned rider (None if no rider could be found),
                "new_rider" is a rider recruited during this call (or None).

        Raises:
            ValueError: If the order is not pending.
        """
        if order.status != ORDER_PENDING:
            raise ValueError(f"order #{order.id} is not pending")

        pending = len(self.pending_orders())
        new_rider = self.system.maybe_recruit(pending)
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order #%d", order.id)
            return {"rider": None, "new_rider": new_rider}

        order.assign_to(rider.rider_id)
        return {"rider": rider, "new_rider": new_rider}

    def retry_pending(self):
        """Try to dispatch every pending order.

        Returns:
            list[Order]: Orders that were assigned during this call.
        """
        assigned = []
        for order in self.pending_orders():
            result = self.dispatch(order)
            if result["rider"] is not None:
                assigned.append(order)
        return assigned

    def run_until_complete(self, order, on_tick=None, max_ticks=config.MAX_TICKS_PER_ORDER):
        """Advance the simulation until ``order`` is completed.

        Args:
            order: The Order to follow.
            on_tick: Optional callable invoked after every tick with no args.
            max_ticks: Safety cap on the number of ticks.

        Returns:
            bool: True if the order completed within ``max_ticks``.
        """
        ticks = 0
        while order.status != ORDER_COMPLETED and ticks < max_ticks:
            self.system.tick()
            ticks += 1
            if on_tick is not None:
                on_tick()
        return order.status == ORDER_COMPLETED
