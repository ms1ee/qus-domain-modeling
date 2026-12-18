"""Command line interface: reads commands from stdin line by line."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.common import (
    FSError,
    cleanup_user_data,
    ensure_layout,
    log_operation,
)
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>          log in as a user
  logout                               log out the current user
  create <filename> <permission>       create a file (full, writable, readonly, private)
  read <filename>                      read a file
  write <filename> "<content>"         write text content to a file
  delete <filename>                    delete a file
  search <keyword>                     search cache and storage servers
  ls [username]                        list files of a user and their distribution
  clear-cache                          clear the local cache
  integrity                            check and repair replica integrity
  status                               show clients, storage servers and file distribution
  config                               show system configuration
  init                                 create the system directory structure
  cleanup                              delete all user data (config/ is preserved)
  help                                 show this help
  exit                                 exit the system"""


class Shell:
    """Dispatches command lines to handlers."""

    def __init__(self, proxy):
        self.proxy = proxy
        self.client = None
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
            "exit": self.cmd_exit,
        }

    # ------------------------------------------------------------------
    def execute(self, line):
        """Run one command line. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            return True
        if not tokens:
            return True
        name, args = tokens[0].lower(), tokens[1:]
        handler = self.handlers.get(name)
        if handler is None:
            print(f"Unknown command: {name}. Type 'help' for usage.")
            return True
        try:
            result = handler(args)
        except FSError as exc:
            print(exc)
        except OSError as exc:
            print(f"System error: {exc}")
        else:
            return result is not False
        return True

    def shutdown(self):
        self._logout_current()

    def _require_client(self):
        if self.client is None or not self.client.session_id:
            raise FSError("Please login first.")
        return self.client

    def _logout_current(self):
        client = self.client
        if client is None:
            return
        try:
            self.proxy.logout(client.session_id)
        except FSError:
            pass
        finally:
            client.destroy()
            self.client = None

    # ------------------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client is not None:
            self._logout_current()
        client = Client(self.proxy)
        try:
            session_id = self.proxy.login(args[0], args[1], client.client_id)
        except FSError as exc:
            print(exc)
            return
        client.attach_session(session_id, args[0])
        self.client = client
        print(f"Login successful. Welcome, {args[0]}.")

    def cmd_logout(self, args):
        self._require_client()
        self._logout_current()
        print("Logged out.")

    def cmd_create(self, args):
        if len(args) != 2:
            print("Usage: create <filename> <permission>")
            return
        client = self._require_client()
        self.proxy.create_file(client.session_id, args[0], args[1].lower())
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        client = self._require_client()
        name = args[0]
        self.proxy.authorize_read(client.session_id, name)
        content = client.read_file(name)
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            print('Usage: write <filename> "<content>"')
            return
        client = self._require_client()
        name = args[0]
        content = " ".join(args[1:])
        self.proxy.write_file(client.session_id, name, content)
        client.update_cache(name, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        client = self._require_client()
        self.proxy.delete_file(client.session_id, args[0])
        client.invalidate(args[0])
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        client = self._require_client()
        keyword = args[0]
        results = self.proxy.search_files(client.session_id, keyword)
        cached = client.search_cache(keyword)
        if not results and not cached:
            print("No files found.")
            return
        result_names = set()
        for item in results:
            result_names.add(item["name"])
            locations = list(item["servers"])
            if item["name"] in cached:
                locations.insert(0, "cache")
            print(
                f"{item['name']}  owner={item['owner']}  permission={item['permission']}  "
                f"location={','.join(locations)}"
            )
        for name in cached:
            if name not in result_names:
                print(f"{name}  location=cache")

    def cmd_ls(self, args):
        if len(args) > 1:
            print("Usage: ls [username]")
            return
        client = self._require_client()
        target = args[0] if args else client.username
        rows = self.proxy.list_files(client.session_id, target)
        cached = set(client.cached_names())
        print(f"Files of {target}:")
        if not rows:
            print("  (no files)")
            return
        for row in rows:
            cache_flag = " cache=yes" if row["name"] in cached else ""
            print(
                f"  {row['name']}  permission={row['permission']}  size={row['size']}B  "
                f"servers={','.join(row['servers'])}{cache_flag}"
            )

    def cmd_clear_cache(self, args):
        if self.client is not None:
            self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        issues = 0
        for item in results:
            if item["status"] != "CONSISTENT":
                issues += 1
            replicas = ", ".join(f"{srv}={state}" for srv, state in item["replicas"].items())
            repaired = " (repaired)" if item["repaired"] else ""
            print(f"{item['file_id']}: {item['status']} [{replicas}]{repaired}")
        print(f"Checked {len(results)} file(s), {issues} with issues.")

    def cmd_status(self, args):
        info = self.proxy.system_status()
        print(f"Active clients: {len(info['active_clients'])} / {info['max_clients']}")
        for client in info["active_clients"]:
            print(
                f"  user={client['username']} client={client['client_id']} "
                f"session={client['session_id']} since={client['login_time']}"
            )
        print("Storage servers:")
        for srv, state in info["storage_servers"].items():
            print(f"  {srv}: {state}")
        print("File distribution:")
        if not info["files"]:
            print("  (no files)")
        for item in info["files"]:
            locations = ", ".join(item["servers"]) or "none"
            print(f"  {item['file_id']}: {locations}")

    def cmd_config(self, args):
        cfg = self.proxy.system_config
        print(f"Storage server count: {cfg['storage_server_count']}")
        print(f"Maximum client count: {self.proxy.max_clients}")
        print(f"Cache capacity limit: {cfg['cache_size']} files")
        print(f"Operation timeout threshold: {self.proxy.operation_timeout} seconds")

    def cmd_init(self, args):
        ensure_layout()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self._logout_current()
        cleanup_user_data()
        log_operation("system", "CLEANUP", "-", "SUCCESS")
        print("System cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)

    def cmd_exit(self, args):
        self.shutdown()
        print("Goodbye.")
        return False


def main():
    ensure_layout()
    proxy = Proxy()
    shell = Shell(proxy)
    try:
        while True:
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not shell.execute(line):
                break
    finally:
        shell.shutdown()
    return 0
