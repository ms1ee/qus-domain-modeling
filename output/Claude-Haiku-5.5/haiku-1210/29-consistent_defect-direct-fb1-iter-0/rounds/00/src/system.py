"""System-level resource management: funds, rider recruitment and ticks."""

import json
import logging
import os
import tempfile
from typing import Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import Order
from rider import DEFAULT_SPEED, DEFAULT_X, DEFAULT_Y, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_start_x": DEFAULT_X,
    "rider_start_y": DEFAULT_Y,
    "rider_speed": DEFAULT_SPEED,
    "state_file": "simulator_state.json",
}


class SystemManager:
    """Coordinates riders, orders, funds and the simulation clock."""

    def __init__(self, config: Optional[Dict] = None) -> None:
        """Create the manager using global state already initialised.

        Args:
            config: Optional configuration overriding DEFAULT_CONFIG.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.update_config(config)
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------ #
    # Configuration and global state accessors
    # ------------------------------------------------------------------ #
    def update_config(self, config: Dict) -> None:
        """Merge known configuration keys; unknown keys are ignored."""
        for key, value in config.items():
            if key in DEFAULT_CONFIG:
                self.config[key] = value
            else:
                logger.warning("Ignoring unknown config key '%s'", key)

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """List of all riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def tick_count(self) -> int:
        """Current simulated time."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self) -> bool:
        """Main-loop control flag."""
        return globalvar.get_value("running", True)

    def idle_riders(self) -> List[Rider]:
        """Return riders without open orders."""
        return [r for r in self.riders if r.is_idle()]

    def active_orders(self) -> List[Order]:
        """Return orders not yet completed."""
        return self.order_manager.active_orders()

    # ------------------------------------------------------------------ #
    # Recruitment
    # ------------------------------------------------------------------ #
    def recruit_rider(self) -> Rider:
        """Create a new rider at the start location and charge the cost.

        Returns:
            The newly recruited Rider.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(
            counter,
            x=int(self.config["rider_start_x"]),
            y=int(self.config["rider_start_y"]),
            speed=int(self.config["rider_speed"]),
        )
        self.riders.append(rider)
        self.funds = self.funds - int(self.config["recruit_cost"])
        logger.info("Recruited rider #%d; funds now %d", counter, self.funds)
        return rider

    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider when pending orders exceed idle riders and funds allow.

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if pending_count <= len(self.idle_riders()):
            return None
        if self.funds < int(self.config["recruit_min_funds"]):
            return None
        return self.recruit_rider()

    # ------------------------------------------------------------------ #
    # Dispatch and simulation
    # ------------------------------------------------------------------ #
    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a pending order (see OrderManager.create_order)."""
        return self.order_manager.create_order(res_pos, cus_pos)

    def dispatch(self) -> Dict[str, list]:
        """Assign all pending orders, recruiting riders when needed.

        Returns:
            Dict with ``assignments`` (list of (order, rider) tuples) and
            ``recruited`` (list of newly recruited riders).
        """
        assignments = []
        recruited = []
        pending = self.order_manager.pending_orders()
        remaining = len(pending)
        for order in pending:
            new_rider = self.maybe_recruit(remaining)
            if new_rider is not None:
                recruited.append(new_rider)
            remaining -= 1
            rider = self.order_manager.assign(order)
            if rider is not None:
                assignments.append((order, rider))
        return {"assignments": assignments, "recruited": recruited}

    def tick(self) -> Dict[str, list]:
        """Advance the simulation by one time unit.

        Each rider moves once, then pending orders are dispatched. Errors in a
        single rider are logged and do not stop the simulation.

        Returns:
            The dispatch result of this tick.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: isolate faulty rider
                logger.exception("Rider #%d failed during tick", rider.rider_id)
        return self.dispatch()

    def check_consistency(self) -> List[str]:
        """Check and repair state consistency across all riders.

        Returns:
            Descriptions of repaired issues (empty if all is well).
        """
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("Funds were not an integer; reset to 0")
            self.funds = 0
        for rider in self.riders:
            issues.extend(rider.check_consistency())
        for issue in issues:
            logger.warning(issue)
        return issues

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def save_state(self, path: Optional[str] = None) -> str:
        """Write system parameters, riders and order history to JSON.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            The path written.
        """
        path = path or self.config["state_file"]
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders],
        }
        directory = os.path.dirname(os.path.abspath(path))
        fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            os.replace(tmp_path, path)
        except OSError:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
        logger.info("State saved to %s", path)
        return path


def init_system(config: Optional[Dict] = None) -> SystemManager:
    """Initialise global variables and return a ready SystemManager.

    Sets system funds to the configured initial value (default 1000), an empty
    rider list, rider ID counter 0, running state True and tick 0.

    Args:
        config: Optional configuration overrides.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    merged = dict(DEFAULT_CONFIG)
    if config:
        merged.update({k: v for k, v in config.items() if k in DEFAULT_CONFIG})
    globalvar.set_value("funds", int(merged["initial_funds"]))
    return SystemManager(merged)
