"""System-wide initialisation, rider recruitment and simulation stepping."""

import json
import logging
from typing import Any, Dict, List, Optional

import config
import globalvar
from grid_map import Map
from rider import IDLE, PICKING_UP, Rider

logger = logging.getLogger("dispatch.system")


def init_system() -> None:
    """Initialise the global variables used by the simulator.

    Sets system funds, an empty rider list, the rider ID counter (0), the
    running state (True), the simulated tick (0) and an empty order list.
    """
    globalvar._init()
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running_state", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds=%d", config.INITIAL_FUNDS)


class SystemManager:
    """Manages funds, riders and the running state of the simulation.

    Attributes:
        map: The grid map shared by all components.
    """

    def __init__(self, grid_map: Optional[Map] = None) -> None:
        self.map = grid_map or Map()

    # ------------------------------------------------------------ accessors
    def _list(self, key: str) -> List[Any]:
        """Return the list stored under ``key``, creating it when missing."""
        value = globalvar.get_value(key)
        if value is None:
            value = []
            globalvar.set_value(key, value)
        return value

    @property
    def riders(self) -> List[Rider]:
        """List of all riders currently in the fleet."""
        return self._list("riders")

    @property
    def orders(self) -> List[Any]:
        """List of all orders created in this session."""
        return self._list("orders")

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds") or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter") or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def running_state(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running_state", True))

    @running_state.setter
    def running_state(self, value: bool) -> None:
        globalvar.set_value("running_state", bool(value))

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick") or 0)

    @tick.setter
    def tick(self, value: int) -> None:
        globalvar.set_value("tick", int(value))

    # ------------------------------------------------------------ fleet
    def idle_riders(self) -> List[Rider]:
        """Return riders that are idle and hold no orders."""
        return [r for r in self.riders if r.state == IDLE and not r.orders]

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds and fleet capacity allow.

        Returns:
            The newly created Rider, or None when recruitment is not possible.
        """
        if len(self.riders) >= config.MAX_RIDERS:
            logger.info("Recruitment skipped: fleet limit %d reached", config.MAX_RIDERS)
            return None
        if self.funds < config.RIDER_COST:
            logger.info("Recruitment skipped: insufficient funds (%d)", self.funds)
            return None
        self.funds = self.funds - config.RIDER_COST
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    # ------------------------------------------------------------ simulation
    def step(self) -> List[str]:
        """Advance the simulation by one tick.

        Every rider moves once, then state consistency is checked and any
        inconsistency is repaired.

        Returns:
            Messages describing repaired inconsistencies.
        """
        self.tick = self.tick + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # Error recovery: keep the rest of the fleet running.
                logger.exception("Rider %d failed during move; resetting route", rider.rider_id)
                rider.route = []
                rider.special_case = True
        return self.repair()

    def repair(self) -> List[str]:
        """Check and repair rider state consistency.

        Returns:
            Messages describing each repair performed.
        """
        messages: List[str] = []
        for rider in self.riders:
            if not rider.orders and rider.state != IDLE:
                messages.append(f"Rider {rider.rider_id}: state {rider.state} without orders "
                                f"reset to idle")
                rider.state = IDLE
                rider.route = []
                rider.special_case = False
            elif rider.orders and rider.state == IDLE:
                messages.append(f"Rider {rider.rider_id}: orders present while idle; "
                                f"set to picking up")
                rider.state = PICKING_UP
                rider.route = []
        for message in messages:
            logger.warning(message)
        return messages

    # ------------------------------------------------------------ persistence
    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of system parameters and data."""
        return {
            "tick": self.tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the current snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)
