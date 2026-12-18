"""System management: funds, rider lifecycle, simulation tick and init."""

import logging

import config
import globalvar
from order import OrderManager
from order_model import STATUS_COMPLETED, STATUS_PENDING
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core manager for funds, riders and the simulation state."""

    def get_funds(self) -> int:
        """Return the current system funds."""
        return globalvar.get_value("funds", 0)

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the funds.

        Args:
            amount: Integer amount to add.

        Returns:
            The new fund balance.
        """
        new_value = self.get_funds() + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    def get_riders(self) -> list:
        """Return the list of riders."""
        return globalvar.get_value("riders", [])

    def get_rider(self, rider_id: int):
        """Return the rider with ``rider_id``, or None."""
        for rider in self.get_riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a new idle rider with the next unique ID.

        Returns:
            The newly created Rider.
        """
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.get_riders().append(rider)
        logger.info("rider %s recruited", rider_id)
        return rider

    def check_recruitment(self) -> list:
        """Recruit riders while funds are at or above the threshold.

        Each recruitment deducts ``HIRE_COST`` from the funds.

        Returns:
            List of newly recruited riders (may be empty).
        """
        new_riders = []
        while self.get_funds() >= config.RECRUIT_THRESHOLD:
            self.add_funds(-config.HIRE_COST)
            new_riders.append(self.create_rider())
        return new_riders

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != STATE_IDLE or rider.orders:
            return False
        self.get_riders().remove(rider)
        logger.info("rider %s removed", rider_id)
        return True

    def tick(self) -> int:
        """Advance the simulation by one tick.

        Order: assign pending orders, move every rider, recruit riders
        if funds allow, then run consistency checks.

        Returns:
            The new simulated tick value.
        """
        tick = globalvar.get_value("tick", 0) + 1
        globalvar.set_value("tick", tick)
        try:
            OrderManager.assign_pending()
        except Exception:  # error recovery: keep the simulation running
            logger.exception("order assignment failed at tick %s", tick)
        for rider in list(self.get_riders()):
            try:
                rider.move()
            except Exception:  # error recovery: isolate faulty riders
                logger.exception("rider %s failed at tick %s",
                                 rider.rider_id, tick)
        self.check_recruitment()
        for issue in self.check_consistency():
            logger.warning("consistency: %s", issue)
        return tick

    def check_consistency(self) -> list:
        """Verify the internal state and return a list of problems.

        Returns:
            List of human-readable issue descriptions (empty if healthy).
        """
        issues = []
        riders = self.get_riders()
        ids = [r.rider_id for r in riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in riders:
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is held by rider {rider.rider_id} "
                        f"but records rider {order.rider_id}"
                    )
                if order.status == STATUS_COMPLETED:
                    issues.append(
                        f"completed order {order.id} still on rider "
                        f"{rider.rider_id}"
                    )
        for order in globalvar.get_value("pending_orders", []):
            if order.status != STATUS_PENDING:
                issues.append(f"pending list holds order {order.id} "
                              f"with status {order.status}")
        if not isinstance(self.get_funds(), int):
            issues.append("funds is not an integer")
        return issues

    def is_running(self) -> bool:
        """Return the system running flag."""
        return bool(globalvar.get_value("running", False))

    def shutdown(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)


def init_system() -> None:
    """Initialise global state and the automatic rider recruitment.

    Resets the global store, sets the starting funds, and recruits the
    initial rider(s) when funds reach the recruitment threshold.
    """
    globalvar._init()
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    SystemManager().check_recruitment()
    logger.info("system initialised")
