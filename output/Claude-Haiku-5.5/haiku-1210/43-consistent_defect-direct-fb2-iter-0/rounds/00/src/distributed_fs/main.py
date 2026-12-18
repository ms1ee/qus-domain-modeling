"""Command-line entry point: reads commands from stdin line by line.

Run as: python src/distributed_fs/main.py
"""

import os
import shlex
import sys

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.proxy import Proxy, ProxyError  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in (user1/password123, user2/password234, user3/password345)
  logout                             Log out and clean up local resources
  create <filename> <permission>     Create a file (writable, readonly, private, or shared)
  read <filename>                    Read a file
  write <filename> "<content>"       Write content to a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls [username]                      List files and their distribution status
  clear-cache                        Clear the local cache
  integrity                          Check replica integrity of all files
  status                             Show active sessions and storage server status
  config                             Show system configuration
  init                               Initialize the directory structure
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


class Shell:
    def __init__(self, proxy, client):
        self.proxy = proxy
        self.client = client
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
            for raw in stream:
                line = raw.strip()
                if not line:
                    continue
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def shutdown(self):
        if self.client.is_logged_in():
            try:
                self.client.logout()
            except ProxyError:
                pass
        self.client.cleanup_resources()

    def execute(self, line):
        """Run one command. Returns False when the shell should exit."""
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            return True
        if not tokens:
            return True
        command = tokens[0].lower()
        args = tokens[1:]
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for usage.")
            return True
        try:
            result = handler(args)
        except ProxyError as exc:
            print(exc)
            return True
        except OSError as exc:
            print(f"Error: {exc}")
            return True
        return result is not False

    def _usage(self, text):
        print(f"Usage: {text}")

    def _require_login(self):
        if not self.client.is_logged_in():
            raise ProxyError("Please login first.")

    # ------------------------------------------------------------------
    def cmd_login(self, args):
        if len(args) != 2:
            self._usage("login <username> <password>")
            return True
        if self.client.is_logged_in():
            print(f"Already logged in as {self.client.username}. Please logout first.")
            return True
        self.client.login(args[0], args[1])
        print("Login successful.")
        return True

    def cmd_logout(self, args):
        if not self.client.is_logged_in():
            print("Not logged in.")
            return True
        self.client.logout()
        print("Logged out.")
        return True

    def cmd_create(self, args):
        if len(args) != 2:
            self._usage("create <filename> <permission>")
            return True
        self._require_login()
        self.client.create_file(args[0], args[1])
        print("File created successfully.")
        return True

    def cmd_read(self, args):
        if len(args) != 1:
            self._usage("read <filename>")
            return True
        self._require_login()
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)
        return True

    def cmd_write(self, args):
        if len(args) < 2:
            self._usage('write <filename> "<content>"')
            return True
        self._require_login()
        content = " ".join(args[1:]).replace("\\n", "\n")
        self.client.write_file(args[0], content)
        print("File written successfully.")
        return True

    def cmd_delete(self, args):
        if len(args) != 1:
            self._usage("delete <filename>")
            return True
        self._require_login()
        self.client.delete_file(args[0])
        print("File deleted successfully.")
        return True

    def cmd_search(self, args):
        if len(args) != 1:
            self._usage("search <keyword>")
            return True
        self._require_login()
        result = self.client.search_files(args[0])
        local = result["local_cache"]
        storage = result["storage"]
        if not local and not storage:
            print("No matching files found.")
            return True
        if local:
            print("Local cache matches:")
            for name in local:
                print(f"  - {name}")
        if storage:
            print("Storage matches:")
            for item in storage:
                locations = ", ".join(item["locations"]) or "none"
                print(f"  - {item['file']} (owner: {item['owner']}) locations: {locations}")
        return True

    def cmd_ls(self, args):
        if len(args) > 1:
            self._usage("ls [username]")
            return True
        self._require_login()
        owner = args[0] if args else self.client.username
        files = self.client.list_files(owner)
        if not files:
            print(f"No files found for {owner}.")
            return True
        print(f"Files of {owner}:")
        for item in files:
            locations = ", ".join(item["locations"]) or "none"
            print(f"  {item['name']:<20} permission={item['permission']} "
                  f"size={item['size']}B replicas=[{locations}] status={item['status']}")
        return True

    def cmd_clear_cache(self, args):
        self.client.clear_cache()
        print("Cache cleared.")
        return True

    def cmd_integrity(self, args):
        self._require_login()
        results = self.client.integrity_check()
        if not results:
            print("No files to check.")
            return True
        consistent = 0
        for item in results:
            if item["consistent"]:
                consistent += 1
            states = ", ".join(f"{s}={state}" for s, state in item["states"].items())
            print(f"{item['file']}: {item['status']} ({states})")
        print(f"Checked {len(results)} file(s): {consistent} consistent, "
              f"{len(results) - consistent} not fully consistent.")
        return True

    def cmd_status(self, args):
        status = self.proxy.status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage Servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state} (files: {status['file_counts'].get(server, 0)})")
        print(f"Files stored: {status['files']}")
        return True

    def cmd_config(self, args):
        config = self.proxy.system_config
        print(f"Storage servers: {len(config['storage_servers'])} "
              f"({', '.join(config['storage_servers'])})")
        print(f"Maximum clients: {config['max_clients']}")
        print(f"Cache capacity limit: {config['cache_size']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")
        return True

    def cmd_init(self, args):
        print(self.proxy.init_system())
        return True

    def cmd_cleanup(self, args):
        print(self.proxy.cleanup_system())
        return True

    def cmd_help(self, args):
        print(HELP_TEXT)
        return True

    def cmd_exit(self, args):
        print("Goodbye.")
        return False


def main():
    proxy = Proxy()
    client = Client(proxy)
    print("Distributed file system ready. Type 'help' for commands.")
    Shell(proxy, client).run(sys.stdin)


if __name__ == "__main__":
    main()
