"""Core system manager: funds, rider recruitment and the simulation clock."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from rider import Rider

LOGGER = logging.getLogger(__name__)

RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500


class SystemManager:
    """Owns the system funds, the rider list and the simulation state.

    Attributes:
        order_manager: The OrderManager used for all order operations.
    """

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """System funds (may be negative)."""
        return int(globalvar.get_value("funds"))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID that was handed out."""
        return int(globalvar.get_value("rider_id_counter"))

    @property
    def current_tick(self) -> int:
        """Current simulation tick."""
        return int(globalvar.get_value("current_tick"))

    @property
    def is_running(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("is_running"))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    def stop(self) -> None:
        """Signal the main loop to stop."""
        globalvar.set_value("is_running", False)

    def idle_rider_count(self) -> int:
        """Return the number of riders without active orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def should_recruit(self, pending_count: int) -> bool:
        """Return True if a new rider should be recruited.

        Recruitment happens when funds are at least 300 and the number of
        pending orders exceeds the number of idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.
        """
        return self.funds >= RECRUIT_MIN_FUNDS and pending_count > self.idle_rider_count()

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created Rider.
        """
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        self.funds = self.funds - RECRUIT_COST
        rider = Rider(new_id)
        self.riders.append(rider)
        LOGGER.info("Recruited rider %d; funds now %d", new_id, self.funds)
        return rider

    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider if the recruitment condition holds.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.should_recruit(pending_count):
            return self.recruit_rider()
        return None

    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Increments the clock and moves every rider. An exception raised by a
        single rider is logged and that rider's state is repaired, so the
        other riders keep running.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery must not stop the loop
                LOGGER.exception("Error while moving rider %d; repairing state",
                                 rider.rider_id)
                rider.sync_state()

    def snapshot(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dictionary."""
        riders_data = []
        for rider in self.riders:
            riders_data.append({
                "rider_id": rider.rider_id,
                "x": rider.x,
                "y": rider.y,
                "speed": rider.speed,
                "state": rider.state,
                "special_case": rider.special_case,
                "orders": [o.id for o in rider.orders],
                "log": rider.log,
            })
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": riders_data,
            "pending_order_ids": [o.id for o in self.order_manager.pending_orders()],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }

    def save_state(self, path: str) -> str:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        LOGGER.info("State saved to %s", path)
        return path


def init_system() -> SystemManager:
    """Initialise global variables and return a fresh SystemManager.

    Returns:
        A SystemManager with funds 1000, no riders and the clock at tick 0.
    """
    globalvar._init()
    LOGGER.info("System initialised")
    return SystemManager()
