"""Command-line entry point for the food delivery dispatch simulator.

Each command cycle advances the simulation by one tick (except for commands
that do not consume time). The ``tick [n]`` command advances n ticks at once.
"""

import argparse
import logging
import sys
from typing import Callable, Dict, List

import config
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from rider import STATE_NAMES
from system import SystemManager, init_system

logger = logging.getLogger("dispatch.main")

NO_AUTO_TICK = {"help", "history", "quit", "tick", "save"}
DEFAULT_SAVE_FILE = "dispatch_state.json"
MAX_MANUAL_TICKS = 1000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer coordinates (0-800).
                            Without arguments you will be prompted.
  status               (st) Show system funds and every rider's state and orders.
  orders               (o)  Show all orders with timing, distance and rider.
  riders               (r)  Show the status-change log of every rider.
  map                  (m)  Show the ASCII map with riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [file]                Save riders and order history to a JSON file.
  history                    Show previously entered commands.
  help                 (h)  Show this help.
  quit                 (q)  Exit (also: exit)."""


class Application:
    """Interactive command loop tying all modules together.

    Attributes:
        system: SystemManager holding funds, riders and running state.
        orders: OrderManager for creating and assigning orders.
        display: DisplayManager for all text output.
        inputs: InputManager for parsing and history.
    """

    def __init__(self, input_func: Callable[[str], str] = input,
                 output: Callable[..., None] = print) -> None:
        self._input = input_func
        self._out = output
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager(self.system.map)
        self.inputs = InputManager()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until the system stops."""
        self._out("Food Delivery Dispatch System. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._out("")
                break
            if not line or not line.strip():
                continue
            self.inputs.record(line)
            try:
                self.execute(line)
            except ValueError as exc:
                self._out(f"Input error: {exc}")
            except Exception as exc:  # Error recovery: keep the session alive.
                logger.exception("Command failed: %s", line)
                self._out(f"Unexpected error: {exc}. System state has been preserved.")
        self._out("Goodbye.")

    def execute(self, line: str) -> None:
        """Parse and execute one command line, then advance time if required.

        Args:
            line: Raw user input.

        Raises:
            ValueError: On invalid commands or arguments.
        """
        command, args = self.inputs.parse_command(line)
        if not command:
            return
        self._handlers[command](args)
        if command not in NO_AUTO_TICK and self.system.running_state:
            self.advance(1)

    def advance(self, ticks: int) -> None:
        """Advance the simulation by a number of ticks.

        Args:
            ticks: Number of ticks to simulate.
        """
        for _ in range(ticks):
            self.system.step()
            self.orders.retry_pending()

    # -------------------------------------------------------------- handlers
    def _cmd_start(self, args: List[str]) -> None:
        coords = (InputManager.parse_coordinates(args) if args
                  else self.inputs.read_coordinates(self._input))
        result = self.orders.create_order(coords[:2], coords[2:])
        order = result["order"]
        rx, ry = result["restaurant"]
        cx, cy = result["customer"]
        self._out(f"Order #{order.id} created at tick {order.start_time}.")
        self._out(f"Restaurant grid centre: ({rx}, {ry})")
        self._out(f"Customer grid centre:   ({cx}, {cy})")
        new_rider = result["new_rider"]
        if new_rider is not None:
            self._out(f"New rider added: Rider {new_rider.rider_id} "
                      f"(cost {config.RIDER_COST}, funds now {self.system.funds}).")
        rider = result["rider"]
        if rider is None:
            self._out("No rider is available right now. The order is queued and will be "
                      "assigned automatically.")
            return
        self._out(f"Assigned to Rider {rider.rider_id}: speed {rider.speed} units/tick, "
                  f"state {STATE_NAMES.get(rider.state, '?')}, "
                  f"estimated time {result['eta_ticks']} ticks.")
        self._out("Route map (* = planned route):")
        self._out(self.display.render_map(self.system.riders, self.system.orders,
                                          result["route"]))

    def _cmd_status(self, args: List[str]) -> None:
        self._out(self.display.render_status(self.system.funds, self.system.tick,
                                             self.system.riders))

    def _cmd_orders(self, args: List[str]) -> None:
        self._out(self.display.render_orders(self.system.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        self._out(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        self._out(self.display.render_map(self.system.riders, self.system.orders))

    def _cmd_tick(self, args: List[str]) -> None:
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not a valid tick count") from None
        if not 1 <= count <= MAX_MANUAL_TICKS:
            raise ValueError(f"Tick count must be between 1 and {MAX_MANUAL_TICKS}")
        self.advance(count)
        self._out(f"Advanced {count} tick(s). Current tick: {self.system.tick}.")

    def _cmd_save(self, args: List[str]) -> None:
        path = args[0] if args else DEFAULT_SAVE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"Could not save to '{path}': {exc}") from None
        self._out(f"State saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        if not self.inputs.command_history:
            self._out("No commands entered yet.")
            return
        for index, entry in enumerate(self.inputs.command_history, start=1):
            self._out(f"{index:>4}  {entry}")

    def _cmd_help(self, args: List[str]) -> None:
        self._out(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        self.system.running_state = False


def main(argv: List[str] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=config.DEFAULT_CONFIG_FILE,
                        help="JSON file with system parameter overrides")
    parser.add_argument("--log-file", default="dispatch.log", help="log file path")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        filename=args.log_file,
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )
    config.load_overrides(args.config)

    app = Application()
    app.inputs.enable_readline()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
