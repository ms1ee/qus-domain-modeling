"""Interactive command interpreter reading commands line by line from stdin."""

import shlex
import sys

from distributed_fs import settings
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
        self.running = True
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
            "clear_cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
            "help": self.cmd_help,
            "exit": self.cmd_exit,
        }

    @property
    def logged_in(self):
        return self.client.session_id is not None

    def require_login(self):
        if not self.logged_in:
            raise FSError("Please login first.")
        return self.client.session_id

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return
        if not tokens:
            return
        handler = self.commands.get(tokens[0].lower())
        if handler is None:
            print(f"Unknown command: {tokens[0]}. Type 'help' for usage.")
            return
        try:
            handler(tokens[1:])
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")

    def logout_quietly(self):
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.session_id = None
        self.client.username = None

    # ----- command handlers -------------------------------------------------

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.logged_in:
            print(f"Already logged in as {self.client.username}. Logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        self.client.session_id = session_id
        self.client.username = username
        print(f"Login successful. Welcome, {username}.")

    def cmd_logout(self, args):
        sid = self.require_login()
        self.proxy.logout(sid)
        self.client.session_id = None
        self.client.username = None
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        sid = self.require_login()
        self.proxy.create_file(sid, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        sid = self.require_login()
        file_id = self.proxy.check_access(sid, args[0], "read")
        print(self.client.read_file(file_id))

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        sid = self.require_login()
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        sid = self.require_login()
        self.proxy.delete_file(sid, args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        sid = self.require_login()
        keyword = args[0]
        results = self.proxy.search(sid, keyword)
        cached = self.client.search_cache(keyword)
        for item in results:
            locations = ",".join(item["locations"]) or "-"
            print(f"{item['file_id']}  owner={item['owner']}  permission={item['permission']}  servers={locations}")
        for name in cached:
            print(f"{name}  [local cache]")
        if not results and not cached:
            print("No matching files found.")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        sid = self.require_login()
        entries = self.proxy.list_files(sid, args[0] if args else None)
        if not entries:
            print("No files found.")
            return
        for entry in entries:
            replicas = " ".join(f"{s}={v}" for s, v in entry["replicas"].items())
            print(
                f"{entry['file_id']}  owner={entry['owner']}  permission={entry['permission']}  "
                f"size={entry['size']}B  replicas: {replicas}"
            )

    def cmd_clear_cache(self, args):
        self.require_login()
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        sid = self.require_login()
        report = self.proxy.integrity(sid)
        if not report:
            print("No files to check.")
            return
        for item in report:
            replicas = " ".join(f"{s}={v}" for s, v in item["before"].items())
            if item["consistent"]:
                verdict = "CONSISTENT"
            elif item["repaired"]:
                verdict = "REPAIRED"
            else:
                verdict = "INCONSISTENT"
            print(f"{item['file_id']} (owner {item['owner']}): {replicas} -> {verdict}")
            for message in item["messages"]:
                print(f"    {message}")

    def cmd_status(self, args):
        status = self.proxy.status()
        print("Active clients:")
        if not status["clients"]:
            print("  (none)")
        for client in status["clients"]:
            print(f"  {client['username']}  pid={client['pid']}  session={client['session_id'][:8]}  since={client['login_time']}")
        print("Storage servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for file_id, info in status["files"].items():
            replicas = " ".join(f"{s}={v}" for s, v in info["replicas"].items())
            print(f"  {file_id} (owner {info['owner']}): {replicas}")
        print(f"Storage used: {status['storage_used']} bytes")

    def cmd_config(self, args):
        config = self.proxy.system_config
        servers = config.get("storage_servers", [])
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {config.get('max_clients')}")
        print(f"Cache capacity limit: {config.get('cache_size')} files")
        print(f"Operation timeout: {config.get('operation_timeout')} seconds")
        print(f"Maximum file size: {self.proxy.max_file_size // 1024}KB")

    def cmd_init(self, args):
        settings.ensure_dirs()
        settings.ensure_default_configs()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        self.client.reset_cache()
        print("System cleaned up. User data removed; configuration preserved.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        if self.logged_in:
            self.logout_quietly()
        print("Goodbye.")
        self.running = False


def run():
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while shell.running:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            shell.execute(line)
    except KeyboardInterrupt:
        print()
    finally:
        if shell.logged_in:
            shell.logout_quietly()
    return 0
