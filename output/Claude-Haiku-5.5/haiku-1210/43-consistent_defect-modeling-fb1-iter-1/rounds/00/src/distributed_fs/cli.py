"""Command-line interface: reads commands line by line and prints results."""
import shlex
import sys

from distributed_fs.client import Client
from distributed_fs.errors import FSError
from distributed_fs.proxy import Proxy

HELP_TEXT = """Commands:
  login <username> <password>        log in as a user
  logout                             log out and clean up client resources
  create <filename> <permission>     permission: writable | readonly | private
  read <filename>                    read a file (cache first)
  write <filename> "<content>"       write text content to a file
  delete <filename>                  delete a file
  search <keyword>                   search local cache and storage servers
  ls [username]                      list files and their distribution
  clear-cache                        clear the local cache
  integrity                          check replica integrity and recover damaged copies
  status                             show sessions, storage servers, and distribution
  config                             show system configuration
  init                               initialize directory structure and configuration
  cleanup                            delete user data (keeps config/)
  help                               show this help
  exit                               log out and exit"""


class Shell:
    def __init__(self, proxy=None):
        self.proxy = proxy if proxy is not None else Proxy()
        self.client = Client(self.proxy)
        self.running = True
        self.handlers = {
            "login": self._cmd_login,
            "logout": self._cmd_logout,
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
            "help": self._cmd_help,
            "exit": self._cmd_exit,
        }

    def execute(self, line):
        line = line.strip()
        if not line:
            return
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command: unbalanced quotes.")
            return
        command, args = tokens[0].lower(), tokens[1:]
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command: {command}. Type 'help' for a list of commands.")
            return
        try:
            handler(args)
        except FSError as exc:
            print(str(exc))
        except OSError as exc:
            print(f"System error: {exc}")

    def run(self, stream):
        for line in stream:
            self.execute(line)
            if not self.running:
                break
        self.shutdown()

    def shutdown(self):
        if self.client.session_id:
            try:
                self.client.logout()
            except FSError:
                pass

    # ------------------------------------------------------------------
    @staticmethod
    def _usage(text):
        print(f"Usage: {text}")

    def _cmd_login(self, args):
        if len(args) != 2:
            return self._usage("login <username> <password>")
        print(self.client.login(args[0], args[1]))

    def _cmd_logout(self, args):
        print(self.client.logout())

    def _cmd_create(self, args):
        if len(args) != 2:
            return self._usage("create <filename> <permission>")
        print(self.client.create_file(args[0], args[1]))

    def _cmd_read(self, args):
        if len(args) != 1:
            return self._usage("read <filename>")
        content = self.client.read_file(args[0])
        print(f"--- Content of {args[0]} ---")
        print(content)

    def _cmd_write(self, args):
        if len(args) != 2:
            return self._usage('write <filename> "<content>"')
        print(self.client.write_file(args[0], args[1]))

    def _cmd_delete(self, args):
        if len(args) != 1:
            return self._usage("delete <filename>")
        print(self.client.delete_file(args[0]))

    def _cmd_search(self, args):
        if len(args) != 1:
            return self._usage("search <keyword>")
        result = self.client.search(args[0])
        if result["cache"]:
            print("Local cache matches: " + ", ".join(result["cache"]))
        else:
            print("Local cache matches: none")
        if result["storage"]:
            print("Storage matches:")
            for item in result["storage"]:
                locations = ", ".join(item["locations"]) or "none"
                print(f"  {item['name']} (owner={item['owner']}, locations={locations})")
        else:
            print("Storage matches: none")

    def _cmd_ls(self, args):
        if len(args) > 1:
            return self._usage("ls [username]")
        owner = args[0] if args else None
        items = self.client.list_files(owner)
        if not items:
            print("No files found.")
            return
        for item in items:
            distribution = ", ".join(f"{s}:{v}" for s, v in item["distribution"].items())
            print(f"{item['name']}  owner={item['owner']}  permission={item['permission']}  "
                  f"size={item['size']}  replicas: {distribution}")

    def _cmd_clear_cache(self, args):
        print(self.client.clear_cache())

    def _cmd_integrity(self, args):
        for line in self.client.integrity_check():
            print(line)

    def _cmd_status(self, args):
        status = self.proxy.status()
        print(f"Active Sessions: {status['active_sessions']} / {status['max_clients']}")
        print("Storage servers:")
        for server, state in status["servers"].items():
            print(f"  {server}: {state} (files stored: {status['distribution'][server]})")
        print(f"Total files: {status['total_files']}")

    def _cmd_config(self, args):
        config = self.proxy.get_config()
        print(f"Storage servers: {config['storage_servers']}")
        print(f"Max clients: {config['max_clients']}")
        print(f"Cache capacity: {config['cache_size']} files")
        print(f"Operation timeout: {config['operation_timeout']} seconds")

    def _cmd_init(self, args):
        print(self.proxy.init_system())

    def _cmd_cleanup(self, args):
        self.client.clear_cache()
        print(self.proxy.cleanup_system())

    def _cmd_help(self, args):
        print(HELP_TEXT)

    def _cmd_exit(self, args):
        self.running = False
        print("Exiting system.")


def main(stream=None):
    shell = Shell()
    shell.run(stream if stream is not None else sys.stdin)
    return 0
