"""Command-line interface: reads commands line by line from stdin."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls [username]
  integrity
  status
  config
  clear-cache
  init
  cleanup
  help
  exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.commands = {
            "login": self._login,
            "logout": self._logout,
            "create": self._create,
            "read": self._read,
            "write": self._write,
            "delete": self._delete,
            "search": self._search,
            "ls": self._ls,
            "integrity": self._integrity,
            "status": self._status,
            "config": self._config,
            "clear-cache": self._clear_cache,
            "init": self._init,
            "cleanup": self._cleanup,
            "help": self._help,
        }

    # ----- main loop -----

    def run(self, stream):
        try:
            for raw in stream:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()
        return 0

    def execute(self, line):
        """Execute one command. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command: {exc}")
            return True
        if not tokens:
            return True
        name, args = tokens[0].lower(), tokens[1:]
        if name in ("exit", "quit"):
            return False
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for usage.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"Error: {exc}")
        return True

    def shutdown(self):
        try:
            if self.client.session_id is not None:
                self.client.logout()
        except Exception:
            pass
        finally:
            self.client.cleanup()

    # ----- helpers -----

    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Not logged in. Use: login <username> <password>")

    # ----- handlers -----

    def _login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def _logout(self, args):
        self._require_login()
        self.client.logout()
        print("Logout successful.")

    def _create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def _read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def _write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def _delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def _search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        results = self.client.search(args[0])
        if not results:
            print("No matching files found.")
            return
        print(f"Found {len(results)} match(es):")
        for item in results:
            print(f"  {item['file_name']:<20} location={item['location']:<8} id={item['identifier']}")

    def _ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        owner = args[0] if args else None
        files = self.client.list_files(owner)
        if not files:
            print("No files found.")
            return
        print("Files:")
        for item in files:
            replicas = " ".join(f"{srv}={state}" for srv, state in item["replicas"].items())
            print(
                f"  {item['file_name']:<20} owner={item['owner']:<8} "
                f"permission={item['permission']:<9} size={item['size']:<7} {replicas}"
            )

    def _integrity(self, args):
        self._require_login()
        report = self.client.integrity_check()
        if not report:
            print("No files to check.")
            return
        for item in report:
            verdict = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            print(f"{item['file_name']} ({item['identifier']}): {verdict}")
            for srv, state in item["replicas"].items():
                print(f"    {srv}: {state}")
            if item["repaired"]:
                print(f"    recovered replicas on: {', '.join(item['repaired'])}")

    def _status(self, args):
        status = self.proxy.status()
        active = status["active_sessions"]
        print(f"Active Sessions: {len(active)} / {status['max_clients']}")
        for session in active:
            print(
                f"  {session['client_id']} user={session['username']} "
                f"status={session['status']} login={session['login_time']}"
            )
        print("Storage Servers:")
        for name, state in status["servers"].items():
            print(f"  {name}: {state}")
        print("File Distribution:")
        if not status["files"]:
            print("  (no files)")
        for ident, states in status["files"].items():
            placed = ", ".join(f"{srv}={st}" for srv, st in states.items())
            print(f"  {ident}: {placed}")

    def _config(self, args):
        cfg = self.proxy.system_config
        servers = cfg["storage_servers"]
        print("System Configuration:")
        print(f"  Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")

    def _clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _init(self, args):
        self.proxy.initialize()
        print("System initialized.")

    def _cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up.")

    def _help(self, args):
        print(HELP_TEXT)


def main():
    shell = Shell()
    return shell.run(sys.stdin)
