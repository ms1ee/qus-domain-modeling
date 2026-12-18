"""System initialisation, funds, rider recruitment and persistence."""

import json
import logging
from typing import List, Optional

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialise all core parameters in the global variable store.

    Sets funds, the empty rider list, the rider ID counter, the running
    flag, the simulated time, and the order list and counter.
    """
    globalvar._init()
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_counter", 0)
    logger.info("System initialised with funds=%s", config.INITIAL_FUNDS)


class SystemManager:
    """Manages funds, riders, simulated time and the main-loop state."""

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value: int) -> None:
        """Set the system funds."""
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of rider objects."""
        return globalvar.get_value("riders", [])

    def current_time(self) -> int:
        """Return the simulated tick counter."""
        return globalvar.get_value("time", 0)

    def is_running(self) -> bool:
        """Return the main-loop running flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def next_rider_id(self) -> int:
        """Issue the next unique rider ID."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def idle_riders(self) -> List[Rider]:
        """Return all riders currently free for new orders."""
        return [r for r in self.riders if r.is_idle()]

    def create_rider(self) -> Rider:
        """Create a rider at the initial position and add it to the list."""
        rider = Rider(self.next_rider_id())
        self.riders.append(rider)
        logger.info("Rider %s recruited", rider.rider_id)
        return rider

    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a new rider if funds allow and demand exceeds supply.

        Trigger: funds >= 300 and pending orders > idle riders.
        Cost: 500 deducted from funds.

        Args:
            pending_count: Number of orders still waiting for a rider.

        Returns:
            The newly created Rider, or None if no recruitment happened.
        """
        if self.funds >= config.RECRUIT_FUND_THRESHOLD and \
                pending_count > len(self.idle_riders()):
            self.funds = self.funds - config.RECRUIT_COST
            return self.create_rider()
        return None

    def tick(self) -> None:
        """Advance simulated time by one unit and move every rider."""
        globalvar.set_value("time", self.current_time() + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %s failed to move", rider.rider_id)

    def save_state(self, path: str) -> None:
        """Write parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            ValueError: If the file cannot be written.
        """
        data = {
            "parameters": {
                "funds": self.funds,
                "time": self.current_time(),
                "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
                "order_counter": globalvar.get_value("order_counter", 0),
                "map_size": config.MAP_SIZE,
                "cell_size": config.CELL_SIZE,
                "rider_speed": config.RIDER_SPEED,
                "recruit_threshold": config.RECRUIT_FUND_THRESHOLD,
                "recruit_cost": config.RECRUIT_COST,
            },
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict()
                       for o in globalvar.get_value("orders", [])],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            raise ValueError(f"Could not save state to '{path}': {exc}") \
                from exc
        logger.info("State saved to %s", path)
