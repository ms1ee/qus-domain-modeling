"""Command-line interface reading commands from stdin."""
import os
import re
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.permissions import LEVELS
from distributed_fs.proxy import Proxy

WRITE_PATTERN = re.compile(r'^write\s+(\S+)\s+"((?:[^"\\]|\\.)*)"\s*$', re.DOTALL)
ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"'}

HELP_TEXT = """Commands:
  login <username> <password>            Log in
  logout                                 Log out
  create <filename> <permission>         Create a file (full|writable|readonly|private)
  read <filename>                        Read a file
  write <filename> "<content>"           Write text content to a file
  delete <filename>                      Delete a file
  search <keyword>                       Search cache and storage servers
  ls [username]                          List files and their distribution
  clear-cache                            Clear the local cache
  integrity                              Check replica integrity
  status                                 Show system status
  config                                 Show system configuration
  init                                   Initialize directory structure
  cleanup                                Delete all user data (keeps config/)
  help                                   Show this help
  exit                                   Exit the system"""


def _unescape(raw):
    return re.sub(r"\\(.)", lambda m: ESCAPES.get(m.group(1), "\\" + m.group(1)), raw)


class Shell:
    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
        self.handlers = {
            "help": self._help,
            "login": self._login,
            "logout": self._logout,
            "create": self._create,
            "read": self._read,
            "delete": self._delete,
            "search": self._search,
            "ls": self._ls,
            "clear-cache": self._clear_cache,
            "integrity": self._integrity,
            "status": self._status,
            "config": self._config,
            "init": self._init,
            "cleanup": self._cleanup,
        }

    # ----- driver --------------------------------------------------------
    def run(self, stream):
        interactive = bool(getattr(stream, "isatty", lambda: False)())
        while True:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = stream.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            if not self.execute(line):
                break

    def execute(self, line):
        """Execute one command. Returns False when the session should end."""
        try:
            return self._dispatch(line)
        except DFSError as exc:
            print(str(exc))
        except OSError as exc:
            print("Error: {}".format(exc))
        return True

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except DFSError:
                pass
            self.client.detach_session()
        self.client.close()

    def _dispatch(self, line):
        parts = line.split()
        command = parts[0].lower()
        args = parts[1:]
        if command == "write":
            self._write(line)
            return True
        if command == "exit":
            print("Goodbye.")
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print("Unknown command: {}. Type 'help' for a list of commands.".format(command))
            return True
        handler(args)
        return True

    def _require_login(self):
        if not self.client.session_id:
            raise DFSError("Please login first. Usage: login <username> <password>")

    # ----- handlers ------------------------------------------------------
    def _help(self, args):
        print(HELP_TEXT)

    def _login(self, args):
        if len(args) != 2:
            print("Usage: login <username> <password>")
            return
        if self.client.session_id:
            print("Already logged in as {}. Please logout first.".format(self.client.username))
            return
        session_id = self.proxy.login(args[0], args[1], self.client.client_id)
        self.client.attach_session(session_id, args[0])
        print("Login successful.")

    def _logout(self, args):
        self._require_login()
        self.proxy.logout(self.client.session_id)
        self.client.detach_session()
        print("Logged out.")

    def _create(self, args):
        self._require_login()
        if len(args) != 2:
            print("Usage: create <filename> <permission>  (permission: {})".format("|".join(LEVELS)))
            return
        self.proxy.create_file(self.client.session_id, args[0], args[1].lower())
        print("File created successfully.")

    def _read(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: read <filename>")
            return
        content = self.client.read_file(args[0])
        print("--- Content of {} ---".format(args[0]))
        print(content)

    def _write(self, line):
        self._require_login()
        match = WRITE_PATTERN.match(line)
        if not match:
            print('Usage: write <filename> "<content>"')
            return
        file_name = match.group(1)
        content = _unescape(match.group(2))
        self.proxy.write_file(self.client.session_id, file_name, content)
        self.client.cache_store(file_name, content)
        print("File written successfully.")

    def _delete(self, args):
        self._require_login()
        if len(args) != 1:
            print("Usage: delete <filename>")
            return
        self.proxy.delete_file(self.client.session_id, args[0])
        self.client.invalidate(args[0])
        print("File deleted successfully.")

    def _search(self, args):
        if len(args) != 1:
            print("Usage: search <keyword>")
            return
        self._require_login()
        keyword = args[0]
        cached = self.client.search_cache(keyword)
        remote = self.proxy.search_files(self.client.session_id, keyword)
        if not cached and not remote:
            print("No files found.")
            return
        for name in cached:
            print("[cache] {}".format(name))
        for item in remote:
            locations = ",".join(item["locations"]) if item["locations"] else "none"
            print("[storage] {} owner={} permission={} locations={} readable={}".format(
                item["file_name"], item["owner"], item["permission"], locations,
                "yes" if item["readable"] else "no"))

    def _ls(self, args):
        self._require_login()
        owner = args[0] if args else None
        rows = self.proxy.list_files(self.client.session_id, owner)
        if not rows:
            print("No files found.")
            return
        print("{:<24} {:<10} {:<10} {:>8}  {}".format("FILE", "OWNER", "PERMISSION", "SIZE", "DISTRIBUTION"))
        for row in rows:
            distribution = ", ".join("{}={}".format(sid, state)
                                     for sid, state in sorted(row["replicas"].items()))
            print("{:<24} {:<10} {:<10} {:>8}  {}".format(
                row["file_name"], row["owner"], row["permission"], row["size"], distribution))

    def _clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")

    def _integrity(self, args):
        report = self.proxy.integrity_check()
        if not report:
            print("No files to check.")
            return
        consistent_count = 0
        for item in report:
            distribution = ", ".join("{}={}".format(sid, state)
                                     for sid, state in sorted(item["replicas"].items()))
            status = "CONSISTENT" if item["consistent"] else "INCONSISTENT"
            if item["consistent"]:
                consistent_count += 1
            line = "{}: {} [{}]".format(item["file_id"], distribution, status)
            if item["repaired"]:
                line += " repaired={}".format(",".join(item["repaired"]))
            print(line)
        print("Integrity check finished: {} file(s), {} consistent.".format(len(report), consistent_count))

    def _status(self, args):
        status = self.proxy.status()
        print("Active Sessions: {} / {}".format(status["active_sessions"], status["max_clients"]))
        if status["active_users"]:
            print("Logged-in users: " + ", ".join(status["active_users"]))
        print("Storage servers:")
        for server_id, info in status["servers"].items():
            print("  {}: {} ({})".format(server_id, info["status"], info["path"]))
        print("File distribution:")
        for server_id, count in status["distribution"].items():
            print("  {}: {} file(s)".format(server_id, count))
        print("Total files: {}".format(status["file_count"]))

    def _config(self, args):
        config = self.proxy.config_info()
        print("Storage server count: {}".format(config["storage_server_count"]))
        print("Maximum clients: {}".format(config["max_clients"]))
        print("Cache capacity: {}".format(config["cache_size"]))
        print("Operation timeout (seconds): {}".format(config["operation_timeout"]))

    def _init(self, args):
        print(self.proxy.initialize())

    def _cleanup(self, args):
        self.proxy.cleanup()
        self.client.clear_cache()
        print("System cleanup completed.")


def main():
    proxy = Proxy()
    client = Client(proxy)
    shell = Shell(proxy, client)
    try:
        shell.run(sys.stdin)
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        shell.shutdown()
    return 0
