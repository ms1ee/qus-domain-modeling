"""System initialisation, configuration, funds, rider recruitment and ticking."""

import json
import logging
import os
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE
from rider import STATE_IDLE, STATE_NAMES, Rider

DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

logger = logging.getLogger("dispatch.system")


def _is_int(value: Any) -> bool:
    """Return True for real integers (bool excluded)."""
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass
class SystemConfig:
    """Tunable system parameters, loadable from a JSON file.

    Attributes:
        initial_funds: Starting system funds.
        recruitment_cost: Cost deducted for each recruited rider.
        default_rider_speed: Speed of new riders in units per tick.
        map_size: Map side length (must be 800).
        cell_size: Grid cell size (must be 100).
        max_riders: Maximum number of riders that may be recruited.
        operating_cost_per_tick: Cost charged per busy rider per tick.
        state_file: JSON file used to save the simulation state.
    """

    initial_funds: int = 1000
    recruitment_cost: int = 200
    default_rider_speed: int = 100
    map_size: int = MAP_SIZE
    cell_size: int = CELL_SIZE
    max_riders: int = 10
    operating_cost_per_tick: int = 1
    state_file: str = "dispatch_state.json"

    def validate(self) -> None:
        """Check parameter types and ranges.

        Raises:
            ValueError: If any parameter is invalid.
        """
        for name in ("initial_funds", "recruitment_cost", "default_rider_speed",
                     "map_size", "cell_size", "max_riders", "operating_cost_per_tick"):
            if not _is_int(getattr(self, name)):
                raise ValueError(f"config '{name}' must be an integer")
        if self.recruitment_cost < 0 or self.operating_cost_per_tick < 0:
            raise ValueError("costs must be non-negative")
        if self.default_rider_speed <= 0:
            raise ValueError("default_rider_speed must be positive")
        if self.max_riders < 1:
            raise ValueError("max_riders must be at least 1")
        if self.map_size != MAP_SIZE or self.cell_size != CELL_SIZE:
            raise ValueError(f"only map_size={MAP_SIZE} and cell_size={CELL_SIZE} are supported")
        if not isinstance(self.state_file, str) or not self.state_file:
            raise ValueError("state_file must be a non-empty string")

    def to_dict(self) -> Dict[str, Any]:
        """Return the configuration as a dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SystemConfig":
        """Build a configuration from a dictionary, ignoring unknown keys.

        Args:
            data: Mapping of parameter names to values.
        """
        known = {f.name for f in fields(cls)}
        config = cls(**{k: v for k, v in data.items() if k in known})
        config.validate()
        return config

    @classmethod
    def load(cls, path: Optional[str]) -> "SystemConfig":
        """Load configuration from a JSON file, falling back to defaults.

        Args:
            path: Path to the JSON file; if missing, defaults are used.

        Raises:
            ValueError: If the file exists but contains invalid content.
        """
        if path is None or not os.path.exists(path):
            logger.info("No configuration file found; using defaults.")
            return cls()
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"configuration file {path} must contain a JSON object")
        return cls.from_dict(data)


class SystemManager:
    """Core manager of funds, riders, simulated time and system state.

    All mutable state is kept in :mod:`globalvar` so that other modules can
    access it consistently.
    """

    def __init__(self, config: SystemConfig) -> None:
        """Initialise the global state from a configuration.

        Args:
            config: Validated system configuration.
        """
        self.config = config
        globalvar.set_value("config", config)
        globalvar.set_value("funds", int(config.initial_funds))
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("is_running", True)
        globalvar.set_value("current_tick", 0)
        globalvar.set_value("riders", [])
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    # ------------------------------------------------------------- properties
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
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running"))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("current_tick") or 0)

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    @property
    def rider_recruitment_cost(self) -> int:
        """Fixed cost deducted per recruited rider."""
        return int(self.config.recruitment_cost)

    @property
    def riders(self) -> List[Rider]:
        """Live list of riders."""
        return globalvar.get_value("riders")

    @property
    def orders(self) -> List[Any]:
        """Global order history."""
        return globalvar.get_value("orders")

    # ----------------------------------------------------------- recruitment
    def needs_rider(self) -> bool:
        """Return True if there is no rider without assigned orders."""
        return not self.riders or all(rider.orders for rider in self.riders)

    def recruit_rider(self) -> Optional[Rider]:
        """Create and register a new rider if funds and capacity allow.

        Returns:
            The new rider, or None if recruitment is not possible.
        """
        if len(self.riders) >= self.config.max_riders:
            logger.warning("Maximum rider capacity (%d) reached.", self.config.max_riders)
            return None
        cost = self.rider_recruitment_cost
        if self.funds < cost:
            logger.warning("Insufficient funds (%d) to recruit a rider (cost %d).",
                           self.funds, cost)
            return None
        self.funds = self.funds - cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        rider.speed = int(self.config.default_rider_speed)
        self.riders.append(rider)
        logger.info("Recruited rider %d (cost %d).", rider.rider_id, cost)
        return rider

    def ensure_capacity(self) -> Optional[Rider]:
        """Recruit a rider if every existing rider is already busy.

        Returns:
            The newly recruited rider, or None if no recruitment was needed
            or possible.
        """
        if self.needs_rider():
            return self.recruit_rider()
        return None

    # --------------------------------------------------------------- ticking
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Each rider is moved once in ascending ID order. Errors in a single
        rider are logged and recovered without stopping the simulation.
        Operating costs are charged for busy riders.
        """
        if not self.is_running:
            logger.warning("tick() called while system is stopped.")
            return
        self.current_tick = self.current_tick + 1
        busy = 0
        for rider in sorted(self.riders, key=lambda r: r.rider_id):
            if rider.orders:
                busy += 1
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep the simulation alive
                logger.exception("Error while moving rider %d; recovering.", rider.rider_id)
                try:
                    rider.recover()
                except Exception:  # noqa: BLE001
                    logger.exception("Recovery failed for rider %d.", rider.rider_id)
        self.funds = self.funds - busy * int(self.config.operating_cost_per_tick)
        for issue in self.check_consistency():
            logger.warning("Consistency check: %s", issue)

    def stop(self) -> None:
        """Stop the main loop."""
        self.is_running = False

    def check_consistency(self) -> List[str]:
        """Validate internal state and return a list of problems found.

        Returns:
            Human-readable descriptions of inconsistencies; empty if none.
        """
        issues: List[str] = []
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        if ids and self.rider_id_counter < max(ids):
            issues.append("rider ID counter is behind existing riders")
        for rider in self.riders:
            if rider.state not in STATE_NAMES:
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state != STATE_IDLE and rider.current_order is None:
                issues.append(f"rider {rider.rider_id} is busy without an active order")
            if rider.state == STATE_IDLE and rider.current_order is not None:
                issues.append(f"rider {rider.rider_id} is idle but has an active order")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} is listed by rider {rider.rider_id} "
                                  f"but assigned to {order.rider_id}")
        return issues

    # ----------------------------------------------------------- persistence
    def save_state(self, path: Optional[str] = None) -> str:
        """Save configuration, funds, riders and order history as JSON.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        target = path or self.config.state_file
        data = {
            "config": self.config.to_dict(),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders],
        }
        temp_path = target + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, target)
        logger.info("State saved to %s", target)
        return target


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and the core system manager.

    Args:
        config_path: Optional JSON configuration file. Defaults to
            ``src/config.json``; built-in defaults are used if it is missing.

    Returns:
        The initialised :class:`SystemManager`.

    Raises:
        ValueError: If the configuration file is invalid.
    """
    globalvar._init()
    config = SystemConfig.load(config_path or DEFAULT_CONFIG_PATH)
    system = SystemManager(config)
    logger.info("System initialised with funds %d.", system.funds)
    return system
