"""System initialisation, funds management, rider recruitment and ticking."""

import json
import logging
from typing import List, Optional

import globalvar
from order import OrderManager
from rider import DEFAULT_SPEED, IDLE, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_COST = 300
RECRUIT_THRESHOLD = 300
MAP_SIZE = 800
CELL_SIZE = 100


def init_system() -> None:
    """Initialise the global system parameters to their startup values.

    Sets funds to 1000, an empty rider list, rider ID counter to 0, the running
    state to True, the tick counter to 0 and empty order lists.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    logger.info("System initialised with funds=%d", INITIAL_FUNDS)


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self) -> None:
        """Create the system manager with its order manager."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self) -> List[Rider]:
        """List of all riders."""
        return globalvar.get_value("riders") or []

    @property
    def tick_count(self) -> int:
        """Current simulated time."""
        return globalvar.get_value("tick", 0)

    def idle_rider_count(self) -> int:
        """Return the number of riders that are idle and have no orders."""
        return sum(1 for rider in self.riders
                   if rider.state == IDLE and not rider.orders)

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def should_recruit(self) -> bool:
        """Return True when funds allow and pending orders exceed idle riders."""
        return (self.funds >= RECRUIT_THRESHOLD
                and self.order_manager.pending_count() > self.idle_rider_count())

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created Rider.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=DEFAULT_SPEED)
        self.riders.append(rider)
        globalvar.set_value("funds", self.funds - RECRUIT_COST)
        logger.info("Recruited R%d, funds now %d", counter, self.funds)
        return rider

    def process_pending(self) -> int:
        """Dispatch pending orders and recruit riders while required.

        Returns:
            Number of riders recruited during this call.
        """
        self.order_manager.dispatch_pending()
        recruited = 0
        while self.should_recruit():
            self.recruit_rider()
            recruited += 1
            self.order_manager.dispatch_pending()
        return recruited

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    @staticmethod
    def _recover_rider(rider: Rider) -> None:
        """Restore a rider to a consistent state after an unexpected error."""
        if not rider.orders:
            rider.state = IDLE
        rider.special_case = False

    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Every rider moves one step. Errors in one rider are logged and
        recovered so the remaining riders keep running.
        """
        if not globalvar.get_value("running", True):
            return
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Error while moving R%d; recovering",
                                 rider.rider_id)
                self._recover_rider(rider)
        self.process_pending()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Save system parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "config": {
                "initial_funds": INITIAL_FUNDS,
                "recruit_cost": RECRUIT_COST,
                "recruit_threshold": RECRUIT_THRESHOLD,
                "rider_speed": DEFAULT_SPEED,
                "map_size": MAP_SIZE,
                "cell_size": CELL_SIZE,
            },
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in globalvar.get_value("orders") or []],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
