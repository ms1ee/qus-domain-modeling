"""System initialization, rider resource management and the simulation clock."""

import logging
from typing import List, Optional

from config import DEFAULT_CONFIG
from globalvar import _init, get_value, set_value
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, riders and the simulation tick.

    Riders are recruited automatically whenever system funds reach the
    recruitment threshold. Each recruitment consumes the recruitment cost.
    """

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.orders = OrderManager()

    @property
    def funds(self) -> int:
        """Return the current system fund balance."""
        return int(get_value("funds", 0) or 0)

    @property
    def riders(self) -> list:
        """Return the live rider list."""
        return get_value("riders")

    @property
    def tick_count(self) -> int:
        """Return the current simulation tick."""
        return int(get_value("tick", 0) or 0)

    def add_funds(self, amount: int) -> int:
        """Add (or subtract, if negative) funds.

        Args:
            amount: Integer amount to add.

        Returns:
            The new fund balance.
        """
        set_value("funds", self.funds + int(amount))
        return self.funds

    def create_rider(self) -> Rider:
        """Create a new idle rider with a unique ID and register it.

        Returns:
            The newly created Rider.
        """
        rider_id = int(get_value("rider_id_counter", 0) or 0) + 1
        set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id, speed=int(get_value("rider_speed", 50) or 50))
        self.riders.append(rider)
        logger.info("rider %d recruited", rider_id)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None.

        Args:
            rider_id: Identifier to look up.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders from the system.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders or rider.state != 0:
            return False
        self.riders.remove(rider)
        logger.info("rider %d removed", rider_id)
        return True

    def try_recruit(self) -> Optional[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Returns:
            The last rider created, or None if no rider was recruited.
        """
        threshold = int(get_value("recruit_threshold", 300))
        cost = int(get_value("recruit_cost", 300))
        created: Optional[Rider] = None
        if cost <= 0:
            return None
        while self.funds >= threshold:
            created = self.create_rider()
            self.add_funds(-cost)
        return created

    def tick(self) -> int:
        """Advance the whole simulation by one unit of time.

        Order: advance the clock, recruit riders if funded, dispatch queued
        orders, then move every rider.

        Returns:
            The new simulation tick.
        """
        set_value("tick", self.tick_count + 1)
        self.try_recruit()
        self.orders.dispatch_pending()
        for rider in list(self.riders):
            rider.move()
        return self.tick_count


def init_system(config: Optional[dict] = None) -> SystemManager:
    """Initialize global state and return a ready-to-use system manager.

    Args:
        config: Optional parameter overrides (see config.DEFAULT_CONFIG).

    Returns:
        The initialized SystemManager, with the first rider recruited if
        the initial funds meet the threshold.
    """
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    _init()
    set_value("funds", int(cfg["initial_funds"]))
    set_value("order_fee", int(cfg["order_fee"]))
    set_value("recruit_threshold", int(cfg["recruit_threshold"]))
    set_value("recruit_cost", int(cfg["recruit_cost"]))
    set_value("rider_speed", int(cfg["rider_speed"]))
    set_value("max_ticks_per_order", int(cfg["max_ticks_per_order"]))
    manager = SystemManager()
    manager.try_recruit()
    logger.info("system initialized with funds=%d", manager.funds)
    return manager
