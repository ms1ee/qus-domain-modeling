"""Command-line shell: reads commands line by line and prints results."""

import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import DFSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out the current user
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>                    read a file
  write <filename> "<content>"       write text content to a file
  delete <filename>                  delete a file
  search <keyword>                   search local cache and storage servers
  ls                                 list your files and their distribution
  clear-cache                        clear the local cache
  integrity                          check replica integrity and recover broken replicas
  status                             show sessions, storage servers and distribution
  config                             show system configuration
  init                               create the system directory structure
  cleanup                            delete user data (config is preserved)
  help                               show this help
  exit                               exit the system"""

USAGE = {
    "login": "Usage: login <username> <password>",
    "create": "Usage: create <filename> <permission>",
    "read": "Usage: read <filename>",
    "write": 'Usage: write <filename> "<content>"',
    "delete": "Usage: delete <filename>",
    "search": "Usage: search <keyword>",
}


class Shell:
    def __init__(self, output=None):
        self.out = output if output is not None else sys.stdout
        self.proxy = Proxy()
        self.client = None
        self._commands = {
            "help": self._cmd_help,
            "login": self._cmd_login,
            "logout": self._cmd_logout,
            "exit": self._cmd_exit,
            "create": self._cmd_create,
            "read": self._cmd_read,
            "write": self._cmd_write,
            "delete": self._cmd_delete,
            "search": self._cmd_search,
            "ls": self._cmd_ls,
            "clear-cache": self._cmd_clear_cache,
            "integrity": self._cmd_integrity,
            "status": self._cmd_status,
            "config": self._cmd_config,
            "init": self._cmd_init,
            "cleanup": self._cmd_cleanup,
        }

    def say(self, text=""):
        print(text, file=self.out)

    def run(self, lines):
        try:
            for raw in lines:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if not self.execute(line):
                    break
                self.out.flush()
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client is not None:
            try:
                self.client.logout()
            except DFSError as error:
                self.say(error.message)
            self.client = None
        self.out.flush()

    def execute(self, line):
        """Execute one command line. Returns False when the shell should exit."""
        try:
            parts = shlex.split(line)
        except ValueError:
            self.say("Invalid command: unbalanced quotes.")
            return True
        if not parts:
            return True
        command = parts[0].lower()
        args = parts[1:]
        handler = self._commands.get(command)
        if handler is None:
            self.say(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            result = handler(args)
        except DFSError as error:
            self.say(error.message)
            return True
        except OSError as error:
            self.say(f"System error: {error}")
            return True
        return result is not False

    def _require_login(self):
        if self.client is None or self.client.session_id is None:
            raise DFSError("Please login first.")
        return self.client

    # ----- handlers ------------------------------------------------------------

    def _cmd_help(self, args):
        self.say(HELP_TEXT)

    def _cmd_login(self, args):
        if len(args) != 2:
            self.say(USAGE["login"])
            return
        if self.client is not None:
            self.say("Already logged in. Please logout first.")
            return
        username, password = args
        session_id = self.proxy.login(username, password)
        client = Client(self.proxy)
        client.bind_session(session_id, username)
        self.client = client
        self.say("Login successful.")

    def _cmd_logout(self, args):
        client = self._require_login()
        client.logout()
        self.client = None
        self.say("Logout successful.")

    def _cmd_exit(self, args):
        if self.client is not None:
            self.client.logout()
            self.client = None
        self.say("Goodbye.")
        return False

    def _cmd_create(self, args):
        if len(args) != 2:
            self.say(USAGE["create"])
            return
        client = self._require_login()
        client.create_file(args[0], args[1])
        self.say("File created successfully.")

    def _cmd_read(self, args):
        if len(args) != 1:
            self.say(USAGE["read"])
            return
        client = self._require_login()
        content = client.read_file(args[0])
        self.say(f"--- Content of {args[0]} ---")
        if content:
            self.out.write(content)
            if not content.endswith("\n"):
                self.out.write("\n")

    def _cmd_write(self, args):
        if len(args) < 1:
            self.say(USAGE["write"])
            return
        client = self._require_login()
        content = " ".join(args[1:])
        client.write_file(args[0], content)
        self.say("File written successfully.")

    def _cmd_delete(self, args):
        if len(args) != 1:
            self.say(USAGE["delete"])
            return
        client = self._require_login()
        client.delete_file(args[0])
        self.say("File deleted successfully.")

    def _cmd_search(self, args):
        if len(args) < 1:
            self.say(USAGE["search"])
            return
        client = self._require_login()
        cache_matches, storage_matches = client.search(" ".join(args))
        self.say("Local cache matches:")
        if not cache_matches:
            self.say("  (none)")
        for name in cache_matches:
            self.say(f"  {name}")
        self.say("Storage matches:")
        if not storage_matches:
            self.say("  (none)")
        for row in storage_matches:
            locations = ", ".join(row["locations"]) if row["locations"] else "no copies found"
            self.say(f"  {row['file_name']} (owner: {row['owner_id']}, mode: {row['mode']}): {locations}")

    def _cmd_ls(self, args):
        client = self._require_login()
        rows = client.list_files()
        self.say(f"Files of {client.username}:")
        if not rows:
            self.say("  (no files)")
        for row in rows:
            distribution = "  ".join(f"{sid}:{status}" for sid, status in row["distribution"].items())
            self.say(f"  {row['file_name']:<20} {row['mode']:<9} {row['size']:>8} bytes  {distribution}")

    def _cmd_clear_cache(self, args):
        client = self._require_login()
        client.clear_cache()
        self.say("Cache cleared.")

    def _cmd_integrity(self, args):
        client = self._require_login()
        rows = self.proxy.integrity_check(client.session_id)
        if not rows:
            self.say("No files to check.")
            return
        consistent = 0
        for row in rows:
            if "error" in row:
                self.say(f"{row['file_id']}: check skipped ({row['error']})")
                continue
            replicas = " ".join(f"{sid}={status}" for sid, status in row["replicas"].items())
            state = "CONSISTENT" if row["consistent"] else "INCONSISTENT"
            if row["consistent"]:
                consistent += 1
            line = f"{row['file_name']} (owner: {row['owner_id']}): {replicas} -> {state}"
            if row["recovered"]:
                line += f" [recovered: {', '.join(row['recovered'])}]"
            self.say(line)
        self.say(f"Integrity check complete: {consistent}/{len(rows)} file(s) consistent.")

    def _cmd_status(self, args):
        data = self.proxy.status()
        sessions = data["active_sessions"]
        self.say(f"Active Sessions: {len(sessions)} / {data['max_clients']}")
        for session in sessions:
            self.say(f"  {session.get('client_id')} (user: {session.get('username')})")
        self.say("Storage Servers:")
        for sid, status in data["servers"].items():
            self.say(f"  {sid}: {status}")
        self.say("File Distribution:")
        for sid, count in data["distribution"].items():
            self.say(f"  {sid}: {count} replica(s)")
        self.say(f"Total files: {data['file_count']}")

    def _cmd_config(self, args):
        cfg = self.proxy.config_info()
        self.say(f"Storage servers: {len(cfg['storage_servers'])} ({', '.join(cfg['storage_servers'])})")
        self.say(f"Maximum clients: {cfg['max_clients']}")
        self.say(f"Cache capacity limit: {cfg['cache_size']} files")
        self.say(f"Operation timeout: {cfg['operation_timeout']} seconds")

    def _cmd_init(self, args):
        self.proxy.init_system()
        self.say("System initialized.")

    def _cmd_cleanup(self, args):
        self.proxy.cleanup_system()
        self.say("System cleaned up.")


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0
