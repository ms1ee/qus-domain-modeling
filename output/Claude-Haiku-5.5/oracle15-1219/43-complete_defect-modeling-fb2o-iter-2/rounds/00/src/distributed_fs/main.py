"""Command-line entry point. Run as: python src/distributed_fs/main.py"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs import settings  # noqa: E402
from distributed_fs.client import Client  # noqa: E402
from distributed_fs.proxy import Proxy, ProxyError  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in
  logout                             Log out
  create <filename> [permission]     Create a file (full|writable|readonly|private; default private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files of a user (default: current user)
  clear-cache                        Clear the local cache
  integrity                          Check data integrity of all files
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories and configs
  cleanup                            Delete all user data (config/ is preserved)
  logout                             Log out of the current session
  help                               Show this help
  exit                               Exit the system"""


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

    # ------------------------------------------------------------ plumbing
    def _session_id(self):
        if self.client.session_id is None:
            raise ProxyError("Not logged in. Use: login <username> <password>")
        return self.client.session_id

    def run(self, stream):
        interactive = hasattr(stream, "isatty") and stream.isatty()
        try:
            while True:
                if interactive:
                    print(f"[{self.client.username or 'guest'}] > ", end="", flush=True)
                raw = stream.readline()
                if raw == "":
                    break
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            print()
        finally:
            self.shutdown()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return True
        if not tokens:
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command == "exit":
            print("Goodbye.")
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return True
        try:
            handler(args)
        except ProxyError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def shutdown(self):
        if self.client.session_id is not None:
            try:
                self.proxy.logout(self.client.session_id)
            except ProxyError:
                pass
            self.client.end_session()
        self.client.close()

    # ------------------------------------------------------------ commands
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id is not None:
            print(f"Already logged in as {self.client.username}. Use logout first.")
            return
        username, password = args
        sid = self.proxy.login(username, password)
        info = self.proxy.session_info(sid)
        self.client.start_session(sid, username)
        print(f"Login successful. Welcome {username} (client: {info['client_id']}).")

    def cmd_logout(self, args):
        if self.client.session_id is None:
            print("Not logged in.")
            return
        try:
            self.proxy.logout(self.client.session_id)
        except ProxyError:
            pass
        self.client.end_session()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) not in (1, 2):
            print("Usage: create <filename> <permission>")
            return
        sid = self._session_id()
        level = args[1].lower() if len(args) == 2 else settings.DEFAULT_PERMISSION
        self.proxy.create_file(sid, args[0], level)
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print(content)

    def cmd_write(self, args):
        if not args:
            print('Usage: write <filename> "<content>"')
            return
        content = " ".join(args[1:])
        self.client.write_file(args[0], content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if not args:
            print("Usage: search <keyword>")
            return
        keyword = " ".join(args)
        sid = self._session_id()
        cached = self.client.search_cache(keyword)
        remote = self.proxy.search(sid, keyword)
        print("Local cache matches:")
        if cached:
            for name in cached:
                print(f"  {name}")
        else:
            print("  none")
        print("Storage matches:")
        if remote:
            for item in remote:
                locations = ", ".join(item["locations"]) or "no replica"
                print(f"  {item['file_id']} (owner: {item['owner']}, permission: {item['level']}) at {locations}")
        else:
            print("  none")

    def cmd_ls(self, args):
        sid = self._session_id()
        owner = args[0] if args else self.client.username
        rows = self.proxy.list_files(sid, owner)
        if not rows:
            print(f"No files found for {owner}.")
            return
        print(f"Files of {owner}:")
        for row in rows:
            replicas = " ".join(f"{s}={st}" for s, st in row["replicas"].items())
            print(f"  {row['name']:<20} {row['level']:<9} {row['size']:>8} bytes  {replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        lines = self.proxy.integrity_check()
        if not lines:
            print("No files to check.")
            return
        print("Integrity report:")
        for line in lines:
            print(f"  {line}")

    def cmd_status(self, args):
        info = self.proxy.status()
        print(f"Active clients ({len(info['active_clients'])}):")
        for item in info["active_clients"]:
            print(f"  {item['client_id']}: {item['username']}")
        print("Storage servers:")
        for server, state in info["servers"].items():
            print(f"  {server}: {state}")
        print(f"Files ({info['file_count']}):")
        for fid, replicas in info["distribution"].items():
            print(f"  {fid} -> {', '.join(replicas) or 'no replica'}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        print("System configuration:")
        print(f"  Storage server count: {len(cfg.get('storage_servers', []))}")
        print(f"  Maximum client count: {cfg.get('max_clients')}")
        print(f"  Cache capacity limit: {cfg.get('cache_size')} files")
        print(f"  Operation timeout: {cfg.get('operation_timeout')} seconds")

    def cmd_init(self, args):
        settings.ensure_default_configs()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)


def main():
    shell = Shell()
    shell.run(sys.stdin)


if __name__ == "__main__":
    main()
