"""Command-line interface: reads commands from stdin line by line."""

import re
import sys

from .client import Client
from .config import FSError, PERMISSION_LEVELS
from .proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        Log in as a user
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write text content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search files by name
  ls [username]                      List files of a user (default: current user)
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show system status
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Exit the program"""

WRITE_PATTERN = re.compile(r'^(\S+)\s+"(.*)"$')


class Shell:
    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)
        self.handlers = {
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
        }

    # ----- dispatch ---------------------------------------------------------
    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line:
            return True
        parts = line.split(maxsplit=1)
        command = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            result = handler(args)
        except FSError as exc:
            print(exc)
            return True
        except OSError as exc:
            print(f"System error: {exc}")
            return True
        return result is not False

    def run(self, stream):
        try:
            for raw in stream:
                if not self.execute(raw):
                    break
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except FSError:
                pass
        self.client.detach()

    def _session_id(self):
        if not self.client.session_id:
            raise FSError("Not logged in. Please login first.")
        return self.client.session_id

    # ----- handlers ---------------------------------------------------------
    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_login(self, args):
        parts = args.split()
        if len(parts) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        username, password = parts
        session_id = self.proxy.login(username, password, self.client.client_id)
        self.client.attach(session_id, username)
        print("Login successful.")

    def cmd_logout(self, args):
        if not self.client.session_id:
            print("Not logged in.")
            return
        try:
            self.proxy.logout(self.client.session_id)
        except FSError:
            pass
        self.client.detach()
        print("Logged out.")

    def cmd_create(self, args):
        parts = args.split()
        if len(parts) != 2:
            print("Usage: create <filename> <permission>")
            return
        name, permission = parts
        if permission not in PERMISSION_LEVELS:
            print("Invalid permission. Use full, writable, readonly or private.")
            return
        session_id = self._session_id()
        self.proxy.create_file(session_id, name, permission)
        print("File created successfully.")

    def cmd_read(self, args):
        name = args.strip()
        if not name or len(name.split()) != 1:
            print("Usage: read <filename>")
            return
        self._session_id()
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        sys.stdout.write(content)
        if not content.endswith("\n"):
            sys.stdout.write("\n")

    def cmd_write(self, args):
        match = WRITE_PATTERN.match(args.strip())
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        name, content = match.group(1), match.group(2)
        self._session_id()
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        name = args.strip()
        if not name or len(name.split()) != 1:
            print("Usage: delete <filename>")
            return
        self._session_id()
        self.client.delete_file(name)
        print("File deleted successfully.")

    def cmd_search(self, args):
        keyword = args.strip()
        if not keyword or len(keyword.split()) != 1:
            print("Usage: search <keyword>")
            return
        session_id = self._session_id()
        results = self.proxy.search_files(session_id, keyword)
        seen = set()
        if not results and not any(keyword.lower() in n.lower() for n in self.client.cache_queue):
            print("No files found.")
            return
        for item in results:
            seen.add(item["name"])
            cached = "yes" if item["name"] in self.client.cache_queue else "no"
            replicas = ",".join(item["replicas"]) or "-"
            print(f"{item['identifier']} | owner={item['owner']} | permission={item['permission']} "
                  f"| storage={replicas} | cache={cached}")
        for name in self.client.cache_queue:
            if keyword.lower() in name.lower() and name not in seen:
                print(f"{name} | location: local cache only")

    def cmd_ls(self, args):
        parts = args.split()
        if len(parts) > 1:
            print("Usage: ls [username]")
            return
        session_id = self._session_id()
        target = parts[0] if parts else None
        entries = self.proxy.list_files(session_id, target)
        owner = target or self.client.username
        print(f"Files of {owner}:")
        if not entries:
            print("No files.")
            return
        for e in entries:
            replicas = ",".join(e["replicas"]) or "-"
            print(f"{e['name']}  permission={e['permission']}  size={e['size']}  replicas={replicas}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        reports = self.proxy.integrity_check()
        if not reports:
            print("No files to check.")
            return
        print("Integrity check:")
        for rep in reports:
            details = ", ".join(f"{srv}={state}" for srv, state in rep["replicas"].items())
            print(f"{rep['identifier']}: status={rep['status']} | {details}")
        print(f"Checked {len(reports)} file(s).")

    def cmd_status(self, args):
        st = self.proxy.status()
        active = st["active_sessions"]
        print(f"Active Sessions: {len(active)} / {st['max_clients']}")
        for rec in active:
            print(f"  client={rec.get('client_id')} user={rec.get('username')} "
                  f"login={rec.get('login_time')}")
        print("Storage servers:")
        for srv in st["servers"]:
            state = "online" if srv["healthy"] else "offline"
            print(f"  {srv['name']}: {state} (files={srv['files']})")
        print("File distribution:")
        if not st["distribution"]:
            print("  (no files)")
        for item in st["distribution"]:
            replicas = ",".join(item["replicas"]) or "-"
            print(f"  {item['identifier']} -> {replicas}")

    def cmd_config(self, args):
        cfg = self.proxy.config_summary()
        print("System configuration:")
        print(f"  Storage servers: {cfg['storage_servers']}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']} files")
        print(f"  Operation timeout threshold: {cfg['operation_timeout']} seconds")

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_exit(self, args):
        print("Goodbye.")
        return False


def main(argv=None):
    shell = Shell()
    shell.run(sys.stdin)
    return 0
