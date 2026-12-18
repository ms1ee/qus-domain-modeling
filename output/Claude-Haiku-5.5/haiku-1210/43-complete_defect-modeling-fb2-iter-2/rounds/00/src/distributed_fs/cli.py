"""Interactive command shell reading commands line by line from stdin."""

import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy
from distributed_fs.settings import cleanup_user_data, ensure_layout

WRITE_PATTERN = re.compile(r'^write\s+(\S+)\s+(?:"(.*)"|\'(.*)\')\s*$', re.DOTALL)
ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}

HELP_TEXT = """Commands:
  login <username> <password>        Log in (default users: user1, user2, user3)
  logout                             Log out the current user
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file (local cache is used when possible)
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search cache and storage servers
  ls [username]                      List a user's files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check replica consistency of all files
  status                             Show clients, storage servers and file distribution
  config                             Show system configuration
  init                               Create the directory structure
  cleanup                            Delete user data (config is kept)
  help                               Show this help
  exit                               Exit the system"""


def _unescape(text):
    return re.sub(r"\\(.)", lambda m: ESCAPES.get(m.group(1), "\\" + m.group(1)), text)


class Shell:
    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
        self.commands = {
            "help": self.cmd_help,
            "login": self.cmd_login,
            "logout": self.cmd_logout,
            "create": self.cmd_create,
            "read": self.cmd_read,
            "delete": self.cmd_delete,
            "search": self.cmd_search,
            "ls": self.cmd_ls,
            "clear-cache": self.cmd_clear_cache,
            "integrity": self.cmd_integrity,
            "status": self.cmd_status,
            "config": self.cmd_config,
            "init": self.cmd_init,
            "cleanup": self.cmd_cleanup,
        }

    def _require_login(self):
        if not self.client.session_id:
            raise DFSError("Please login first.")

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line:
            return True
        if line.lower() in ("exit", "quit"):
            return False
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        args = parts[1].split() if len(parts) > 1 else []
        try:
            if cmd == "write":
                self.cmd_write(line)
            elif cmd in self.commands:
                self.commands[cmd](args)
            else:
                print("Unknown command. Type 'help' for available commands.")
        except DFSError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
        return True

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        username, password = args
        self.client.login(username, password)
        print(f"Login successful. Welcome, {username}.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out successfully.")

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
        print(self.client.read_file(args[0]))

    def cmd_write(self, line):
        match = WRITE_PATTERN.match(line)
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        self._require_login()
        name = match.group(1)
        raw = match.group(2) if match.group(2) is not None else match.group(3)
        self.client.write_file(name, _unescape(raw))
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        stored = self.proxy.search(self.client.session_id, keyword)
        if not cached and not stored:
            print("No matching files found.")
            return
        for name in cached:
            print(f"[cache] {name}")
        for line in stored:
            print(f"[storage] {line}")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        self._require_login()
        owner = args[0] if args else None
        rows = self.proxy.list_files(self.client.session_id, owner)
        if not rows:
            print("No files found.")
            return
        print(f"Files of {owner or self.client.username}:")
        for row in rows:
            replicas = " ".join(f"{server}={state}" for server, state in row["replicas"].items())
            print(
                f"  {row['name']}  permission={row['permission']}  "
                f"size={row['size']}B  replicas: {replicas}"
            )

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        for item in report:
            print(f"{item['name']} (owner={item['owner']}): {item['verdict']}")
            for server, state in item["replicas"].items():
                print(f"    {server}: {state}")

    def cmd_status(self, args):
        status = self.proxy.status()
        print(f"Active clients ({len(status['clients'])}/{status['max_clients']}):")
        for client in status["clients"]:
            print(f"  {client['username']}  {client['client_id']}  pid={client['pid']}  "
                  f"since={client['login_time']}")
        print("Storage servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state}")
        print(f"Files ({len(status['files'])}):")
        for item in status["files"]:
            servers = ",".join(item["servers"]) or "none"
            print(f"  {item['name']}  owner={item['owner']}  servers={servers}")

    def cmd_config(self, args):
        config = self.proxy.system_config
        servers = config["storage_servers"]
        print(f"Storage servers: {len(servers)} ({', '.join(servers)})")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_size']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")

    def cmd_init(self, args):
        ensure_layout()
        print("System initialized.")

    def cmd_cleanup(self, args):
        cleanup_user_data()
        self.client.clear_cache()
        print("System data cleaned up. Configuration preserved.")


def main():
    ensure_layout()
    proxy = Proxy()
    client = Client(proxy)
    shell = Shell(proxy, client)
    interactive = sys.stdin.isatty()
    print("Simplified distributed file system ready. Type 'help' for commands.")
    try:
        while True:
            if interactive:
                print("dfs> ", end="", flush=True)
            line = sys.stdin.readline()
            if not line:
                break
            if not shell.execute(line):
                break
    except KeyboardInterrupt:
        print()
    finally:
        client.close()
    return 0
