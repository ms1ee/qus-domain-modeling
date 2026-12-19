"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
Commands are read line by line from stdin until 'exit' or end of input.
"""

import os
import re
import sys

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError, UsageError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>      permission: writable | readonly | private | shared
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

WRITE_PATTERN = re.compile(r'^(\S+)\s+"(.*)"$', re.DOTALL)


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

    # ------------------------------------------------------------ loop
    def run(self, stream):
        try:
            while True:
                line = stream.readline()
                if line == "":
                    break
                keep_going = self.execute(line)
                sys.stdout.flush()
                if not keep_going:
                    break
        finally:
            self.shutdown()

    def execute(self, line):
        text = line.strip()
        if not text:
            return True
        parts = text.split(None, 1)
        command = parts[0].lower()
        argument = parts[1] if len(parts) > 1 else ""
        if command in ("exit", "quit"):
            return False
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            handler(argument)
        except UsageError as err:
            print(f"Usage: {err.usage}")
        except FSError as err:
            print(err.message)
        return True

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _split(argument, low, high, usage):
        parts = argument.split()
        if not (low <= len(parts) <= high):
            raise UsageError(usage)
        return parts

    @staticmethod
    def _replicas_text(replicas):
        return ", ".join(f"{sid}={status}" for sid, status in replicas.items())

    # ------------------------------------------------------------ commands
    def cmd_login(self, argument):
        parts = self._split(argument, 2, 2, "login <username> <password>")
        if self.client.session_id:
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return
        self.client.login(parts[0], parts[1])
        print("Login successful.")

    def cmd_logout(self, argument):
        if not self.client.session_id:
            print("Not logged in.")
            return
        self.client.logout()
        print("Logged out.")

    def cmd_create(self, argument):
        parts = self._split(argument, 1, 2, "create <filename> <permission>")
        permission = parts[1] if len(parts) == 2 else "writable"
        self.client.create_file(parts[0], permission)
        print("File created successfully.")

    def cmd_read(self, argument):
        parts = self._split(argument, 1, 1, "read <filename>")
        name = parts[0]
        content = self.client.read_file(name)
        print(f"--- Content of {name} ---")
        print(content)

    def cmd_write(self, argument):
        match = WRITE_PATTERN.match(argument.strip())
        if match:
            name, content = match.group(1), match.group(2)
        else:
            tokens = argument.split(None, 1)
            if not tokens:
                raise UsageError('write <filename> "<content>"')
            name = tokens[0]
            content = tokens[1] if len(tokens) > 1 else ""
        content = content.replace('\\"', '"').replace("\\n", "\n")
        self.client.write_file(name, content)
        print("File written successfully.")

    def cmd_delete(self, argument):
        parts = self._split(argument, 1, 1, "delete <filename>")
        self.client.delete_file(parts[0])
        print("File deleted successfully.")

    def cmd_search(self, argument):
        keyword = argument.strip()
        if not keyword or len(keyword.split()) != 1:
            raise UsageError("search <keyword>")
        result = self.client.search(keyword)
        cached = result["cache"]
        storage = result["storage"]
        if not cached and not storage:
            print("No files found.")
            return
        print(f"Search results for '{keyword}':")
        print(f"  Local cache: {', '.join(cached) if cached else 'none'}")
        for item in storage:
            locations = ", ".join(item["locations"]) or "none"
            print(
                f"  {item['file_name']}  owner={item['owner']}  "
                f"permission={item['permission']}  locations={locations}"
            )

    def cmd_ls(self, argument):
        parts = self._split(argument, 0, 1, "ls [username]")
        owner = parts[0] if parts else None
        files = self.client.list_files(owner)
        print(f"Files of {owner or self.client.username}:")
        if not files:
            print("  No files found.")
            return
        for item in files:
            print(
                f"  {item['file_name']}  owner={item['owner']}  permission={item['permission']}  "
                f"size={item['size']}  replicas: {self._replicas_text(item['replicas'])}"
            )

    def cmd_clear_cache(self, argument):
        self.client.clear_cache()
        print("Cache cleared.")

    def cmd_integrity(self, argument):
        results = self.proxy.integrity_check()
        if not results:
            print("No files to check.")
            return
        inconsistent = 0
        for item in results:
            print(f"{item['file_id']}: {self._replicas_text(item['replicas'])} -> {item['consistency']}")
            if item["consistency"] != "CONSISTENT":
                inconsistent += 1
        print(f"Integrity check finished: {len(results)} file(s) checked, {inconsistent} with inconsistent replicas.")

    def cmd_status(self, argument):
        info = self.proxy.status()
        print("Storage servers:")
        for server in info["storage_servers"]:
            state = "ONLINE" if server["healthy"] else "OFFLINE"
            print(f"  {server['server_id']}: {state}  path={server['path']}  files={server['files_stored']}")
        print(f"Active Sessions: {info['active_sessions']} / {info['max_clients']}")
        print(f"File distribution ({info['total_files']} file(s)):")
        if not info["file_distribution"]:
            print("  No files stored.")
        for file_id, locations in info["file_distribution"].items():
            print(f"  {file_id}: {', '.join(locations) if locations else 'none'}")

    def cmd_config(self, argument):
        cfg = self.proxy.system_config
        print("System configuration:")
        print(f"  Storage server count: {len(cfg['storage_servers'])}")
        print(f"  Maximum clients: {cfg['max_clients']}")
        print(f"  Cache capacity limit: {cfg['cache_size']}")
        print(f"  Operation timeout threshold: {cfg['operation_timeout_seconds']} seconds")

    def cmd_init(self, argument):
        self.proxy.initialize()
        print("System initialized.")

    def cmd_cleanup(self, argument):
        self.proxy.cleanup()
        print("System cleaned up.")

    def cmd_help(self, argument):
        print(HELP_TEXT)


def main():
    shell = Shell()
    shell.run(sys.stdin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
