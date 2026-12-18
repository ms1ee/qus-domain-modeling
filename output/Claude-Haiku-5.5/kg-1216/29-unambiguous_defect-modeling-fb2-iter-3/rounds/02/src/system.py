"""System manager: funds, rider recruitment, order dispatch and simulated time."""

import logging

import config
import globalvar
from order import OrderManager, find_best_rider_for_order
from rider import Rider, STATE_IDLE, STATE_NAMES

logger = logging.getLogger(__name__)


def init_system():
    """Initialise global variables and create the system manager.

    Returns:
        SystemManager: The initialised system.
    """
    globalvar._init()
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("tick", 0)
    system = SystemManager()
    globalvar.set_value("system", system)
    logger.info("System initialised with funds %s", system.funds)
    return system


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time.

    Attributes:
        funds (int): Current fund balance (may become negative).
        rider_id_counter (int): Last issued rider ID.
        is_running (bool): Controls the main loop.
        recruitment_cost (int): Cost deducted for each recruited rider.
        order_manager (OrderManager): Order creation and assignment.
    """

    def __init__(self):
        self.funds = config.INITIAL_FUNDS
        self.rider_id_counter = 0
        self.is_running = True
        self.recruitment_cost = config.RECRUITMENT_COST
        self.order_manager = OrderManager()

    @property
    def riders(self):
        """list[Rider]: Active riders."""
        return globalvar.get_value("riders", [])

    @property
    def orders(self):
        """list[Order]: All orders."""
        return globalvar.get_value("orders", [])

    @property
    def tick(self):
        """int: Current simulated time."""
        return globalvar.get_value("tick", 0)

    def idle_riders(self):
        """Return the list of riders currently in the idle state."""
        return [r for r in self.riders if r.state == STATE_IDLE]

    def recruit_rider(self):
        """Recruit a new rider if the rider cap and funds allow.

        Returns:
            Rider | None: The new rider, or None if recruitment is not possible.
        """
        if len(self.riders) >= config.MAX_RIDERS:
            logger.warning("Rider cap %s reached; no recruitment.",
                           config.MAX_RIDERS)
            return None
        if self.funds < self.recruitment_cost:
            logger.warning("Insufficient funds (%s) to recruit a rider.",
                           self.funds)
            return None
        self.funds -= self.recruitment_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %s; funds now %s",
                    rider.rider_id, self.funds)
        return rider

    def submit_order(self, restaurant, customer):
        """Create an order, recruit a rider if needed, and assign the order.

        Args:
            restaurant (sequence[int]): Restaurant ``[x, y]``.
            customer (sequence[int]): Customer ``[x, y]``.

        Returns:
            dict: Keys "order", "rider", "new_rider", "restaurant", "customer",
            "start", "route", "estimated_time".

        Raises:
            ValueError: If coordinates are invalid.
            RuntimeError: If no rider can take the order.
        """
        order = self.order_manager.create_order(restaurant, customer)
        new_rider = False
        try:
            if not self.idle_riders() and self.recruit_rider() is not None:
                new_rider = True
            rider = find_best_rider_for_order(order)
            if rider is None:
                raise RuntimeError(
                    "no rider can take this order (none available and "
                    "recruitment is not possible)")
            start = rider.position()
            route = self.order_manager.assign_order(order, rider)
        except Exception:
            self.order_manager.discard_order(order)
            raise

        speed = max(rider.speed, 1)
        estimated_time = -(-order.distance // speed)
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "start": start,
            "route": route,
            "estimated_time": estimated_time,
        }

    def step(self):
        """Advance the simulation by one tick.

        Each rider is moved; exceptions raised by a rider are logged and the
        rider is recovered to a consistent state.

        Returns:
            int: The new tick value.
        """
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider %s; recovering.",
                                 rider.rider_id)
                self._recover_rider(rider)
        return self.tick

    def advance(self, ticks):
        """Advance the simulation by several ticks.

        Args:
            ticks (int): Number of ticks to run.

        Returns:
            int: The new tick value.
        """
        for _ in range(ticks):
            self.step()
        return self.tick

    @staticmethod
    def _recover_rider(rider):
        """Reset a rider to a consistent state after an unexpected error."""
        rider.path = []
        rider.special_case = False
        if not rider.orders:
            rider.state = STATE_IDLE
        elif rider.state not in STATE_NAMES:
            rider.state = STATE_IDLE

    def check_consistency(self):
        """Check internal invariants of riders and orders.

        Returns:
            list[str]: Descriptions of detected problems (empty if consistent).
        """
        problems = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in STATE_NAMES:
                problems.append(f"rider {rider.rider_id} has invalid state")
            if rider.state == STATE_IDLE and rider.path:
                problems.append(f"idle rider {rider.rider_id} has a path")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} not linked to rider {rider.rider_id}")
        for order in self.orders:
            if order.status == order.STATUS_COMPLETED and \
                    order.completion_time is None:
                problems.append(f"order {order.id} completed without time")
        return problems

    def stop(self):
        """Request the main loop to terminate."""
        self.is_running = False
        logger.info("System stop requested at tick %s", self.tick)
