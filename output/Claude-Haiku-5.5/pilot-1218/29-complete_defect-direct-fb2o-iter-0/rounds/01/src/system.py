"""System initialisation and core resource management (funds, riders, time)."""

import json
import logging

import config
import globalvar
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, rider recruitment, simulated time and persistence.

    All state is kept in the global variable store so that other modules can
    access it through :mod:`globalvar`.
    """

    @property
    def funds(self):
        """int: Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def tick_count(self):
        """int: Current simulated time."""
        return globalvar.get_value("tick", 0)

    def add_funds(self, amount):
        """Adjust the fund balance by ``amount`` (negative to spend).

        Args:
            amount (int): Amount to add.
        """
        globalvar.set_value("funds", self.funds + int(amount))

    def riders(self):
        """Return the live rider list."""
        return globalvar.get_list("riders")

    def get_rider(self, rider_id):
        """Return the rider with the given id, or None."""
        for rider in self.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self):
        """Create a new idle rider with an auto-incremented id.

        Returns:
            Rider: The created rider.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders().append(rider)
        logger.info("Recruited rider %s", counter)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider from the system.

        Args:
            rider_id (int): Identifier of the rider to remove.

        Raises:
            KeyError: If no such rider exists.
            RuntimeError: If the rider still has orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise KeyError(f"Rider {rider_id} does not exist")
        if rider.orders or rider.state != STATE_IDLE:
            raise RuntimeError(f"Rider {rider_id} is still busy")
        self.riders().remove(rider)

    def recruit_if_needed(self):
        """Hire a new rider when funds reach the hiring threshold.

        Returns:
            Rider | None: The newly hired rider, or None if funds are too low.
        """
        if self.funds >= config.HIRE_THRESHOLD:
            self.add_funds(-config.HIRE_COST)
            return self.create_rider()
        return None

    def is_running(self):
        """Return the system running flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def tick(self):
        """Advance simulated time by one unit and move every rider.

        Exceptions raised by a rider are logged and the rider is reset to a
        consistent idle state so that the rest of the system keeps running.

        Returns:
            int: The new simulated time.
        """
        new_tick = self.tick_count + 1
        globalvar.set_value("tick", new_tick)
        for rider in list(self.riders()):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Error while moving rider %s; resetting", rider.rider_id)
                rider.state = STATE_IDLE
                rider.path = []
                rider.special_case = False
        return new_tick

    def state_snapshot(self):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "tick": self.tick_count,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "orders": [o.id for o in r.orders],
                    "special_case": r.special_case,
                }
                for r in self.riders()
            ],
            "orders": [o.to_dict() for o in globalvar.get_list("orders")],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path (str): Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.state_snapshot(), handle, indent=2)
        logger.info("Saved state to %s", path)


def init_system():
    """Initialise global variables, the system manager and the first rider.

    Sets up the rider list, rider id counter, running state, simulated time
    and funds, then runs the recruitment check once.
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("system_manager", manager)
    manager.recruit_if_needed()
    logger.info("System initialised with funds=%s", manager.funds)


def get_manager():
    """Return the active SystemManager, creating the system if necessary.

    Returns:
        SystemManager: The system manager instance.
    """
    manager = globalvar.get_value("system_manager")
    if manager is None:
        init_system()
        manager = globalvar.get_value("system_manager")
    return manager
