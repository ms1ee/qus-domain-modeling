"""System initialization, funds, rider recruitment and simulation clock."""

import json
import logging
import os
from typing import List, Optional

import globalvar
from rider import Rider, STATE_DELIVERING, STATE_IDLE, STATE_PICKING_UP

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_COST = 500
RECRUIT_MIN_FUNDS = 300


class SystemManager:
    """Manages system funds, the rider roster and the simulation clock."""

    def __init__(
        self,
        initial_funds: int = INITIAL_FUNDS,
        recruit_cost: int = RECRUIT_COST,
        recruit_min_funds: int = RECRUIT_MIN_FUNDS,
    ) -> None:
        """Set the starting funds and recruitment parameters.

        Args:
            initial_funds: Starting system funds.
            recruit_cost: Funds deducted per recruited rider.
            recruit_min_funds: Minimum funds required to recruit.
        """
        self.recruit_cost = recruit_cost
        self.recruit_min_funds = recruit_min_funds
        globalvar.set_value("funds", int(initial_funds))

    # ------------------------------------------------------------------ #
    # Properties
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("tick", 0) or 0)

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------ #
    # Rider CRUD
    # ------------------------------------------------------------------ #
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a rider at (400, 400) with an auto-incremented ID."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Rider %s created", counter)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider. Busy riders cannot be removed.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or not rider.is_idle():
            return False
        self.riders.remove(rider)
        logger.info("Rider %s removed", rider_id)
        return True

    def idle_riders(self) -> List[Rider]:
        """Return riders that have no active orders."""
        return [rider for rider in self.riders if rider.is_idle()]

    # ------------------------------------------------------------------ #
    # Recruitment
    # ------------------------------------------------------------------ #
    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider if funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            The newly created Rider, or None if no recruitment happened.
        """
        if pending_count <= len(self.idle_riders()):
            return None
        if self.funds < self.recruit_min_funds:
            return None
        self.funds = self.funds - self.recruit_cost
        rider = self.create_rider()
        logger.info("Recruited rider %s; funds now %s", rider.rider_id, self.funds)
        return rider

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Each rider is moved independently. An exception in one rider is logged
        and does not stop the others (error recovery).
        """
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %s failed during tick; resetting", rider.rider_id)
                rider.state = STATE_IDLE
                rider.special_case = False
        globalvar.set_value("tick", self.tick_count + 1)

    def check_consistency(self) -> List[str]:
        """Verify internal state and return a list of problems (empty if OK)."""
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            current = rider.current_order()
            if rider.state == STATE_IDLE:
                if current is not None and current.status != "assigned":
                    issues.append(f"rider {rider.rider_id} idle but order {current.id} is {current.status}")
            elif rider.state == STATE_PICKING_UP:
                if current is None or current.status != "picking_up":
                    issues.append(f"rider {rider.rider_id} picking up without matching order")
            elif rider.state == STATE_DELIVERING:
                if current is None or current.status != "delivering":
                    issues.append(f"rider {rider.rider_id} delivering without matching order")
            else:
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")

        rider_ids = {rider.rider_id for rider in self.riders}
        for order in globalvar.get_value("orders", []) or []:
            if order.status == "completed" and order.completed_tick is None:
                issues.append(f"order {order.id} completed without completion tick")
            if order.rider_id is not None and order.rider_id not in rider_ids:
                issues.append(f"order {order.id} references missing rider {order.rider_id}")
        return issues

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def save_state(self, path: str) -> str:
        """Write system parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path written to.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "funds": self.funds,
            "tick": self.tick_count,
            "recruit_cost": self.recruit_cost,
            "recruit_min_funds": self.recruit_min_funds,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in (globalvar.get_value("orders", []) or [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
        return path

    def load_config(self, path: str) -> None:
        """Apply system parameters from a JSON configuration file.

        Recognized keys: ``initial_funds``, ``recruit_cost``,
        ``recruit_min_funds``. Unknown keys are ignored.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file is not valid JSON or has invalid values.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")
        if "initial_funds" in data:
            self.funds = int(data["initial_funds"])
        if "recruit_cost" in data:
            self.recruit_cost = int(data["recruit_cost"])
        if "recruit_min_funds" in data:
            self.recruit_min_funds = int(data["recruit_min_funds"])
        logger.info("Configuration loaded from %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialize global state and return the system manager.

    Sets funds to 1000, an empty rider list, rider ID counter 0, running
    state True and tick 0. If ``config_path`` is given and exists, system
    parameters are loaded from it.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    manager = SystemManager()
    if config_path:
        if os.path.exists(config_path):
            try:
                manager.load_config(config_path)
            except (OSError, ValueError, TypeError) as exc:
                logger.warning("Could not load config %s: %s", config_path, exc)
        else:
            logger.warning("Config file %s not found; using defaults", config_path)
    logger.info("System initialized with funds %s", manager.funds)
    return manager
