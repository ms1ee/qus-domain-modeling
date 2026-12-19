"""Command-line entry point: reads commands from stdin line by line.

Run as a script:  python src/distributed_fs/main.py
"""
import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402
from distributed_fs.utils import FileSystemError  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        Log in
  logout                             Log out
  create <filename> <permission>     Create a file (full|writable|readonly|private)
  read <filename>                    Read a file
  write <filename> "<content>"       Write a file
  delete <filename>                  Delete a file
  search <keyword>                   Search local cache and storage servers
  ls                                 List your files and their distribution
  clear-cache                        Clear the local cache
  integrity                          Check and repair replica integrity
  status                             Show clients, servers and file distribution
  config                             Show system configuration
  init                               Initialize system directories
  cleanup                            Delete all user data (keeps config/)
  help                               Show this help
  exit                               Exit the system"""


def _usage(text):
    print(f"Usage: {text}")


def cmd_help(client, proxy, args):
    print(HELP_TEXT)


def cmd_login(client, proxy, args):
    if len(args) != 2:
        _usage("login <username> <password>")
        return
    client.login(args[0], args[1])
    print(f"Login successful. Welcome, {client.username}.")


def cmd_logout(client, proxy, args):
    client.logout()
    print("Logout successful.")


def cmd_create(client, proxy, args):
    if len(args) != 2:
        _usage("create <filename> <permission>")
        return
    client.create_file(args[0], args[1])
    print("File created successfully.")


def cmd_read(client, proxy, args):
    if len(args) != 1:
        _usage("read <filename>")
        return
    print(client.read_file(args[0]))


def cmd_write(client, proxy, args):
    if len(args) < 2:
        _usage('write <filename> "<content>"')
        return
    client.write_file(args[0], " ".join(args[1:]))
    print("File written successfully.")


def cmd_delete(client, proxy, args):
    if len(args) != 1:
        _usage("delete <filename>")
        return
    client.delete_file(args[0])
    print("File deleted successfully.")


def cmd_search(client, proxy, args):
    if not args:
        _usage("search <keyword>")
        return
    result = client.search(" ".join(args))
    print("Local cache matches:")
    if not result["cache"]:
        print("  (none)")
    for name in result["cache"]:
        print(f"  {name}")
    print("Storage matches:")
    if not result["storage"]:
        print("  (none)")
    for item in result["storage"]:
        print(f"  {item['file']}  owner={item['owner']}  permission={item['permission']}"
              f"  servers={','.join(item['servers'])}")


def cmd_ls(client, proxy, args):
    if args:
        _usage("ls")
        return
    rows = client.list_files()
    if not rows:
        print("No files owned by you.")
        return
    print(f"{'FILE':<24}{'PERMISSION':<12}{'SIZE':<8}DISTRIBUTION")
    for row in rows:
        distribution = ", ".join(row["servers"]) or "none"
        if row["unavailable"]:
            distribution += " (unavailable: " + ", ".join(row["unavailable"]) + ")"
        size = row["size"] if row["size"] is not None else "-"
        print(f"{row['file']:<24}{row['permission']:<12}{str(size):<8}{distribution}")


def cmd_clear_cache(client, proxy, args):
    client.clear_cache()
    print("Cache cleared.")


def cmd_integrity(client, proxy, args):
    report = client.integrity()
    if not report:
        print("No files to check.")
        return
    for entry in report:
        print(f"{entry['file']} (owner={entry['owner']}): {entry['status']}")
        for server, status in sorted(entry["replicas"].items()):
            print(f"    {server}: {status}")


def cmd_status(client, proxy, args):
    status = client.status()
    print("Active clients:")
    if not status["active_clients"]:
        print("  (none)")
    for item in status["active_clients"]:
        print(f"  {item['client_id']} user={item['username']} session={item['session_id']}")
    print("Storage servers:")
    for server, info in sorted(status["servers"].items()):
        print(f"  {server}: {info['status']}, {info['files']} replica(s)")
    print("File distribution:")
    if not status["files"]:
        print("  (none)")
    for item in status["files"]:
        print(f"  {item['file']} (owner={item['owner']}) -> {', '.join(item['servers'])}")


def cmd_config(client, proxy, args):
    cfg = client.config()
    print(f"Storage servers: {cfg['storage_server_count']} ({', '.join(cfg['server_list'])})")
    print(f"Maximum clients: {cfg['max_clients']}")
    print(f"Cache capacity limit: {cfg['cache_size']} files")
    print(f"Operation timeout: {cfg['operation_timeout']} seconds")
    print(f"Maximum file size: {cfg['max_file_size_kb']} KB")


def cmd_init(client, proxy, args):
    proxy.initialize()
    print("System initialized.")


def cmd_cleanup(client, proxy, args):
    client.cleanup()
    print("System cleaned up.")


COMMANDS = {
    "help": cmd_help,
    "login": cmd_login,
    "logout": cmd_logout,
    "create": cmd_create,
    "read": cmd_read,
    "write": cmd_write,
    "delete": cmd_delete,
    "search": cmd_search,
    "ls": cmd_ls,
    "clear-cache": cmd_clear_cache,
    "integrity": cmd_integrity,
    "status": cmd_status,
    "config": cmd_config,
    "init": cmd_init,
    "cleanup": cmd_cleanup,
}


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    try:
        while True:
            if interactive:
                sys.stdout.write("dfs> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if line == "":
                break
            line = line.strip()
            if not line:
                continue
            try:
                parts = shlex.split(line)
            except ValueError as exc:
                print(f"Invalid command syntax: {exc}")
                continue
            command, args = parts[0].lower(), parts[1:]
            if command == "exit":
                break
            handler = COMMANDS.get(command)
            if handler is None:
                print(f"Unknown command: {command}. Type 'help' for the command list.")
                continue
            try:
                handler(client, proxy, args)
            except FileSystemError as exc:
                print(exc)
            except OSError as exc:
                print(f"System error: {exc}")
    except KeyboardInterrupt:
        pass
    finally:
        if client.is_logged_in():
            try:
                client.logout()
            except FileSystemError:
                pass
    print("Goodbye.")


if __name__ == "__main__":
    main()
