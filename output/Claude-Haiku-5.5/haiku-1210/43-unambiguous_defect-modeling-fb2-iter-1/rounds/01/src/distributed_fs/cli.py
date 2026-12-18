"""Command-line shell: reads commands line by line from stdin."""

import shlex
import sys
import time

from distributed_fs.client import Client
from distributed_fs.protocol import FSError, STATUS_NOT_LOGGED_IN
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>      permission: full, writable, readonly, private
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


def _format_replicas(replicas):
    return ", ".join(f"{server}={state}" for server, state in replicas.items())


def _fmt_time(timestamp):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Shell:
    def __init__(self, proxy=None, stdin=None, stdout=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.stdin = stdin if stdin is not None else sys.stdin
        self.stdout = stdout if stdout is not None else sys.stdout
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

    def say(self, text=""):
        self.stdout.write(f"{text}\n")
        self.stdout.flush()

    def run(self):
        try:
            for line in self.stdin:
                if not self.execute(line):
                    break
        finally:
            self.shutdown()
        return 0

    def execute(self, line):
        """Execute one command line. Returns False when the shell should stop."""
        line = line.strip()
        if not line:
            return True
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            self.say(f"Invalid command syntax: {exc}")
            return True
        command, args = tokens[0].lower(), tokens[1:]
        if command == "exit":
            return False
        handler = self.commands.get(command)
        if handler is None:
            self.say(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(args)
        except FSError as exc:
            self.say(exc.message)
        except Exception as exc:
            self.say(f"Error: {exc}")
        return True

    def shutdown(self):
        if self.client.session_id:
            try:
                self.proxy.logout(self.client.session_id)
            except Exception:
                pass
        self.client.shutdown()

    def _require_login(self):
        if not self.client.session_id:
            raise FSError("Please login first.", STATUS_NOT_LOGGED_IN)
        return self.client.session_id

    # ----- commands -----

    def cmd_login(self, args):
        if len(args) != 2:
            return self.say("Usage: login <username> <password>")
        if self.client.session_id:
            return self.say(f"Already logged in as {self.client.username}. Logout first.")
        username, password = args
        session_id = self.proxy.login(self.client.client_id, username, password)
        self.client.attach(session_id, username)
        self.say(f"Login successful. Welcome, {username}!")

    def cmd_logout(self, args):
        if not self.client.session_id:
            return self.say("Not logged in.")
        self.proxy.logout(self.client.session_id)
        self.client.on_logout()
        self.say("Logged out successfully.")

    def cmd_create(self, args):
        if len(args) != 2:
            return self.say("Usage: create <filename> <permission>")
        session_id = self._require_login()
        self.proxy.create_file(session_id, args[0], args[1])
        self.say("File created successfully.")

    def cmd_read(self, args):
        if len(args) != 1:
            return self.say("Usage: read <filename>")
        self._require_login()
        content = self.client.read_file(args[0])
        self.say(f"--- {args[0]} (source: {self.client.last_source}) ---")
        self.stdout.write(content)
        if content and not content.endswith("\n"):
            self.say()
        self.say("--- end of file ---")

    def cmd_write(self, args):
        if not args:
            return self.say('Usage: write <filename> "<content>"')
        session_id = self._require_login()
        file_name = args[0]
        content = " ".join(args[1:]).replace("\\n", "\n")
        self.proxy.write_file(session_id, file_name, content)
        self.client.on_write(file_name, content)
        self.say("File written successfully.")

    def cmd_delete(self, args):
        if len(args) != 1:
            return self.say("Usage: delete <filename>")
        session_id = self._require_login()
        self.proxy.delete_file(session_id, args[0])
        self.client.on_delete(args[0])
        self.say("File deleted successfully.")

    def cmd_search(self, args):
        if len(args) != 1:
            return self.say("Usage: search <keyword>")
        session_id = self._require_login()
        keyword = args[0]
        results = self.proxy.search_files(session_id, keyword)
        cached = self.client.cached_matches(keyword)
        self.say(f"Search results for '{keyword}':")
        if not results:
            self.say("  (no matching files on storage servers)")
        for result in results:
            readable = "yes" if result["readable"] else "no"
            self.say(f"  {result['name']}  owner={result['owner']}  permission={result['permission']}  "
                     f"readable={readable}  replicas: {_format_replicas(result['replicas'])}")
        self.say("Local cache: " + (", ".join(cached) if cached else "(none)"))

    def cmd_ls(self, args):
        if len(args) > 1:
            return self.say("Usage: ls [username]")
        session_id = self._require_login()
        owner = args[0] if args else None
        files = self.proxy.list_files(session_id, owner)
        self.say(f"Files of {owner or self.client.username}:")
        if not files:
            self.say("  (no files)")
        for item in files:
            self.say(f"  {item['name']:<24} owner={item['owner']:<10} permission={item['permission']:<9} "
                     f"replicas: {_format_replicas(item['replicas'])}")

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        self.say("Cache cleared.")

    def cmd_integrity(self, args):
        results = self.proxy.integrity_check()
        if not results:
            return self.say("No files to check.")
        self.say("Integrity check:")
        for item in results:
            repaired = f", repaired on {', '.join(item['repaired'])}" if item["repaired"] else ""
            self.say(f"  {item['identifier']}: status={item['status']}, "
                     f"replicas: {_format_replicas(item['replicas'])}{repaired}")
        consistent = sum(1 for item in results if item["status"] == "CONSISTENT")
        self.say(f"Summary: {consistent}/{len(results)} files consistent.")

    def cmd_status(self, args):
        status = self.proxy.system_status()
        clients = status["clients"]
        self.say(f"Active clients ({len(clients)}/{status['max_clients']}):")
        for client in clients:
            self.say(f"  {client['client_id']}  user={client['username']}  "
                     f"logged_in_at={_fmt_time(client['login_time'])}")
        if not clients:
            self.say("  (none)")
        self.say("Storage servers:")
        for name, info in status["servers"].items():
            self.say(f"  {name}: {info['status']} (files: {info['files']})")
        self.say("File distribution:")
        for ident, holders in status["files"].items():
            self.say(f"  {ident} -> {', '.join(holders) if holders else 'no replicas'}")
        if not status["files"]:
            self.say("  (no files)")

    def cmd_config(self, args):
        cfg = self.proxy.show_config()
        self.say("System configuration:")
        self.say(f"  Storage server count: {cfg['storage_server_count']}")
        self.say(f"  Maximum clients: {cfg['max_clients']}")
        self.say(f"  Cache capacity limit: {cfg['cache_size']} files")
        self.say(f"  Operation timeout: {cfg['operation_timeout']} seconds")
        self.say(f"  Maximum file size: {cfg['max_file_size']} bytes")

    def cmd_init(self, args):
        self.proxy.init_system()
        self.say("System initialized.")

    def cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.client.clear_cache()
        self.say("System cleaned up.")

    def cmd_help(self, args):
        self.say(HELP_TEXT)


def main():
    shell = Shell()
    return shell.run()
