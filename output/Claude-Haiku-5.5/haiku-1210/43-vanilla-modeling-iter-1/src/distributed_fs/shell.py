"""Interactive command interpreter reading commands from stdin."""

import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FileSystemError
from distributed_fs.proxy import Proxy
from distributed_fs.settings import ensure_environment

WRITE_RE = re.compile(r'^write\s+(\S+)\s+"(.*)"\s*$')

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>    permission: full | writable | readonly | private
  read <filename>
  write <filename> "<content>"      use \\n inside content for a newline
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
    """Dispatches textual commands to the client and proxy."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "create": self.cmd_create,
            "read": self.cmd_read,
            "write": self.cmd_write_usage,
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

    # ----- main loop --------------------------------------------------------

    def run(self):
        interactive = sys.stdin.isatty()
        try:
            while True:
                if interactive:
                    sys.stdout.write("> ")
                    sys.stdout.flush()
                line = sys.stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    if self.execute(line) is False:
                        break
                except FileSystemError as exc:
                    print(str(exc))
                except (OSError, ValueError) as exc:
                    print(f"Error: {exc}")
        finally:
            self.shutdown()

    def shutdown(self):
        self.client.release()

    def execute(self, line):
        match = WRITE_RE.match(line)
        if match:
            self.cmd_write(match.group(1), match.group(2))
            return True
        parts = line.split()
        command = parts[0].lower()
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        return handler(parts[1:])

    def _require_login(self):
        if not self.client.session_id:
            raise FileSystemError("Not logged in. Use: login <username> <password>")

    # ----- handlers ---------------------------------------------------------

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        print(self.client.login(args[0], args[1]))

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        self._require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write_usage(self, args):
        print('Usage: write <filename> "<content>"')

    def cmd_write(self, file_name, content):
        self._require_login()
        self.client.write_file(file_name, content.replace("\\n", "\n"))
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if not args:
            print("Usage: search <keyword>")
            return
        self._require_login()
        keyword = " ".join(args)
        local = self.client.search_local(keyword)
        print("Local cache matches:")
        if local:
            for name in local:
                print(f"  {name}")
        else:
            print("  (none)")
        remote = self.proxy.search_files(self.client.session_id, keyword)
        print("Storage server matches:")
        if remote:
            for item in remote:
                locations = ", ".join(item["locations"])
                print(f"  {item['file_name']} (owner: {item['owner']}) -> {locations}")
        else:
            print("  (none)")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        owner = args[0] if args else self.client.username
        rows = self.proxy.list_files(self.client.session_id, owner)
        print(f"Files of {owner}:")
        if not rows:
            print("  No files found.")
            return
        for row in rows:
            replicas = ", ".join(
                f"{server}={'OK' if ok else 'MISSING'}"
                for server, ok in row["replicas"].items()
            )
            print(f"  {row['file_name']} | permission={row['permission']} | "
                  f"size={row['size']} bytes | replicas: {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        for item in results:
            if item["consistent"]:
                status = "CONSISTENT"
            elif item["recoverable"]:
                status = "REPAIRED" if item["repaired"] else "DEGRADED"
            else:
                status = "UNRECOVERABLE"
            print(f"{item['file_name']} (owner: {item['owner']}): {status}")
            replicas = ", ".join(f"{s}: {st}" for s, st in item["statuses"].items())
            print(f"    replicas -> {replicas}")

    def cmd_status(self, args):
        status = self.proxy.system_status()
        active = status["active_sessions"]
        print(f"Active Sessions: {len(active)} / {status['max_clients']}")
        for session in active:
            print(f"  {session['client_id']} | user={session['username']} | "
                  f"{session['login_status']}")
        print("Storage servers:")
        for server, healthy in status["servers"].items():
            print(f"  {server}: {'healthy' if healthy else 'unavailable'}")
        print("File distribution:")
        for server, count in status["distribution"].items():
            print(f"  {server}: {count} replica(s)")
        print(f"Total files: {len(status['files'])}")
        for item in status["files"]:
            print(f"  {item['file_name']} (owner: {item['owner']}): "
                  f"{', '.join(item['replicas']) or 'no replicas'}")

    def cmd_config(self, args):
        cfg = self.proxy.config_summary()
        print("System configuration:")
        print(f"  Storage server count: {cfg['storage_server_count']} "
              f"({', '.join(cfg['storage_servers'])})")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        ensure_environment()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        print("Goodbye.")
        return False


def run():
    Shell().run()
