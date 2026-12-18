"""Command-line entry point. Run as: python src/distributed_fs/main.py"""
import os
import shlex
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_SCRIPT_DIR)
# Avoid shadowing standard-library modules with files in this package directory.
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _SCRIPT_DIR]
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls [username]
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


def print_search(result):
    storage = result["storage"]
    cache = result["cache"]
    if not storage and not cache:
        print("No files found.")
        return
    for item in storage:
        locations = ",".join(item["locations"]) or "none"
        print(f"[storage] {item['identifier']} owner={item['owner']} "
              f"permission={item['permission']} locations={locations}")
    for name in cache:
        print(f"[cache] {name}")


def print_ls(files, owner):
    if not files:
        print("No files found.")
        return
    print(f"Files of {owner}:")
    print(f"{'NAME':<24}{'PERMISSION':<12}{'SIZE':>8}  DISTRIBUTION")
    for item in files:
        dist = " ".join(f"{sid}={st}" for sid, st in item["distribution"].items())
        print(f"{item['file_name']:<24}{item['permission']:<12}{item['size']:>8}  {dist}")


def print_integrity(results):
    if not results:
        print("No files to check.")
        return
    for item in results:
        replicas = " ".join(f"{sid}={st}" for sid, st in item["replicas"].items())
        print(f"{item['identifier']} | owner={item['owner']} | {replicas} | "
              f"consistency={item['consistency']}")


def print_status(status):
    print(f"Active clients: {len(status['active_clients'])} (max {status['max_clients']})")
    for entry in status["active_clients"]:
        print(f"  {entry['client_id']} user={entry['username']} pid={entry['pid']}")
    print("Storage servers:")
    for srv in status["servers"]:
        state = "ONLINE" if srv["healthy"] else "OFFLINE"
        print(f"  {srv['name']}: {state} ({srv['path']})")
    dist = ", ".join(f"{sid}={count}" for sid, count in status["distribution"].items())
    print(f"File distribution: {dist}")
    print(f"Total files: {status['total_files']}")


def print_config(cfg):
    print(f"Storage server count: {cfg['storage_server_count']}")
    print(f"Maximum client count: {cfg['max_clients']}")
    print(f"Cache capacity limit: {cfg['cache_capacity_limit']} files")
    print(f"Operation timeout: {cfg['operation_timeout']} seconds")


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)

    def run(self, stream):
        interactive = False
        try:
            interactive = stream.isatty()
        except (AttributeError, ValueError):
            pass
        try:
            while True:
                if interactive:
                    print("> ", end="", flush=True)
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.dispatch(line):
                    break
        finally:
            if self.client.session_id is not None:
                try:
                    self.client.logout()
                except FSError:
                    pass

    def dispatch(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not tokens:
            return True
        cmd = tokens[0].lower()
        args = tokens[1:]
        try:
            return self._run_command(cmd, args)
        except FSError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def _usage(self, text):
        print(f"Usage: {text}")
        return True

    def _run_command(self, cmd, args):
        client = self.client
        if cmd == "login":
            if len(args) != 2:
                return self._usage("login <username> <password>")
            client.login(args[0], args[1])
            print(f"Login successful. Welcome, {args[0]}.")
        elif cmd == "logout":
            client.logout()
            print("Logged out.")
        elif cmd == "create":
            if len(args) != 2:
                return self._usage("create <filename> <permission>")
            client.create_file(args[0], args[1])
            print("File created successfully.")
        elif cmd == "read":
            if len(args) != 1:
                return self._usage("read <filename>")
            print(client.read_file(args[0]))
        elif cmd == "write":
            if len(args) < 2:
                return self._usage('write <filename> "<content>"')
            client.write_file(args[0], " ".join(args[1:]))
            print("File written successfully.")
        elif cmd == "delete":
            if len(args) != 1:
                return self._usage("delete <filename>")
            client.delete_file(args[0])
            print("File deleted successfully.")
        elif cmd == "search":
            if not args:
                return self._usage("search <keyword>")
            print_search(client.search(" ".join(args)))
        elif cmd == "ls":
            if len(args) > 1:
                return self._usage("ls [username]")
            owner = args[0] if args else None
            files = client.ls(owner)
            print_ls(files, owner or client.username)
        elif cmd == "clear-cache":
            client.clear_cache()
            print("Cache cleared.")
        elif cmd == "integrity":
            print_integrity(client.integrity())
        elif cmd == "status":
            print_status(client.status())
        elif cmd == "config":
            print_config(client.config())
        elif cmd == "init":
            print(client.init_system())
        elif cmd == "cleanup":
            print(client.cleanup_system())
        elif cmd == "help":
            print(HELP_TEXT)
        elif cmd == "exit":
            return False
        else:
            print(f"Unknown command: {cmd}. Type 'help' for usage.")
        return True


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
