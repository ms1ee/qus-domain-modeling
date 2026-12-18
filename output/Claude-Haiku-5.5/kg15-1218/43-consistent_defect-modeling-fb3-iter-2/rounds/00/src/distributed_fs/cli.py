"""Command-line interface: reads commands line by line from stdin."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out
  create <filename> <permission>     permission: writable | readonly | private | shared
  read <filename>                    read a file
  write <filename> "<content>"       write a file
  delete <filename>                  delete a file
  search <keyword>                   search files by name
  ls [username]                      list files of a user (default: you)
  clear-cache                        clear the local cache
  integrity                          check replica integrity
  status                             show sessions, storage servers and distribution
  config                             show system configuration
  init                               initialize the directory structure
  cleanup                            delete user data (keeps config/)
  help                               show this help
  exit                               exit the program"""


class Shell(object):
    """Executes commands for one client process."""

    def __init__(self):
        self.proxy = Proxy()
        self.client = Client(self.proxy)

    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        finally:
            self._logout_if_needed()

    def execute(self, line):
        """Run one command. Returns False when the program should exit."""
        try:
            args = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not args:
            return True
        command = args[0].lower()
        handler = getattr(self, "cmd_" + command.replace("-", "_"), None)
        if handler is None:
            print("Unknown command: %s. Type 'help' for usage." % args[0])
            return True
        try:
            result = handler(args[1:])
        except FSError as exc:
            print(str(exc))
            return True
        except OSError as exc:
            print("System error: %s" % exc)
            return True
        except Exception as exc:  # keep the shell alive on unexpected errors
            print("Error: %s" % exc)
            return True
        return result is not False

    # ----- helpers -------------------------------------------------------

    def _require_login(self):
        if self.client.session_id is None:
            raise FSError("Please login first.")
        return self.client.session_id

    def _logout_if_needed(self):
        if self.client.session_id is not None:
            self.client.logout()

    # ----- session commands -----------------------------------------------

    def cmd_login(self, args):
        if len(args) != 2:
            raise FSError("Usage: login <username> <password>")
        if self.client.session_id is not None:
            raise FSError("Already logged in as %s. Please logout first." % self.client.username)
        self.client.login(args[0], args[1])
        print("Login successful.")

    def cmd_logout(self, args):
        self._require_login()
        self.client.logout()
        print("Logged out.")

    def cmd_exit(self, args):
        self._logout_if_needed()
        print("Goodbye.")
        return False

    # ----- file commands --------------------------------------------------

    def cmd_create(self, args):
        if len(args) != 2:
            raise FSError("Usage: create <filename> <permission>")
        sid = self._require_login()
        self.proxy.create_file(sid, args[0], args[1])
        print("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            raise FSError("Usage: read <filename>")
        sid = self._require_login()
        owner, base = self.proxy.check_access(sid, args[0], "read")
        key = "%s@%s" % (base, owner)
        content = self.client.read_file(key)
        print("--- Content of %s ---" % base)
        print(content)

    def cmd_write(self, args):
        if len(args) < 2:
            raise FSError('Usage: write <filename> "<content>"')
        sid = self._require_login()
        name = args[0]
        content = " ".join(args[1:])
        owner, base = self.proxy.check_access(sid, name, "write")
        key = "%s@%s" % (base, owner)
        self.proxy.write_file(sid, key, content)
        self.client.update_cache(key, content)
        print("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            raise FSError("Usage: delete <filename>")
        sid = self._require_login()
        owner, base = self.proxy.check_access(sid, args[0], "delete")
        key = "%s@%s" % (base, owner)
        self.proxy.delete_file(sid, key)
        self.client.invalidate(key)
        print("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            raise FSError("Usage: search <keyword>")
        sid = self._require_login()
        keyword = args[0]
        results = self.proxy.search_files(sid, keyword)
        shown = set()
        if results:
            print("Search results for '%s':" % keyword)
        for item in results:
            key = "%s@%s" % (item["file_name"], item["owner"])
            shown.add(key)
            print("  %s/%s  permission=%s  size=%s  servers=%s  cached=%s" % (
                item["owner"], item["file_name"], item["permission"], item["size"],
                ",".join(item["servers"]) or "-",
                "yes" if self.client.is_cached(key) else "no"))
        local = [k for k in self.client.cache_queue
                 if keyword.lower() in k.lower() and k not in shown]
        if local:
            print("Local cache:")
            for key in local:
                print("  (local cache) %s" % key)
        if not results and not local:
            print("No files found.")

    def cmd_ls(self, args):
        if len(args) > 1:
            raise FSError("Usage: ls [username]")
        sid = self._require_login()
        target = args[0] if args else None
        results = self.proxy.list_files(sid, target)
        label = target or self.client.username
        if not results:
            print("No files found for %s." % label)
            return
        print("Files of %s:" % label)
        for item in results:
            print("  %s  owner=%s  permission=%s  size=%s  created=%s  servers=%s" % (
                item["file_name"], item["owner"], item["permission"], item["size"],
                item["created_at"], ",".join(item["servers"]) or "-"))

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    # ----- system commands ------------------------------------------------

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check(self.client.session_id)
        if not results:
            print("No files to check.")
            return
        consistent = 0
        for item in results:
            state = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            if item["consistent"]:
                consistent += 1
            replicas = ", ".join("%s=%s" % (s, v) for s, v in sorted(item["replicas"].items()))
            print("%s: %s [%s]" % (item["file_id"], state, replicas))
            if not item.get("exists", True):
                print("  note: no metadata record for this file")
            if item["recovered"]:
                print("  recovered replicas on: %s" % ", ".join(item["recovered"]))
        print("Summary: %d/%d files consistent" % (consistent, len(results)))

    def cmd_status(self, args):
        st = self.proxy.status()
        print("Active Sessions: %d / %d" % (st["active_sessions"], st["max_clients"]))
        for session in st["sessions"]:
            print("  %s (client %s)" % (session["username"], session["client_id"]))
        print("Storage Servers:")
        for name, state in st["servers"].items():
            print("  %s: %s" % (name, state))
        print("File Distribution:")
        if not st["files"]:
            print("  (no files)")
        for fid, servers in sorted(st["files"].items()):
            print("  %s: %s" % (fid, ", ".join(servers) or "-"))

    def cmd_config(self, args):
        cfg = self.proxy.config_info()
        print("System Configuration:")
        print("  Storage server count: %d" % cfg["storage_server_count"])
        print("  Maximum clients: %d" % cfg["max_clients"])
        print("  Cache capacity limit: %d files" % cfg["cache_size"])
        print("  Operation timeout: %d seconds" % cfg["operation_timeout"])

    def cmd_init(self, args):
        self.proxy.init_system()
        print("System initialized.")

    def cmd_cleanup(self, args):
        self._logout_if_needed()
        self.proxy.cleanup_system()
        self.client.clear_cache()
        print("System cleaned up.")

    def cmd_help(self, args):
        print(HELP_TEXT)


def main():
    shell = Shell()
    shell.run(iter(sys.stdin.readline, ""))
    return 0
