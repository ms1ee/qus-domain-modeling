"""System-level state management and simulation orchestration."""

import logging

import globalvar
from config import DEFAULT_CONFIG
from order import OrderManager
from rider import Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Manages funds, riders, orders and the simulated clock.

    Attributes:
        settings: Configuration parameters in use.
        order_manager: The OrderManager owning all orders.
    """

    def __init__(self, settings=None):
        self.settings = dict(DEFAULT_CONFIG)
        if settings:
            self.settings.update(settings)
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """Current system funds (int, may be negative)."""
        return globalvar.get_value("funds")

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """The list of riders managed by the system."""
        return globalvar.get_value("riders")

    @property
    def rider_id_counter(self):
        """The last rider ID handed out."""
        return globalvar.get_value("rider_id_counter")

    @property
    def current_tick(self):
        """The current simulated time."""
        return globalvar.get_value("current_tick")

    @property
    def is_running(self):
        """True while the main loop should keep running."""
        return globalvar.get_value("is_running")

    def shutdown(self):
        """Request the main loop to stop."""
        globalvar.set_value("is_running", False)

    def create_rider(self):
        """Create a new idle rider with a unique ID and register it."""
        counter = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self.settings["rider_speed"]))
        self.riders.append(rider)
        logger.info("rider %s recruited", counter)
        return rider

    def recruit_riders(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruitment costs ``rider_cost`` from the funds.

        Returns:
            List of newly created riders.
        """
        new_riders = []
        threshold = int(self.settings["recruit_threshold"])
        cost = max(1, int(self.settings["rider_cost"]))
        while self.funds >= threshold:
            self.funds = self.funds - cost
            new_riders.append(self.create_rider())
        return new_riders

    def submit_order(self, res_pos, cus_pos):
        """Accept a new order: add the order fee, recruit, and assign.

        Args:
            res_pos: [restaurant_x, restaurant_y].
            cus_pos: [customer_x, customer_y].

        Returns:
            Tuple (order, rider_or_None, new_riders).
        """
        self.funds = self.funds + int(self.settings["order_fee"])
        new_riders = self.recruit_riders()
        order = self.order_manager.create_order(res_pos, cus_pos, self.current_tick)
        rider = self.order_manager.assign_order(order)
        return order, rider, new_riders

    def _occupancy(self):
        """Map each rider position to the lowest rider ID standing there."""
        occupied = {}
        for rider in self.riders:
            pos = (rider.x, rider.y)
            if pos not in occupied or rider.rider_id < occupied[pos]:
                occupied[pos] = rider.rider_id
        return occupied

    def tick(self):
        """Advance the simulation by one tick.

        Every rider moves once (in ID order); errors are isolated per rider
        and the rider is recovered. Pending orders are then re-assigned and
        recruitment is re-checked.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in sorted(self.riders, key=lambda r: r.rider_id):
            try:
                rider.move(occupied=self._occupancy())
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("rider %s failed during tick", rider.rider_id)
                rider.recover()
        self.order_manager.assign_pending()
        self.recruit_riders()


def init_system(settings=None):
    """Initialise global variables and return a new SystemManager.

    Args:
        settings: Optional configuration overrides.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    return SystemManager(settings)
