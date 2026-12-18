"""Command line entry point.

Run with:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import shlex
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_PACKAGE_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Available commands:
  login <username> <password>        Log in to the system
  logout                             Log out
  create <filename> <permission>     Create a file (full, writable, readonly, private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List files of a user
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity and repair
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete user data (config is kept)
  help                               Show this help
  exit                               Exit the system"""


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
            "quit": self.cmd_exit,
        }

    def run(self, stream):
        try:
            for raw in iter(stream.readline, ""):
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    should_exit = self.execute(line)
                except FSError as exc:
                    print(exc.message)
                    should_exit = False
                except Exception as exc:  # keep the shell alive on unexpected errors
                    print(f"Error: {exc}")
                    should_exit = False
                sys.stdout.flush()
                if should_exit:
                    break
        finally:
            self.shutdown()

    def shutdown(self):
        try:
            self.client.close()
        except Exception:
            pass

    def execute(self, line):
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return False
        if not tokens:
            return False
        name = tokens[0].lower()
        args = tokens[1:]
        handler = self.commands.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for available commands.")
            return False
        return bool(handler(args))

    # ------------------------------------------------------------ commands

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return False
        self.client.login(args[0], args[1])
        print("Login successful.")
        return False

    def cmd_logout(self, args):
        if not self.client.is_logged_in:
            print("Not logged in.")
            return False
        self.client.logout()
        print("Logged out successfully.")
        return False

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return False
        self.client.create_file(args[0], args[1])
        print("File created successfully.")
        return False

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return False
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        sys.stdout.write(content)
        if content and not content.endswith("\n"):
            sys.stdout.write("\n")
        return False

    def cmd_write(self, args):
        if len(args) < 1:
            print('Usage: write <filename> "<content>"')
            return False
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")
        return False

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return False
        self.client.delete_file(args[0])
        print("File deleted successfully.")
        return False

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return False
        result = self.client.search(args[0])
        if not result["cache"] and not result["storage"]:
            print("No matching files found.")
            return False
        for name in result["cache"]:
            print(f"[cache] {name}")
        for fid, servers in result["storage"]:
            print(f"[storage] {fid} (servers: {', '.join(servers)})")
        return False

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return False
        target = args[0] if args else None
        rows = self.client.list_files(target)
        owner = target or self.client.username
        if not rows:
            print(f"No files found for {owner}.")
            return False
        print(f"Files of {owner}:")
        for row in rows:
            servers = ", ".join(row["servers"]) if row["servers"] else "none"
            print(f"  {row['name']:<24} {row['permission']:<10} servers: {servers}")
        return False

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")
        return False

    def cmd_integrity(self, args):
        results = self.client.integrity()
        if not results:
            print("No files to check.")
            return False
        for item in results:
            states = ", ".join(f"{srv}={state}" for srv, state in sorted(item["states"].items()))
            print(f"{item['file_id']}: {states} -> {item['result']}")
        print(f"Integrity check finished: {len(results)} file(s) checked.")
        return False

    def cmd_status(self, args):
        status = self.proxy_status = self.client.status()
        sessions = status["active_sessions"]
        print(f"Active Sessions: {len(sessions)} / {status['max_clients']}")
        for sess in sessions:
            print(f"  {sess['username']} ({sess['client_id']})")
        print("Storage servers:")
        for name, state in sorted(status["servers"].items()):
            print(f"  {name}: {state}")
        print("File distribution:")
        if not status["files"]:
            print("  (no files)")
        for fid, servers in status["files"].items():
            print(f"  {fid}: {', '.join(servers) if servers else 'none'}")
        return False

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        servers = cfg.get("storage_servers", [])
        print(f"Storage server count: {len(servers)}")
        print(f"Storage servers: {', '.join(servers)}")
        print(f"Maximum clients: {cfg['max_clients']}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout threshold: {cfg['operation_timeout']} seconds")
        print(f"Maximum file size: {cfg['max_file_size']} bytes")
        return False

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")
        return False

    def cmd_cleanup(self, args):
        if self.client.is_logged_in:
            try:
                self.client.logout()
            except FSError:
                pass
        self.proxy.cleanup_system()
        print("System cleaned up.")
        return False

    def cmd_help(self, args):
        print(HELP_TEXT)
        return False

    def cmd_exit(self, args):
        print("Exiting system.")
        return True


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
