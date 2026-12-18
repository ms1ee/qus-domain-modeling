"""System-level state management: initialisation, funds, riders, clock and
automatic rider recruitment.
"""

import logging
from typing import List, Optional

import constants as c
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialise all global parameters for a fresh simulation.

    Sets funds to 1000, an empty rider list, rider id counter to 0, the
    running flag to True, the clock to tick 0, and empty order lists.
    """
    globalvar._init()
    globalvar.set_value("funds", c.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    logger.info("System initialised with funds=%d", c.INITIAL_FUNDS)


class SystemManager:
    """Manages funds, the rider pool, the simulated clock and recruitment.

    All state is kept in the ``globalvar`` store so that other modules see
    a single consistent view.
    """

    # Funds ----------------------------------------------------------------
    def funds(self) -> int:
        """Return the current system fund balance."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the fund balance."""
        new_value = self.funds() + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    # Run state ------------------------------------------------------------
    def is_running(self) -> bool:
        """Return True while the main loop should continue."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def tick(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    # Riders ---------------------------------------------------------------
    def riders(self) -> List[Rider]:
        """Return the live rider list."""
        return globalvar.get_value("riders", [])

    def idle_riders(self) -> List[Rider]:
        """Return riders that are free: idle and with no active orders."""
        return [
            r for r in self.riders()
            if r.state == c.STATE_IDLE and not r.active_orders()
        ]

    def next_rider_id(self) -> int:
        """Issue the next unique rider identifier."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def create_rider(self) -> Rider:
        """Create a new rider at the spawn point and add it to the pool."""
        rider = Rider(self.next_rider_id())
        self.riders().append(rider)
        return rider

    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider if funds allow and demand exceeds idle capacity.

        Trigger: funds >= 300 and pending orders > idle riders.
        Cost: 500 (funds may become negative).

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            The newly created rider, or None if no recruitment happened.
        """
        idle = len(self.idle_riders())
        if self.funds() >= c.RECRUIT_MIN_FUNDS and pending_count > idle:
            self.add_funds(-c.RECRUIT_COST)
            rider = self.create_rider()
            logger.info(
                "Recruited rider %d (cost %d, funds now %d)",
                rider.rider_id, c.RECRUIT_COST, self.funds(),
            )
            return rider
        return None

    # Clock ----------------------------------------------------------------
    def advance(self) -> int:
        """Advance the simulation by one tick and move every rider.

        Errors raised by an individual rider are logged and the rider is
        recovered so that the rest of the system keeps running.

        Returns:
            The new tick value.
        """
        globalvar.set_value("tick", self.tick() + 1)
        for rider in list(self.riders()):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery must not stop the loop
                logger.exception("Error while moving rider %d", rider.rider_id)
                rider.recover()
        return self.tick()
