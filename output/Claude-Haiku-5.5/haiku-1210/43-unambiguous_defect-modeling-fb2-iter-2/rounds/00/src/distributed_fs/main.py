"""Command-line entry point: python src/distributed_fs/main.py"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.common import OperationError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402
from distributed_fs.client import Client  # noqa: E402

HELP_TEXT = """Commands:
  help                                   Show this help
  init                                   Initialize system directories
  login <username> <password>            Log in
  logout                                 Log out
  create <filename> <permission>         Create a file (full|writable|readonly|private)
  read <filename>                        Read a file
  write <filename> "<content>"           Write text content to a file
  delete <filename>                      Delete a file
  search <keyword>                       Search local cache and storage servers
  ls [username]                          List files of a user and their distribution
  clear-cache                            Clear local cache
  integrity                              Check replica integrity and recover damaged copies
  status                                 Show clients, storage servers and file distribution
  config                                 Show core configuration
  cleanup                                Delete all user data (keeps config/)
  exit                                   Exit the system"""


class Shell:
    """Dispatches user commands to the proxy and the local client."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.commands = {
            "help": self.cmd_help,
            "init": self.cmd_init,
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
            "cleanup": self.cmd_cleanup,
            "exit": self.cmd_exit,
        }

    def require_login(self):
        if not self.client.is_logged_in():
            raise OperationError("Please login first.")
        return self.client.session_id

    def execute(self, line):
        """Run one command line. Returns False when the shell should stop."""
        try:
            args = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return True
        if not args:
            return True
        command, params = args[0].lower(), args[1:]
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            return handler(params) is not False
        except OperationError as exc:
            print(exc)
        except Exception as exc:  # keep the shell alive on unexpected errors
            print(f"Error: {exc}")
        return True

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_help(self, params):
        print(HELP_TEXT)

    def cmd_init(self, params):
        print(self.proxy.init_system())

    def cmd_login(self, params):
        if len(params) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.is_logged_in():
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        session_id, message = self.proxy.login(params[0], params[1], self.client.client_id)
        if session_id is None:
            print(message)
            return
        self.client.set_session(session_id, params[0])
        print(message)

    def cmd_logout(self, params):
        session_id = self.require_login()
        try:
            message = self.proxy.logout(session_id)
        finally:
            self.client.clear_session()
        print(message)

    def cmd_create(self, params):
        if len(params) != 2:
            print("Usage: create <filename> <permission>")
            return
        session_id = self.require_login()
        print(self.proxy.create_file(session_id, params[0], params[1]))

    def cmd_read(self, params):
        if len(params) != 1:
            print("Usage: read <filename>")
            return
        session_id = self.require_login()
        name = params[0]
        details = self.proxy.describe_file(session_id, name)
        content = self.client.read_file(name)
        print(f"--- {details['file_name']} | owner: {details['owner']} | "
              f"permission: {details['permission']} | size: {details['size']} bytes | "
              f"created: {details['created_at']} ---")
        print(content)

    def cmd_write(self, params):
        if len(params) < 2:
            print('Usage: write <filename> "<content>"')
            return
        session_id = self.require_login()
        name = params[0]
        content = " ".join(params[1:])
        message = self.proxy.write_file(session_id, name, content)
        self.client.update_cache(name, content)
        print(message)

    def cmd_delete(self, params):
        if len(params) != 1:
            print("Usage: delete <filename>")
            return
        session_id = self.require_login()
        message = self.proxy.delete_file(session_id, params[0])
        self.client.invalidate(params[0])
        print(message)

    def cmd_search(self, params):
        if len(params) != 1:
            print("Usage: search <keyword>")
            return
        session_id = self.require_login()
        keyword = params[0]
        local = self.client.search_cache(keyword)
        remote = self.proxy.search(session_id, keyword)
        print("Local cache matches:")
        if not local:
            print("  (none)")
        for name in local:
            print(f"  {name}")
        print("Storage server matches:")
        if not remote:
            print("  (none)")
        for item in remote:
            access = "accessible" if item["accessible"] else "no access"
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['file_name']} | owner: {item['owner']} | permission: {item['permission']} | "
                  f"{access} | locations: {locations}")

    def cmd_ls(self, params):
        if len(params) > 1:
            print("Usage: ls [username]")
            return
        session_id = self.require_login()
        owner = params[0] if params else self.client.username
        rows = self.proxy.list_files(session_id, owner)
        if not rows:
            print(f"No files found for user {owner}.")
            return
        print(f"Files of {owner}:")
        for row in rows:
            access = "yes" if row["accessible"] else "no"
            distribution = ", ".join(f"{s}:{st}" for s, st in row["distribution"].items())
            print(f"  {row['file_name']} | permission: {row['permission']} | size: {row['size']} bytes | "
                  f"access: {access} | {distribution}")

    def cmd_clear_cache(self, params):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, params):
        session_id = self.require_login()
        results = self.proxy.integrity_check(session_id)
        if not results:
            print("No files to check.")
            return
        consistent = 0
        for item in results:
            statuses = ", ".join(f"{s}:{st}" for s, st in item["statuses"].items())
            note = f" | recovered: {', '.join(item['recovered'])}" if item["recovered"] else ""
            if item["consistency"] == "CONSISTENT":
                consistent += 1
            print(f"  {item['file_name']} (owner: {item['owner']}): {item['consistency']} | "
                  f"{statuses}{note}")
        print(f"Checked {len(results)} file(s), {consistent} consistent.")

    def cmd_status(self, params):
        status = self.proxy.status()
        print("Active clients:")
        if not status["active_clients"]:
            print("  (none)")
        for client in status["active_clients"]:
            print(f"  {client['client_id']} | user: {client['username']} | pid: {client['pid']} | "
                  f"login: {client['login_time']}")
        print(f"Max clients: {status['max_clients']}")
        print("Storage servers:")
        for server in status["storage_servers"]:
            print(f"  {server['server']}: {server['status']} | replicas: {server['replicas']}")
        print(f"File distribution ({status['file_count']} file(s)):")
        if not status["files"]:
            print("  (none)")
        for item in status["files"]:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['file_name']} (owner: {item['owner']}): {locations}")

    def cmd_config(self, params):
        cfg = self.proxy.config()
        print("System configuration:")
        print(f"  Storage server count: {cfg['storage_server_count']}")
        print(f"  Maximum client count: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout: {cfg['operation_timeout']} seconds")
        print(f"  Storage servers: {', '.join(cfg['storage_servers'])}")
        print(f"  Max file size: {cfg['max_file_size']} bytes")

    def cmd_cleanup(self, params):
        message = self.proxy.cleanup()
        self.client.clear_cache()
        print(message)

    def cmd_exit(self, params):
        print("Goodbye.")
        return False

    def shutdown(self):
        if self.client.is_logged_in():
            try:
                self.proxy.logout(self.client.session_id)
            except OperationError:
                pass
            self.client.clear_session()
        self.client.release()


def main():
    shell = Shell()
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = sys.stdin.readline()
            if line == "":
                break
            if not shell.execute(line.rstrip("\r\n")):
                break
    except KeyboardInterrupt:
        print()
    finally:
        shell.shutdown()


if __name__ == "__main__":
    main()
