"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--settings FILE] [--debug]
"""

import argparse
import logging
import sys

import config
from display import DisplayManager
from input_manager import InputManager
from system import init_system

LOGGER = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Place an order: restaurant x y, customer x y (0-800)
  status [st]              System funds, riders and their order lists
  orders [o]               Details of every order
  riders [r]               Log of every rider status change
  map [m]                  ASCII map with riders, restaurants and customers
  tick [n] [t]             Advance the simulation by n ticks (default 1)
  history [hist]           Commands entered in this session
  save [file]              Save a JSON snapshot of the system state
  help [h]                 Show this help
  quit [q] / exit          Leave the program
"""


class DispatchApp:
    """Interactive application loop tying the modules together.

    Attributes:
        system: SystemManager instance.
        display: DisplayManager instance.
        input_manager: InputManager instance.
        snapshot_path: Default file used by the ``save`` command.
    """

    def __init__(self, system, display, input_manager, snapshot_path):
        self.system = system
        self.display = display
        self.input_manager = input_manager
        self.snapshot_path = snapshot_path
        self._commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main loop until the user quits or input ends."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for the list of commands.")
        while self.system.is_running:
            try:
                line = self.input_manager.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception:  # Error recovery: keep the simulation alive.
                LOGGER.exception("Unexpected error while handling '%s'", line)
                issues = self.system.check_consistency(repair=True)
                print("An unexpected error occurred; state was checked.")
                if issues:
                    print(f"Recovered {len(issues)} inconsistent state(s).")
        print("Simulation ended.")

    def execute(self, line):
        """Parse and run a single command line."""
        command, args = self.input_manager.parse(line)
        if not command:
            return
        handler = self._commands.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for options.")
            return
        handler(args)

    def cmd_start(self, args):
        """Place an order and report the assignment and route."""
        tokens = args
        if not tokens:
            line = self.input_manager.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y (0-800): "
            )
            tokens = self.input_manager.split_tokens(line)
        values = self.input_manager.parse_coordinates(tokens)
        restaurant = [values[0], values[1]]
        customer = [values[2], values[3]]
        result = self.system.submit_order(restaurant, customer)
        order = result["order"]
        rgx, rgy = self.system.grid_map.grid_index(*order.restaurant_pos)
        cgx, cgy = self.system.grid_map.grid_index(*order.customer_pos)

        print(f"Order #{order.id} created at tick {order.start_time}")
        print(f"  Restaurant: point {order.restaurant_pos} "
              f"(grid cell {rgx},{rgy})")
        print(f"  Customer:   point {order.customer_pos} "
              f"(grid cell {cgx},{cgy})")
        if result["rider_added"]:
            ids = ", ".join(str(i) for i in result["new_rider_ids"])
            print(f"  New rider added: yes (rider {ids}); funds now "
                  f"{self.system.funds}")
        else:
            print("  New rider added: no")

        rider = result["rider"]
        if rider is None:
            print("  No rider available; order stays pending until a rider "
                  "can be recruited.")
            return
        print(f"  Assigned to rider {rider.rider_id} "
              f"(state: {rider.state_name()})")
        print(f"  Speed: {rider.speed} units/tick | Route length: "
              f"{result['distance']:.0f} units | Estimated time: "
              f"{result['eta_ticks']} tick(s)")
        print(self.display.render_map(route=result["route"]))

    def cmd_status(self, args):
        """Print the system status snapshot."""
        print(self.display.render_status())

    def cmd_orders(self, args):
        """Print every order's details."""
        print(self.display.render_orders())

    def cmd_riders(self, args):
        """Print every recorded rider status change."""
        print(self.display.render_rider_log())

    def cmd_map(self, args):
        """Print the ASCII map of the current state."""
        print(self.display.render_map())

    def cmd_tick(self, args):
        """Advance the simulation and print the events that occurred."""
        count = self.input_manager.parse_positive_int(
            args[0] if args else None, default=1
        )
        for _ in range(count):
            before = {r.rider_id: len(r.details) for r in self.system.riders}
            self.system.tick()
            events = []
            for rider in self.system.riders:
                for entry in rider.details[before.get(rider.rider_id, 0):]:
                    if entry["event"] == "spawn":
                        continue
                    order = "-" if entry["order_id"] is None else entry["order_id"]
                    events.append(
                        f"  Rider {rider.rider_id}: {entry['event']} "
                        f"(order {order}) at ({entry['x']}, {entry['y']})"
                    )
            print(f"Tick {self.system.current_tick}")
            for event in events:
                print(event)

    def cmd_history(self, args):
        """Print the commands entered during this session."""
        history = self.input_manager.command_history
        if not history:
            print("No commands entered yet.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_save(self, args):
        """Save a JSON snapshot of the system state."""
        path = args[0] if args else self.snapshot_path
        try:
            self.system.save_snapshot(path)
        except OSError as exc:
            print(f"Could not save snapshot: {exc}")
            return
        print(f"System state saved to {path}")

    def cmd_help(self, args):
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.is_running = False
        print("Goodbye.")


def parse_arguments(argv=None):
    """Parse command-line options."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--settings", default=config.DEFAULT_SETTINGS_FILE,
                        help="JSON file with system parameters")
    parser.add_argument("--snapshot", default=config.DEFAULT_SNAPSHOT_FILE,
                        help="default file used by the save command")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point.

    Returns:
        int: Process exit status.
    """
    options = parse_arguments(argv)
    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    try:
        config.apply_settings(config.load_settings(options.settings))
        system = init_system()
        app = DispatchApp(
            system=system,
            display=DisplayManager(system),
            input_manager=InputManager(),
            snapshot_path=options.snapshot,
        )
        app.run()
    except Exception:  # Last-resort error reporting.
        LOGGER.exception("Fatal error")
        print("Fatal error; see log output for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
