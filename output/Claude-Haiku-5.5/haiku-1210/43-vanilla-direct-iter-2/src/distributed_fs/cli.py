"""Line-based command interpreter reading commands from stdin."""

import shlex
import sys

from distributed_fs import config
from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <full|writable|readonly|private>
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


class CommandLineInterface:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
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
        }

    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def shutdown(self):
        try:
            self.client.logout()
        except FSError:
            pass

    def execute(self, line):
        """Run one command. Returns False when the session should end."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command: unmatched quotation.")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command in ("exit", "quit"):
            return False
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(args)
        except FSError as exc:
            print(exc.message)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    # ----- session commands -----

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    # ----- file commands -----

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <full|writable|readonly|private>")
            return
        self.client.create_file(args[0], args[1].lower())
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        content = args[1] if len(args) == 2 else " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) < 1:
            print("Usage: search <keyword>")
            return
        result = self.client.search(args[0])
        if not result["cache"] and not result["storage"]:
            print("No matching files found.")
            return
        if result["cache"]:
            print("Local cache:")
            for name in result["cache"]:
                print(f"  {name}")
        if result["storage"]:
            print("Storage servers:")
            for row in result["storage"]:
                replicas = ", ".join(row["replicas"]) or "none"
                print(f"  {row['file_name']} (owner: {row['owner']}, locations: {replicas})")

    def cmd_ls(self, args):
        rows = self.client.list_files()
        if not rows:
            print("No files found.")
            return
        print(f"Files of {self.client.username}:")
        for row in rows:
            replicas = ", ".join(row["replicas"]) or "none"
            print(f"  {row['file_name']}  permission={row['permission']}  "
                  f"size={row['size']}  replicas={replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    # ----- system commands -----

    def cmd_integrity(self, args):
        records = self.proxy.integrity_check()
        if not records:
            print("No files to check.")
            return
        for record in records:
            print(f"{record['file_name']} ({record['file_id']}): {record['result']}")
            for server, status in record["replicas"].items():
                print(f"  {server}: {status}")
            if record["recovered"]:
                print(f"  recovered on: {', '.join(record['recovered'])} "
                      f"(time {record['recovery_time']:.3f}s)")

    def cmd_status(self, args):
        st = self.proxy.status()
        active = st["active_sessions"]
        print(f"Active Sessions: {len(active)} / {st['max_clients']}")
        for session in active:
            print(f"  client {session.get('client_id')}: {session.get('username')} "
                  f"(pid {session.get('pid')}) status={session.get('status', 'online')}")
        print("Storage Servers:")
        for name, info in st["servers"].items():
            state = "ONLINE" if info["online"] else "OFFLINE"
            print(f"  {name}: {state} (files: {info['files']})")
        print("File Distribution:")
        if not st["distribution"]:
            print("  none")
        for fid, replicas in st["distribution"].items():
            print(f"  {fid}: {', '.join(replicas) or 'none'}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        print(f"Storage servers: {len(cfg['storage_servers'])}")
        print(f"Max clients: {cfg['max_clients']}")
        print(f"Cache capacity: {cfg['cache_size']}")
        print(f"Operation timeout: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        config.initialize_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup()
        print("System cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)


def main():
    cli = CommandLineInterface()
    cli.run(sys.stdin)
    return 0
