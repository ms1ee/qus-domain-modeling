"""Command-line interface: reads commands from stdin and drives the client and proxy."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.config import DEFAULT_PERMISSION, DFSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in (default users: user1/password123, user2/password234, user3/password345)
  logout                             Log out and clear the local cache
  create <filename> <permission>     Create a file; permission: full | writable | readonly | private
  read <filename>                    Read a file (local cache is checked first)
  write <filename> "<content>"       Write file content (use \\n for a new line)
  delete <filename>                  Delete a file
  search <keyword>                   Search the local cache and all storage servers
  ls [username]                      List a user's files (default: current user) and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica existence and content integrity
  status                             Show active clients, storage servers and file distribution
  config                             Show system configuration
  init                               Create the system directory structure
  cleanup                            Delete user data (servers/, clients/, logs/); config is kept
  help                               Show this help
  exit                               Log out (if needed) and exit"""

USAGE = {
    "login": "Usage: login <username> <password>",
    "create": "Usage: create <filename> <permission>   (permission: full|writable|readonly|private)",
    "read": "Usage: read <filename>",
    "write": 'Usage: write <filename> "<content>"',
    "delete": "Usage: delete <filename>",
    "search": "Usage: search <keyword>",
    "ls": "Usage: ls [username]",
}

LOGIN_REQUIRED = frozenset({"create", "read", "write", "delete", "search", "ls", "integrity"})


class Shell:
    def __init__(self, proxy=None, client=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = client if client is not None else Client(self.proxy)
        self.running = True
        self.commands = {
            "help": self.cmd_help,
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
            "exit": self.cmd_exit,
            "quit": self.cmd_exit,
        }

    # ----- loop -------------------------------------------------------------------

    def _prompt(self):
        return f"{self.client.username or 'guest'}> "

    def run(self):
        print("Simplified Distributed File System. Type 'help' for commands.")
        interactive = sys.stdin.isatty()
        try:
            while self.running:
                if interactive:
                    sys.stdout.write(self._prompt())
                    sys.stdout.flush()
                line = sys.stdin.readline()
                if line == "":
                    break
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                self.dispatch(line)
        except KeyboardInterrupt:
            print()
        finally:
            self._logout_quietly()

    def dispatch(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Error: malformed command ({exc}).")
            return self.running
        if not tokens:
            return self.running
        name, args = tokens[0].lower(), tokens[1:]
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for usage.")
            return self.running
        if name in LOGIN_REQUIRED and not self.client.session_id:
            print("Please login first.")
            return self.running
        try:
            handler(args)
        except DFSError as exc:
            print(exc.message)
        except Exception as exc:  # keep the shell alive on unexpected failures
            print(f"Error: {exc}")
        return self.running

    def _logout_quietly(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except DFSError:
                pass

    # ----- commands ---------------------------------------------------------------

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print(USAGE["login"])
            return
        if self.client.session_id:
            self._logout_quietly()
        print(self.client.login(args[0], args[1]))

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        print(self.client.logout())

    def cmd_create(self, args):
        if len(args) not in (1, 2):
            print(USAGE["create"])
            return
        permission = args[1].lower() if len(args) == 2 else DEFAULT_PERMISSION
        print(self.client.create_file(args[0], permission))

    def cmd_read(self, args):
        if len(args) != 1:
            print(USAGE["read"])
            return
        content = self.client.read_file(args[0])
        print(content.rstrip("\n") if content.strip() else "(empty file)")

    def cmd_write(self, args):
        if len(args) < 2:
            print(USAGE["write"])
            return
        text = " ".join(args[1:]).replace("\\n", "\n")
        print(self.client.write_file(args[0], text))

    def cmd_delete(self, args):
        if len(args) != 1:
            print(USAGE["delete"])
            return
        print(self.client.delete_file(args[0]))

    def cmd_search(self, args):
        if len(args) != 1:
            print(USAGE["search"])
            return
        keyword = args[0]
        print("Local cache matches:")
        cached = self.client.search_cache(keyword)
        if not cached:
            print("  (none)")
        for name in cached:
            print(f"  {name}")
        data = self.proxy.search(self.client.session_id, keyword)["data"]
        print("Storage matches:")
        if not data["matches"]:
            print("  (none)")
        for info in data["matches"]:
            print("  " + self._format_file(info))

    def cmd_ls(self, args):
        if len(args) > 1:
            print(USAGE["ls"])
            return
        data = self.proxy.list_files(self.client.session_id, args[0] if args else None)["data"]
        print(f"Files of {data['owner']}:")
        if not data["files"]:
            print("  (no files)")
        for info in data["files"]:
            print("  " + self._format_file(info))

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        response = self.proxy.integrity(self.client.session_id)
        report = response["data"]["report"]
        if not report:
            print("No files to check.")
        for item in report:
            servers = ", ".join(item["servers"]) or "-"
            print(f"  {item['identifier']}: {item['status']} (replicas {item['replicas']}, servers {servers})")
        print(response["message"])

    def cmd_status(self, args):
        status = self.proxy.status()
        print("Active clients:")
        if not status["clients"]:
            print("  (none)")
        for client in status["clients"]:
            print(f"  {client['client_id']}: user={client['username']} pid={client['pid']} "
                  f"login_time={client['login_time']}")
        print("Storage servers:")
        for server in status["servers"]:
            state = "healthy" if server["healthy"] else "unavailable"
            print(f"  {server['server']}: {state}, files={server['files']}, path={server['path']}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for info in status["files"]:
            servers = ", ".join(info["servers"]) or "-"
            print(f"  {info['identifier']}: servers={servers} replicas={info['replicas']} "
                  f"permission={info['permission']}")
        print(f"Pending operations: {status['pending_operations']}")

    def cmd_config(self, args):
        cfg = self.proxy.config_info()
        print("System configuration:")
        print(f"  Storage server count: {cfg['storage_server_count']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_capacity_limit']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")
        print(f"  Maximum file size: {cfg['max_file_size']} bytes")

    def cmd_init(self, args):
        print(self.proxy.init_system())

    def cmd_cleanup(self, args):
        self.client.clear_cache()
        print(self.proxy.cleanup_system())

    def cmd_exit(self, args):
        self._logout_quietly()
        self.running = False
        print("Goodbye.")

    @staticmethod
    def _format_file(info):
        servers = ", ".join(info["servers"]) or "none"
        return (f"{info['name']} | owner={info['owner']} | permission={info['permission']} | "
                f"size={info['size']} bytes | replicas={info['replicas']} ({servers})")


def main():
    shell = Shell()
    shell.run()
    return 0
