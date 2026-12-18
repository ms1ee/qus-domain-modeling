"""System management: funds, rider recruitment, simulation clock and state."""

import json
import logging
from typing import Any, List, Optional

import globalvar
from path_planner import GridMap
from rider import STATE_IDLE, Rider

LOGGER = logging.getLogger(__name__)
INITIAL_FUNDS = 1000
RECRUITMENT_COST = 200
MAX_RIDERS = 10


class SystemManager:
    """Core manager for funds, riders, the clock and the running state.

    Mutable values are kept in the globalvar store so every module sees the
    same state.

    Attributes:
        grid_map: The 8x8 grid map of the 800x800 coordinate system.
        recruitment_cost: Funds deducted for each new rider.
        max_riders: Maximum number of riders the system will recruit.
    """

    def __init__(self) -> None:
        """Create the manager with default configuration values."""
        self.grid_map = GridMap()
        self.recruitment_cost = RECRUITMENT_COST
        self.max_riders = MAX_RIDERS

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("is_running", False))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders", [])

    def stop(self) -> None:
        """Request that the main loop terminate."""
        self.is_running = False

    def next_rider_id(self) -> int:
        """Increment the rider ID counter and return the new unique ID."""
        self.rider_id_counter = self.rider_id_counter + 1
        return self.rider_id_counter

    def has_idle_rider(self) -> bool:
        """Return True when at least one rider is idle without orders."""
        return any(
            r.state == STATE_IDLE and not r.orders for r in self.riders
        )

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if the funds and rider cap allow it.

        Returns:
            The newly created Rider, or None when recruitment is not possible.
        """
        if len(self.riders) >= self.max_riders:
            LOGGER.info("recruitment skipped: rider cap %d reached", self.max_riders)
            return None
        if self.funds < self.recruitment_cost:
            LOGGER.info("recruitment skipped: insufficient funds (%d)", self.funds)
            return None
        self.funds = self.funds - self.recruitment_cost
        rider = Rider(self.next_rider_id())
        self.riders.append(rider)
        LOGGER.info("recruited rider %s", rider.rider_id)
        return rider

    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        Exceptions raised by a rider are logged and the rider is recovered,
        so one faulty rider cannot stop the whole simulation.

        Returns:
            The new value of the simulation clock.
        """
        self.current_tick = self.current_tick + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                LOGGER.exception("rider %s failed; recovering", rider.rider_id)
                rider.recover()
        return self.current_tick

    def step(self, count: int = 1) -> int:
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to run (must be positive).

        Returns:
            The simulation clock after the last tick.
        """
        for _ in range(max(0, int(count))):
            self.tick()
        return self.current_tick

    def check_consistency(self) -> List[str]:
        """Check the system state and return a list of problems found.

        Returns:
            Human-readable issue descriptions; an empty list means consistent.
        """
        issues: List[str] = []
        riders = self.riders
        ids = [r.rider_id for r in riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider IDs detected")
        for rider in riders:
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(
                    f"rider #{rider.rider_id} is {rider.status_name} without orders"
                )
        for order in globalvar.get_value("orders", []):
            if order.status == "completed" or order.rider_id is None:
                continue
            if order.rider_id not in ids:
                issues.append(
                    f"order {order.id} references missing rider #{order.rider_id}"
                )
        return issues

    def save_state(self, path: str) -> bool:
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        state: dict = {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "recruitment_cost": self.recruitment_cost,
            "max_riders": self.max_riders,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(state, handle, indent=2)
        except OSError as exc:
            LOGGER.error("failed to save state to %s: %s", path, exc)
            return False
        LOGGER.info("state saved to %s", path)
        return True


def init_system() -> SystemManager:
    """Initialise global state and return a ready SystemManager.

    Resets the global store, sets the starting funds, an empty rider list,
    the rider ID counter to 0, the running flag to True and the clock to 0.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    manager = SystemManager()
    manager.funds = INITIAL_FUNDS
    manager.rider_id_counter = 0
    manager.is_running = True
    manager.current_tick = 0
    LOGGER.info("system initialised with funds %d", INITIAL_FUNDS)
    return manager
