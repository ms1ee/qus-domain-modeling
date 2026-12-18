"""System initialisation, resource management and the simulation clock."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from globalvar import get_value, set_value
from path_planner import CELL_SIZE, GRID_SIZE, HALF_CELL, is_street
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 3000,
    "recruit_cost": 500,
    "max_riders": 10,
    "operating_cost_per_rider_tick": 1,
    "state_file": "simulator_state.json",
}


def build_grid() -> List[List[Dict[str, Any]]]:
    """Build the 8x8 grid of cells with their centre coordinates."""
    grid = []
    for row in range(GRID_SIZE):
        line = []
        for col in range(GRID_SIZE):
            center = (col * CELL_SIZE + HALF_CELL, row * CELL_SIZE + HALF_CELL)
            line.append({"row": row, "col": col, "center": center})
        grid.append(line)
    return grid


def load_config(path: str = "config.json") -> Dict[str, Any]:
    """Load system parameters from a JSON file.

    Args:
        path: Path to the configuration file.

    Returns:
        Parsed configuration dictionary (empty if missing or invalid).
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config %s: %s", path, exc)
        return {}
    return data if isinstance(data, dict) else {}


def init_system(config: Optional[Dict[str, Any]] = None) -> None:
    """Initialise all global simulator state.

    Args:
        config: Optional overrides for DEFAULT_CONFIG.
    """
    globalvar._init()
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    set_value("config", cfg)
    set_value("funds", int(cfg["initial_funds"]))
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running", True)
    set_value("tick", 0)
    set_value("orders", [])
    set_value("order_id_counter", 0)
    set_value("grid", build_grid())
    logger.info("System initialised with funds=%s", cfg["initial_funds"])


class SystemManager:
    """Manages funds, rider recruitment, the clock and state persistence."""

    def __init__(self) -> None:
        """Create a manager bound to the global state."""
        self.config: Dict[str, Any] = get_value("config") or dict(DEFAULT_CONFIG)

    # ------------------------------------------------------------------ #
    # Resources
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    def can_recruit(self) -> bool:
        """Return True when rider capacity and funds allow a new rider."""
        riders = get_value("riders", [])
        return (len(riders) < int(self.config["max_riders"])
                and self.funds >= int(self.config["recruit_cost"]))

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created Rider.

        Raises:
            RuntimeError: If recruitment is not currently possible.
        """
        if not self.can_recruit():
            raise RuntimeError("cannot recruit: insufficient funds or rider capacity")
        rider_id = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", rider_id)
        set_value("funds", self.funds - int(self.config["recruit_cost"]))
        rider = Rider(rider_id)
        get_value("riders").append(rider)
        logger.info("Recruited rider %d", rider_id)
        return rider

    # ------------------------------------------------------------------ #
    # Clock
    # ------------------------------------------------------------------ #
    def step(self) -> None:
        """Advance the simulation by one tick.

        Each rider moves independently; an exception in one rider is logged
        and does not stop the other riders (error recovery).
        """
        tick = int(get_value("tick", 0)) + 1
        set_value("tick", tick)
        riders = list(get_value("riders", []))
        for rider in riders:
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %s failed during tick %d; resetting to idle",
                                 rider.rider_id, tick)
                rider.state = IDLE
                rider.path = []
        cost = int(self.config["operating_cost_per_rider_tick"]) * len(riders)
        set_value("funds", self.funds - cost)

    # ------------------------------------------------------------------ #
    # Checks and persistence
    # ------------------------------------------------------------------ #
    def check_consistency(self) -> List[str]:
        """Verify internal invariants and return a list of problems found."""
        issues: List[str] = []
        riders = get_value("riders", [])
        ids = [r.rider_id for r in riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider identifiers detected")
        for rider in riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
            if not is_street(rider.x, rider.y):
                issues.append(f"rider {rider.rider_id} is off the street grid")
        for order in get_value("orders", []):
            if order.status == "completed" and any(order in r.orders for r in riders):
                issues.append(f"order {order.id} completed but still assigned")
        if not isinstance(get_value("funds", 0), int):
            issues.append("funds is not an integer")
        return issues

    def save_state(self, path: Optional[str] = None) -> str:
        """Persist riders, orders and parameters to a JSON file.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            The path that was written.
        """
        path = path or str(self.config.get("state_file", "simulator_state.json"))
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": int(get_value("tick", 0)),
            "rider_id_counter": int(get_value("rider_id_counter", 0)),
            "riders": [r.to_dict() for r in get_value("riders", [])],
            "orders": [o.to_dict() for o in get_value("orders", [])],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
        return path
