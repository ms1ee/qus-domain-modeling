"""System manager: funds, rider recruitment, rider CRUD, clock and persistence."""

import json
import logging
import os

import config
import globalvar
from order_model import COMPLETED
from rider import IDLE, PICKING_UP, STATE_NAMES, Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Core coordinator for funds, riders, orders, clock and system state."""

    @property
    def funds(self) -> int:
        """Return the current system fund balance (may be negative)."""
        return globalvar.get_value("funds")

    @funds.setter
    def funds(self, value: int) -> None:
        """Set the system fund balance."""
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> list:
        """Return the live list of riders."""
        return globalvar.get_value("riders")

    @property
    def orders(self) -> list:
        """Return the order history."""
        return globalvar.get_value("orders")

    @property
    def tick_count(self) -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("tick")

    @property
    def running(self) -> bool:
        """Return the system running flag."""
        return globalvar.get_value("running")

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def get_rider(self, rider_id: int):
        """Return the rider with ``rider_id`` or None.

        Args:
            rider_id: Rider identifier.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a rider with the next unique ID and add it to the list.

        Returns:
            The newly created :class:`Rider`.
        """
        counter = globalvar.get_value("rider_id_counter") + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Recruited rider #%d", counter)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if removed, False if no such rider exists.

        Raises:
            RuntimeError: If the rider is busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            return False
        if rider.state != IDLE or rider.orders:
            raise RuntimeError(f"rider {rider_id} is busy and cannot be removed")
        self.riders.remove(rider)
        logger.info("Removed rider #%d", rider_id)
        return True

    def check_recruitment(self):
        """Hire a rider when funds reach the hiring threshold.

        The hiring cost is deducted from funds when a rider is recruited.

        Returns:
            The newly hired :class:`Rider`, or None if funds are too low.
        """
        if self.funds >= int(config.SETTINGS["rider_hire_threshold"]):
            self.funds = self.funds - int(config.SETTINGS["rider_hire_cost"])
            return self.create_rider()
        return None

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Increments the clock, moves every rider and checks recruitment. An
        exception in one rider is logged and that rider is recovered, so the
        other riders keep running.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider %d", rider.rider_id)
                rider.recover()
        hired = self.check_recruitment()
        if hired is not None:
            logger.info("Automatic recruitment: rider #%d", hired.rider_id)

    def check_consistency(self) -> list:
        """Verify and repair consistency between riders and orders.

        Returns:
            List of human-readable descriptions of repaired issues.
        """
        issues = []
        for rider in self.riders:
            active = [o for o in rider.orders if o.status != COMPLETED]
            if len(active) != len(rider.orders):
                rider.orders = active
                issues.append(f"rider #{rider.rider_id}: removed completed "
                              "orders from queue")
            if not rider.orders and rider.state != IDLE:
                rider.state = IDLE
                issues.append(f"rider #{rider.rider_id}: reset to idle")
            if rider.orders and rider.state == IDLE:
                rider.state = PICKING_UP
                issues.append(f"rider #{rider.rider_id}: restored picking up")
        return issues

    def snapshot(self) -> dict:
        """Return the current system state as a dictionary.

        Returns:
            Dictionary with funds, tick, rider count and per-rider details.
        """
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_count": len(self.riders),
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "state_name": STATE_NAMES.get(rider.state, "unknown"),
                    "orders": [order.id for order in rider.orders],
                }
                for rider in self.riders
            ],
        }

    def save_state(self, path: str) -> None:
        """Persist settings, funds, riders and order history as JSON.

        The file is written atomically through a temporary file.

        Args:
            path: Destination JSON file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "settings": config.SETTINGS,
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders],
        }
        temp_path = f"{path}.tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)


def init_system() -> SystemManager:
    """Initialise global variables and return a ready system manager.

    Resets the global store to its startup values (funds, empty rider list,
    rider ID counter 0, running True, tick 0).

    Returns:
        A new :class:`SystemManager`.
    """
    globalvar._init()
    logger.info("System initialised with funds %s",
                globalvar.get_value("funds"))
    return SystemManager()
