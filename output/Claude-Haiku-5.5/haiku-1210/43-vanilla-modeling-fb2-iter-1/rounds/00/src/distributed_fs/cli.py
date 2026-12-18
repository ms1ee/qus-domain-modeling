"""Command-line interface: reads commands from stdin line by line."""
import sys

from distributed_fs.client import Client
from distributed_fs.config import ensure_layout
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
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "create": self.cmd_create,
            "read": self.cmd_read,
            "write": self.cmd_write,
            "delete": self.cmd_delete,
            "search": self.cmd_search,
            "ls": self.cmd_ls,
            "clear-cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
            "help": self.cmd_help,
        }

    def logged_in(self):
        return self.client.session_id is not None

    def _require_login(self):
        if not self.logged_in():
            print("Please login first.")
            return False
        return True

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        parts = line.strip().split(None, 1)
        if not parts:
            return True
        cmd = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if cmd in ("exit", "quit"):
            return False
        handler = self.handlers.get(cmd)
        if handler is None:
            print(f"Unknown command: {cmd}. Type 'help' for a list of commands.")
            return True
        try:
            handler(rest)
        except FSError as exc:
            print(exc.message)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    # ------------------------------------------------------------------
    def cmd_help(self, rest):
        print(HELP_TEXT)

    def cmd_login(self, rest):
        parts = rest.split()
        if len(parts) != 2:
            print("Usage: login <username> <password>")
            return
        if self.logged_in():
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(parts[0], parts[1])
        print("Login successful.")

    def cmd_logout(self, rest):
        if not self.logged_in():
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out successfully.")

    def cmd_create(self, rest):
        parts = rest.split()
        if len(parts) != 2:
            print("Usage: create <filename> <permission>")
            return
        if not self._require_login():
            return
        self.client.create_file(parts[0], parts[1])
        print("File created successfully.")

    def cmd_read(self, rest):
        parts = rest.split()
        if len(parts) != 1:
            print("Usage: read <filename>")
            return
        if not self._require_login():
            return
        name = parts[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def cmd_write(self, rest):
        parts = rest.split(None, 1)
        if len(parts) < 2:
            print('Usage: write <filename> "<content>"')
            return
        name, body = parts[0], parts[1].strip()
        if len(body) < 2 or not (body.startswith('"') and body.endswith('"')):
            print('Usage: write <filename> "<content>"')
            return
        if not self._require_login():
            return
        self.client.write_file(name, body[1:-1])
        print("File written successfully.")

    def cmd_delete(self, rest):
        parts = rest.split()
        if len(parts) != 1:
            print("Usage: delete <filename>")
            return
        if not self._require_login():
            return
        self.client.delete_file(parts[0])
        print("File deleted successfully.")

    def cmd_search(self, rest):
        parts = rest.split()
        if len(parts) != 1:
            print("Usage: search <keyword>")
            return
        if not self._require_login():
            return
        results = self.client.search(parts[0])
        if not results:
            print("No files found.")
            return
        for item in results:
            print(f"{item['file_name']} | owner={item['owner']} | "
                  f"permission={item['permission']} | "
                  f"locations: {', '.join(item['locations'])}")

    def cmd_ls(self, rest):
        parts = rest.split()
        if len(parts) > 1:
            print("Usage: ls [username]")
            return
        if not self._require_login():
            return
        target = parts[0] if parts else None
        items = self.client.list_files(target)
        if not items:
            print("No files found.")
            return
        for item in items:
            replicas = ", ".join(f"{sid}={state}" for sid, state in item["replicas"].items())
            print(f"{item['file_name']} | owner={item['owner']} | "
                  f"permission={item['permission']} | size={item['size']} bytes | "
                  f"replicas: {replicas}")

    def cmd_clear_cache(self, rest):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, rest):
        report = self.proxy.integrity()
        if not report:
            print("No files to check.")
            return
        for item in report:
            detail = ", ".join(f"{sid}={state}" for sid, state in item["replicas"].items())
            print(f"{item['file_id']}: {item['verdict']} ({detail})")
        print("Integrity check completed.")

    def cmd_status(self, rest):
        status = self.proxy.status()
        print(f"Active Sessions: {len(status['active_sessions'])} / {status['max_clients']}")
        for session in status["active_sessions"]:
            print(f"  {session['client_id']} user={session['username']}")
        print("Storage Servers:")
        for sid, info in status["servers"].items():
            state = "HEALTHY" if info["healthy"] else "UNAVAILABLE"
            print(f"  {sid}: {state}, files={info['file_count']}")
        print("File Distribution:")
        if not status["distribution"]:
            print("  (no files)")
        for file_id, locations in status["distribution"].items():
            print(f"  {file_id}: {', '.join(locations) if locations else 'NONE'}")
        if self.logged_in():
            print(f"Cache: entries={len(self.client.cache_queue)}/{self.client.cache_size} "
                  f"hits={self.client.cache_hits} misses={self.client.cache_misses} "
                  f"hit_rate={self.client.cache_hit_rate():.0%}")

    def cmd_config(self, rest):
        cfg = self.proxy.system_config
        print(f"Storage servers: {cfg['storage_server_count']} "
              f"({', '.join(cfg['storage_servers'])})")
        print(f"Max clients: {cfg['max_clients']}")
        print(f"Cache capacity: {cfg['cache_size']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, rest):
        ensure_layout()
        print("System initialized.")

    def cmd_cleanup(self, rest):
        self.proxy.cleanup()
        print("System cleaned up.")

    def shutdown(self):
        try:
            self.client.close()
        except OSError:
            pass


def run():
    shell = Shell()
    stream = sys.stdin
    interactive = hasattr(stream, "isatty") and stream.isatty()
    try:
        while True:
            if interactive:
                print("> ", end="", flush=True)
            line = stream.readline()
            if not line:
                break
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        print()
    finally:
        shell.shutdown()
    return 0
