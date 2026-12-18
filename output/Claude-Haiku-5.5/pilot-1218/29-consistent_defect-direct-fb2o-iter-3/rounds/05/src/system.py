"""System initialisation, funds management, rider recruitment and clock.

The SystemManager owns the global simulation state (funds, riders, running
flag, tick counter) and provides rider CRUD operations, automatic recruitment,
the tick loop, consistency checks and JSON persistence.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from rider import RIDER_IDLE, Rider

logger = logging.getLogger(__name__)

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "config.json")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "rider_start_x": 450,
    "rider_start_y": 400,
}


def load_config(path: str = CONFIG_PATH) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored; missing keys take their default values.
    """
    config = dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            config.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
    except FileNotFoundError:
        logger.info("Config file %s not found; using defaults.", path)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.", path, exc)
    return config


class SystemManager:
    """Manages funds, riders, the simulated clock and system state."""

    def __init__(self, config: Dict[str, Any]) -> None:
        """Create a manager bound to the global variable table.

        Args:
            config: System parameters (see DEFAULT_CONFIG).
        """
        self.config = config

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    # ------------------------------------------------------------------
    # Rider CRUD and recruitment
    # ------------------------------------------------------------------
    def idle_rider_count(self) -> int:
        """Return the number of riders in the idle state."""
        return sum(1 for r in self.riders if r.state == RIDER_IDLE)

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a rider at the configured start location without charging.

        Returns:
            The newly created idle Rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(
            counter,
            x=int(self.config["rider_start_x"]),
            y=int(self.config["rider_start_y"]),
            speed=int(self.config["rider_speed"]),
        )
        self.riders.append(rider)
        logger.info("Recruited rider %d", counter)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove a rider. Returns True if a rider was removed."""
        rider = self.get_rider(rider_id)
        if rider is None:
            return False
        self.riders.remove(rider)
        return True

    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider if funds allow and demand exceeds idle capacity.

        Trigger: funds >= recruit_threshold and pending_count > idle riders.
        Cost: recruit_cost is deducted from funds.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds < int(self.config["recruit_threshold"]):
            return None
        if pending_count <= self.idle_rider_count():
            return None
        self.funds = self.funds - int(self.config["recruit_cost"])
        return self.create_rider()

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def advance(self, ticks: int = 1) -> int:
        """Advance the simulation clock and move every rider.

        Each rider is moved inside its own try block so that a failure in
        one rider does not stop the whole simulation.

        Returns:
            The number of ticks executed.
        """
        executed = 0
        for _ in range(int(ticks)):
            globalvar.set_value("tick", self.tick + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # noqa: BLE001 - recover per rider
                    logger.exception("Rider %s failed to move; repairing.",
                                     rider.rider_id)
                    rider.sync_state()
            executed += 1
        return executed

    # ------------------------------------------------------------------
    # Consistency and recovery
    # ------------------------------------------------------------------
    def is_consistent(self) -> List[str]:
        """Check state invariants and return a list of problems found."""
        issues: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"Duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            active = rider.active_orders()
            if rider.state == RIDER_IDLE and active:
                issues.append(f"Rider {rider.rider_id} is idle with active orders")
            if rider.state != RIDER_IDLE and not active:
                issues.append(f"Rider {rider.rider_id} is busy without orders")
            for order in active:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order {order.id} is held by rider {rider.rider_id} "
                        f"but records rider {order.rider_id}")
        return issues

    def repair(self) -> List[str]:
        """Resynchronise rider states with their orders.

        Returns:
            The consistency issues that were found before repair.
        """
        issues = self.is_consistent()
        for rider in self.riders:
            try:
                rider.sync_state()
            except Exception:  # noqa: BLE001
                logger.exception("Could not repair rider %s", rider.rider_id)
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write system parameters, riders and order history to JSON."""
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", []) or []],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and return the system manager.

    Sets funds to the configured initial value (default 1000), an empty rider
    list, rider ID counter 0, running state True and the clock to 0.
    """
    globalvar._init()
    config = load_config(config_path or CONFIG_PATH)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    return SystemManager(config)
