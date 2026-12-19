"""Interactive command-line interface: reads commands from stdin line by line."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.common import FSError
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

    # ------------------------------------------------------------- main loop
    def run(self):
        interactive = sys.stdin.isatty()
        while True:
            if interactive:
                sys.stdout.write("> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            if self.dispatch(line) is False:
                break
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    def dispatch(self, line):
        """Execute one command. Returns False when the shell should stop."""
        try:
            args = shlex.split(line)
        except ValueError as exc:
            print(f"Error: invalid command syntax: {exc}")
            return True
        if not args:
            return True
        command, rest = args[0].lower(), args[1:]
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            result = handler(rest)
        except FSError as exc:
            print(exc)
            return True
        except OSError as exc:
            print(f"Error: {exc}")
            return True
        return result is not False

    @staticmethod
    def _usage(text):
        print(f"Usage: {text}")

    # --------------------------------------------------------------- commands
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return None
        self.client.login(args[0], args[1])
        print(f"Login successful. Welcome, {args[0]}.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Please login first.")
            return None
        self.client.logout()
        print("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        self.client.create_file(args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        print(self.client.read_file(args[0]))

    def cmd_write(self, args):
        if not args:
            return self._usage('write <filename> "<content>"')
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            return self._usage("search <keyword>")
        result = self.client.search(args[0])
        if not result["local"] and not result["remote"]:
            print("No matching files.")
            return None
        if result["local"]:
            print("Local cache:")
            for name in result["local"]:
                print(f"  {name}")
        if result["remote"]:
            print("Storage servers:")
            for item in result["remote"]:
                print(f"  {item['owner']}/{item['name']}  replicas: {', '.join(item['replicas'])}")

    def cmd_ls(self, args):
        if len(args) > 1:
            return self._usage("ls [username]")
        files = self.client.list_files(args[0] if args else None)
        if not files:
            print("No files found.")
            return None
        for item in files:
            replicas = ", ".join(f"{server}={state}"
                                 for server, state in sorted(item["replicas"].items()))
            print(f"{item['owner']}/{item['name']}  permission={item['permission']}  "
                  f"size={item['size']}  replicas: {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.client.integrity()
        if not results:
            print("No files to check.")
            return None
        for item in results:
            replicas = ", ".join(f"{server}={state}"
                                 for server, state in sorted(item["replicas"].items()))
            print(f"{item['file_id']}: {item['status']}  replicas: {replicas}")

    def cmd_status(self, args):
        status = self.client.status()
        clients = status["active_clients"]
        print(f"Active clients: {len(clients)}/{status['max_clients']}")
        for item in clients:
            print(f"  {item['client_id']}  user={item['username']}  pid={item['pid']}  "
                  f"login_time={item['login_time']}")
        print("Storage servers:")
        for server, state in status["storage_servers"].items():
            print(f"  {server}: {state}")
        print(f"File distribution ({status['file_count']} files):")
        for server, file_ids in status["file_distribution"].items():
            print(f"  {server}: {', '.join(file_ids) if file_ids else '(none)'}")

    def cmd_config(self, args):
        cfg = self.client.config()
        print(f"Storage server count: {cfg['storage_server_count']}")
        print(f"Maximum client count: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_capacity_limit']} files")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        print("System cleaned up.")

    def cmd_exit(self, args):
        if self.client.session_id:
            self.client.logout()
        print("Goodbye.")
        return False


def main():
    try:
        Shell().run()
    except KeyboardInterrupt:
        pass
    return 0
