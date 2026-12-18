"""System-level resource management: funds, rider pool, clock and persistence."""

import json
import logging

import config
import globalvar
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise the global variables with default system parameters.

    Sets system funds, an empty rider list, the rider id counter (0), the
    running flag (True), the simulated clock (0) and the order history.
    """
    globalvar._init()
    globalvar.set_value("system_funds", config.get_param("initial_funds"))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds=%s", config.get_param("initial_funds"))


class SystemManager:
    """Facade over the global state for funds, riders, clock and persistence."""

    def __init__(self):
        """Ensure the global store is initialised."""
        if globalvar.get_value("riders") is None:
            init_system()

    # ----- funds -----
    def get_funds(self):
        """Return the current system fund balance (may be negative)."""
        return globalvar.get_value("system_funds", 0)

    def _set_funds(self, value):
        globalvar.set_value("system_funds", int(value))

    # ----- rider CRUD -----
    def get_riders(self):
        """Return the list of riders currently managed by the system."""
        return globalvar.get_value("riders", [])

    def get_rider(self, rider_id):
        """Return the rider with the given id, or None if absent."""
        for rider in self.get_riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def can_recruit(self):
        """Return True if funds and capacity allow recruiting one more rider."""
        return (len(self.get_riders()) < config.get_param("max_riders")
                and self.get_funds() >= config.get_param("recruit_cost"))

    def recruit_rider(self):
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created Rider.

        Raises:
            RuntimeError: If recruitment is not currently possible.
        """
        if not self.can_recruit():
            raise RuntimeError("cannot recruit a rider: insufficient funds or capacity")
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self._set_funds(self.get_funds() - config.get_param("recruit_cost"))
        self.get_riders().append(rider)
        logger.info("Recruited rider %d at (%d, %d)", rider.rider_id, rider.x, rider.y)
        return rider

    def remove_rider(self, rider_id):
        """Dismiss an idle rider that has no assigned orders.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.get_riders().remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    # ----- clock and main loop state -----
    def current_tick(self):
        """Return the simulated time in ticks."""
        return globalvar.get_value("tick", 0)

    def advance_tick(self):
        """Advance the simulation by one tick and move every rider.

        Each rider is protected individually so that one failing rider does
        not stop the whole simulation (error recovery).

        Returns:
            The new tick value.
        """
        tick = self.current_tick() + 1
        globalvar.set_value("tick", tick)
        riders = list(self.get_riders())
        for rider in riders:
            occupied = {other.position for other in riders
                        if other is not rider and other.orders}
            try:
                rider.move(occupied)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %d failed during tick %d; recovering",
                                 rider.rider_id, tick)
                self._recover_rider(rider)
        return tick

    def _recover_rider(self, rider):
        """Restore a rider to a consistent state after an unexpected error."""
        if not rider.orders:
            rider.state = IDLE
        rider.special_case = False
        rider.wait_ticks = 0

    def is_running(self):
        """Return the running flag that controls the main loop."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def check_consistency(self):
        """Verify and repair the relationships between riders and orders.

        Returns:
            List of human readable descriptions of issues found and repaired.
        """
        issues = []
        for rider in self.get_riders():
            if not rider.orders and rider.state != IDLE:
                issues.append(f"rider {rider.rider_id} had state {rider.state} "
                              "without orders; reset to idle")
                rider.state = IDLE
                rider.special_case = False
            for order in list(rider.orders):
                if order.status == "completed":
                    issues.append(f"completed order {order.id} still held by "
                                  f"rider {rider.rider_id}; removed")
                    rider.orders.remove(order)
                elif order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} rider mismatch; fixed to "
                                  f"rider {rider.rider_id}")
                    order.rider_id = rider.rider_id
        for issue in issues:
            logger.warning("Consistency repair: %s", issue)
        return issues

    # ----- persistence -----
    def save_state(self, path):
        """Write parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "params": dict(config.PARAMS),
            "system_funds": self.get_funds(),
            "tick": self.current_tick(),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.get_riders()],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
