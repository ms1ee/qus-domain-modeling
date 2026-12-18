"""System initialisation, resource management and simulation clock."""

import logging

import globalvar
from config import PARAMS
from order_model import STATUS_COMPLETED
from rider import Rider, STATE_IDLE

logger = logging.getLogger("dispatch.system")


def init_system():
    """Initialise global variables and the grid map for a new session.

    Sets system funds, an empty rider list, the rider ID counter to 0, the
    running flag to True, the simulated clock to 0 and the 8x8 grid
    description.
    """
    globalvar._init()
    globalvar.set_value("funds", PARAMS["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("grid", {
        "map_size": PARAMS["map_size"],
        "cell_size": PARAMS["cell_size"],
        "grid_cells": PARAMS["grid_cells"],
    })
    logger.info("System initialised with funds %d",
                PARAMS["initial_funds"])


class SystemManager:
    """Facade over global system state: funds, riders, clock and checks."""

    @staticmethod
    def funds():
        """Return the current system fund balance."""
        return globalvar.get_value("funds", 0)

    @staticmethod
    def add_funds(amount):
        """Add ``amount`` (may be negative) to the system funds."""
        globalvar.set_value("funds", SystemManager.funds() + int(amount))

    @staticmethod
    def riders():
        """Return the live list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @staticmethod
    def get_rider(rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in SystemManager.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    @staticmethod
    def next_rider_id():
        """Increment and return the rider ID counter."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    @staticmethod
    def is_running():
        """Return the main loop control flag."""
        return bool(globalvar.get_value("running", False))

    @staticmethod
    def stop():
        """Clear the main loop control flag."""
        globalvar.set_value("running", False)

    @staticmethod
    def current_time():
        """Return the simulated tick counter."""
        return globalvar.get_value("time", 0)

    @staticmethod
    def recruit_rider():
        """Recruit a new rider if capacity and funds allow.

        Returns:
            The new Rider, or None if the fleet is full or funds are
            insufficient.
        """
        riders = SystemManager.riders()
        if len(riders) >= PARAMS["max_riders"]:
            logger.warning("Recruitment refused: fleet is at capacity")
            return None
        if SystemManager.funds() < PARAMS["rider_cost"]:
            logger.warning("Recruitment refused: insufficient funds")
            return None
        rider = Rider(SystemManager.next_rider_id())
        SystemManager.add_funds(-PARAMS["rider_cost"])
        riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    @staticmethod
    def advance_tick():
        """Advance the simulated clock by one tick and move all riders.

        Returns:
            The new tick value.
        """
        globalvar.set_value("time", SystemManager.current_time() + 1)
        for rider in list(SystemManager.riders()):
            try:
                rider.move()
            except Exception:  # keep the simulation alive on rider faults
                logger.exception("Rider %d failed to move", rider.rider_id)
        return SystemManager.current_time()

    @staticmethod
    def check_consistency(repair=True):
        """Verify state consistency and optionally repair violations.

        Args:
            repair: If True, fix detected inconsistencies in place.

        Returns:
            List of human-readable issue descriptions.
        """
        issues = []
        seen_ids = set()
        for rider in SystemManager.riders():
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            finished = [o for o in rider.orders
                        if o.status == STATUS_COMPLETED]
            if finished:
                issues.append(f"rider {rider.rider_id} held completed orders")
                if repair:
                    rider.orders[:] = [o for o in rider.orders
                                       if o.status != STATUS_COMPLETED]

            misassigned = [o for o in rider.orders
                           if o.rider_id != rider.rider_id]
            if misassigned:
                issues.append(f"rider {rider.rider_id} held misassigned orders")
                if repair:
                    for order in misassigned:
                        rider.orders.remove(order)
                        order.status = "pending"
                        order.rider_id = None

            if not rider.orders and rider.state != STATE_IDLE:
                issues.append(f"rider {rider.rider_id} idle without orders")
                if repair:
                    rider.reset_idle()
        if issues:
            logger.warning("Consistency issues: %s", issues)
        return issues
