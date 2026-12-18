"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with:  python src/main.py

Each iteration of the main loop is one unit of simulated time (a tick): the
user's command is executed and then the simulation advances by one tick.
"""

import logging
import math
import os
import sys
from typing import Any, Callable, Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from display import DisplayManager  # noqa: E402
from globalvar import get_value, set_value  # noqa: E402
from input_manager import HELP_TEXT, InputManager  # noqa: E402
from order_model import STATUS_COMPLETED  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from persistence import load_config, save_state  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

logger = logging.getLogger("dispatch")

CONFIG_PATH = "config.json"
STATE_PATH = "dispatch_state.json"
MAX_MANUAL_TICKS = 1000


class Application:
    """Interactive command loop tying all modules together."""

    def __init__(self, config_path: str = CONFIG_PATH,
                 state_path: str = STATE_PATH) -> None:
        """Load configuration, initialise the system and build components.

        Args:
            config_path: Optional JSON configuration file.
            state_path: Default destination for the ``save`` command.
        """
        config = load_config(config_path)
        init_system(config)
        self.system = SystemManager()
        self.display = DisplayManager()
        self.inp = InputManager()
        self.state_path = state_path
        self.commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the running flag is cleared."""
        print("Food Delivery Order Dispatch Simulator")
        print(HELP_TEXT)
        while get_value("running"):
            prompt = f"\n[tick {self.system.tick_count}] > "
            raw = self.inp.read_line(prompt)
            if not get_value("running"):
                break
            try:
                self.handle(raw)
            except Exception as exc:  # noqa: BLE001 - keep the session alive
                logger.debug("Command error", exc_info=True)
                print(f"Error: {exc}")
            if get_value("running"):
                self.system.tick()
        print("Simulation ended.")

    def handle(self, raw: str) -> None:
        """Resolve and execute one command line.

        Args:
            raw: Raw user input.

        Raises:
            ValueError: For unknown commands or invalid history references.
        """
        if not raw.strip():
            return
        command, args = self.inp.resolve(raw)
        self.inp.remember(raw)
        handler = self.commands.get(command)
        if handler is None:
            raise ValueError(f"Command '{command}' is not implemented.")
        handler(args)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _active_orders(self) -> List[Any]:
        """Return orders that are not yet completed."""
        return [o for o in self.system.orders.all_orders()
                if o.status != STATUS_COMPLETED]

    def _find_rider(self, rider_id: int) -> Any:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.system.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates and dispatch it."""
        tokens = args
        if not tokens:
            tokens = self.inp.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        values = self.inp.parse_coordinates(tokens)
        res = (values[0], values[1])
        cus = (values[2], values[3])

        order = self.system.orders.create_order(res, cus)
        _assigned, new_riders = self.system.dispatch()

        print(f"Order #{order.id} created.")
        print(f"Restaurant grid point: {order.res_pos} (input {res})")
        print(f"Customer grid point:   {order.cus_pos} (input {cus})")
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            print(f"New rider added: yes ({ids}), funds now {self.system.funds}")
        else:
            print("New rider added: no")

        if order.rider_id is None:
            print("No rider available yet; the order is queued.")
            return

        rider = self._find_rider(order.rider_id)
        if rider is None:
            print("Assigned rider could not be found; state may be stale.")
            return
        stops = rider.planned_route()
        route = [rider.position()] + stops
        length = PathPlanner.route_length(rider.position(), stops)
        eta = math.ceil(length / rider.speed) if rider.speed else 0
        print(f"Assigned to rider #{rider.rider_id} | speed {rider.speed} "
              f"units/tick | route {length} units | ETA {eta} ticks")
        print(self.display.render_map(riders=[rider],
                                      orders=self._active_orders(),
                                      route=route))

    def cmd_status(self, _args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.format_status(self.system.funds,
                                         self.system.riders,
                                         self.system.tick_count))

    def cmd_orders(self, _args: List[str]) -> None:
        """Print every order with delivery details."""
        print(self.display.format_orders(self.system.orders.all_orders()))

    def cmd_riders(self, _args: List[str]) -> None:
        """Print every recorded rider status change."""
        print(self.display.format_rider_events(self.system.riders))

    def cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(riders=self.system.riders,
                                      orders=self._active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by ``n`` extra ticks (default 1)."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("Tick count must be an integer.") from None
        if not 1 <= count <= MAX_MANUAL_TICKS:
            raise ValueError(
                f"Tick count must be between 1 and {MAX_MANUAL_TICKS}.")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s); now at tick {self.system.tick_count}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save a JSON snapshot of the system state."""
        path = args[0] if args else self.state_path
        written = save_state(path, self.system.snapshot())
        print(f"State saved to {written}")

    def cmd_history(self, _args: List[str]) -> None:
        """Print the command history."""
        if not self.inp.history:
            print("History is empty.")
            return
        for index, line in enumerate(self.inp.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, _args: List[str]) -> None:
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the simulation loop."""
        set_value("running", False)
        print("Goodbye.")


def main() -> int:
    """Configure logging and run the interactive application.

    Returns:
        Process exit status.
    """
    level = logging.DEBUG if os.environ.get("DISPATCH_DEBUG") else logging.WARNING
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = Application()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
