"""Command-line interface: reads commands from stdin line by line."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>      permission: full | writable | readonly | private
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
        self.commands = {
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
            "exit": self.cmd_exit,
        }

    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Please login first.")

    # ----- loop ------------------------------------------------------------
    def execute(self, line):
        """Execute one command line. Returns False when the session should end."""
        try:
            parts = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not parts:
            return True
        command, args = parts[0].lower(), parts[1:]
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for available commands.")
            return True
        result = None
        try:
            result = handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")
        return result is not False

    def run(self, stream=None):
        stream = stream or sys.stdin
        try:
            interactive = stream.isatty()
        except (AttributeError, ValueError):
            interactive = False
        try:
            while True:
                if interactive:
                    sys.stdout.write("dfs> ")
                    sys.stdout.flush()
                line = stream.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client.session_id is not None:
            try:
                self.client.logout()
            except FSError:
                pass
        sys.stdout.flush()

    # ----- commands --------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")

    def cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out successfully.")

    def cmd_create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        sys.stdout.write(content)
        if content and not content.endswith("\n"):
            sys.stdout.write("\n")

    def cmd_write(self, args):
        self._require_login()
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        print("Local cache matches:")
        if cached:
            for name in cached:
                print(f"  {name}")
        else:
            print("  (none)")
        results = self.proxy.search(self.client.session_id, keyword)
        print("Storage server matches:")
        if not results:
            print("  (none)")
        for item in results:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['file_name']}  owner={item['owner']}  "
                  f"permission={item['permission']}  locations={locations}")

    def cmd_ls(self, args):
        self._require_login()
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        target = args[0] if args else self.client.username
        rows = self.proxy.list_files(self.client.session_id, target)
        print(f"Files of {target}:")
        if not rows:
            print("  (no files)")
        for row in rows:
            replicas = " ".join(f"{s}={st}" for s, st in row["replicas"].items())
            print(f"  {row['file_name']:<20} permission={row['permission']:<9} "
                  f"state={row['state']:<12} {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        repaired = 0
        for item in results:
            replicas = " ".join(f"{s}={st}" for s, st in item["replicas"].items())
            if item["action"] not in ("none",):
                repaired += 1
            print(f"{item['owner']}/{item['file_name']}: state={item['state']} "
                  f"(before={item['state_before']}) {replicas} action={item['action']}")
        print(f"Integrity check complete: {len(results)} file(s) checked, "
              f"{repaired} needing action.")

    def cmd_status(self, args):
        status = self.proxy.status()
        sessions_list = status["active_clients"]
        print(f"Active clients: {len(sessions_list)}")
        for record in sessions_list:
            print(f"  {record['client_id']}  user={record['username']}  "
                  f"status={record['login_status']}  since={record['login_time']}")
        print("Storage servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        for server, files in status["distribution"].items():
            listing = ", ".join(files) if files else "(none)"
            print(f"  {server}: {len(files)} file(s) -> {listing}")
        print(f"Local cache: {len(self.client.cache_queue)} file(s), "
              f"hits={self.client.hit_count}, misses={self.client.miss_count}")

    def cmd_config(self, args):
        config = self.proxy.config()
        print("System configuration:")
        print(f"  Storage server count: {len(config['storage_servers'])} "
              f"({', '.join(config['storage_servers'])})")
        print(f"  Maximum client count: {config['max_client_count']}")
        print(f"  Cache capacity limit: {config['cache_size']} file(s) "
              f"({config['cache_capacity_limit_mb']} MB)")
        print(f"  Operation timeout: {config['operation_timeout_seconds']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleaned up. User data removed; configuration preserved.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        if self.client.session_id is not None:
            self.client.logout()
        print("Goodbye.")
        return False


def main():
    try:
        Shell().run()
    except KeyboardInterrupt:
        print()
