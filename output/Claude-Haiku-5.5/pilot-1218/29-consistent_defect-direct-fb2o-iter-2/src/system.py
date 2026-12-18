"""System resource management: funds, rider pool, clock, and persistence.

``SystemManager`` is a stateless facade over the values in ``globalvar``.
It implements automatic rider recruitment, rider CRUD operations, the main
simulation tick, consistency checks, and JSON save/load.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from rider import Rider, STATE_IDLE, VALID_STATES

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 500


def init_system() -> None:
    """Initialize the system: reset global variables to default values.

    Sets funds to 1000, the rider list to empty, the rider ID counter to 0,
    the running flag to True, and the simulated time to 0.
    """
    globalvar._init()
    logger.info("System initialized with funds=%d", INITIAL_FUNDS)


class SystemManager:
    """Manages funds, riders, the simulation clock, and persistence."""

    # ------------------------------------------------------------------
    # Funds and flags
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def _set_funds(self, amount: int) -> None:
        """Set system funds to the given integer amount."""
        globalvar.set_value("funds", int(amount))

    def add_funds(self, amount: int) -> None:
        """Add (or subtract, if negative) an amount to system funds."""
        self._set_funds(self.funds + int(amount))

    @property
    def running(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    def current_time(self) -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("time", 0))

    # ------------------------------------------------------------------
    # Rider pool (CRUD)
    # ------------------------------------------------------------------
    @property
    def riders(self) -> List[Rider]:
        """The live list of riders."""
        return globalvar.get_value("riders")

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None if not found."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self) -> int:
        """Return the number of riders that are idle and have no orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def can_recruit(self) -> bool:
        """Return True if funds meet the recruitment threshold."""
        threshold = globalvar.get_value("recruit_threshold", RECRUIT_THRESHOLD)
        return self.funds >= threshold

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost, and register it.

        Returns:
            The newly created rider.
        """
        cost = globalvar.get_value("recruit_cost", RECRUIT_COST)
        new_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        self._set_funds(self.funds - cost)
        logger.info("Recruited rider %d (funds now %d)", new_id, self.funds)
        return rider

    def recruit_if_needed(self, pending_count: int) -> int:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            Number of riders recruited.
        """
        recruited = 0
        idle = self.idle_rider_count()
        while self.can_recruit() and pending_count > idle:
            self.recruit_rider()
            recruited += 1
            idle += 1
        return recruited

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the pool.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False if it was missing or busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None or not rider.is_idle():
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        A failure in one rider is logged and does not stop the others.

        Returns:
            The new simulation tick.
        """
        globalvar.set_value("time", self.current_time() + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive
                logger.exception("Tick failed for rider %d", rider.rider_id)
        return self.current_time()

    # ------------------------------------------------------------------
    # Consistency and recovery
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Check and repair the system state.

        Repairs performed: removes duplicate rider IDs, resets invalid rider
        states, resets states that have no active order to idle, ensures the
        rider ID counter is at least the largest rider ID, and ensures funds
        are an integer.

        Returns:
            Human readable descriptions of the issues that were repaired.
        """
        issues: List[str] = []

        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("Funds were not an integer; reset to 0")
            self._set_funds(0)

        riders = self.riders
        seen = set()
        unique: List[Rider] = []
        for rider in riders:
            if rider.rider_id in seen:
                issues.append(f"Duplicate rider id {rider.rider_id} removed")
                continue
            seen.add(rider.rider_id)
            unique.append(rider)
        if len(unique) != len(riders):
            riders[:] = unique

        for rider in riders:
            if rider.state not in VALID_STATES:
                issues.append(f"Rider #{rider.rider_id} had invalid state "
                              f"{rider.state}; reset to idle")
                rider.state = STATE_IDLE
            if rider.state != STATE_IDLE and rider.active_order() is None:
                issues.append(f"Rider #{rider.rider_id} was "
                              f"{rider.state_name()} without an active order; "
                              "reset to idle")
                rider.state = STATE_IDLE
                rider.special_case = False

        max_id = max((r.rider_id for r in riders), default=0)
        if int(globalvar.get_value("rider_id_counter", 0)) < max_id:
            issues.append("Rider ID counter was behind; corrected")
            globalvar.set_value("rider_id_counter", max_id)

        for issue in issues:
            logger.warning(issue)
        return issues

    # ------------------------------------------------------------------
    # Persistence (JSON)
    # ------------------------------------------------------------------
    def load_config(self, path: str) -> bool:
        """Load system parameters from a JSON configuration file.

        Recognized keys (at the top level or under "system"):
        ``initial_funds``, ``recruit_threshold``, ``recruit_cost``.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            True if the file was loaded, False otherwise.
        """
        if not os.path.exists(path):
            logger.warning("Configuration file %s not found; using defaults",
                           path)
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read configuration %s: %s", path, exc)
            return False
        params = data.get("system", data) if isinstance(data, dict) else {}
        try:
            if "initial_funds" in params:
                self._set_funds(int(params["initial_funds"]))
            if "recruit_threshold" in params:
                globalvar.set_value("recruit_threshold",
                                    int(params["recruit_threshold"]))
            if "recruit_cost" in params:
                globalvar.set_value("recruit_cost", int(params["recruit_cost"]))
        except (TypeError, ValueError) as exc:
            logger.warning("Invalid value in configuration: %s", exc)
            return False
        logger.info("Loaded configuration from %s", path)
        return True

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of riders, orders, and funds."""
        return {
            "time": self.current_time(),
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }

    def save_state(self, path: str) -> bool:
        """Write the current snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.snapshot(), handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True
