"""Command-line entry point. Run as: python src/distributed_fs/main.py"""

import os
import shlex
import sys
import time

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_SCRIPT_DIR)
if _SCRIPT_DIR in sys.path:
    sys.path.remove(_SCRIPT_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>        log in as a configured user
  logout                             log out the current user
  create <filename> <permission>     permission: full | writable | readonly | private
  read <filename>                    read a file (local cache first)
  write <filename> "<content>"       overwrite a file's text content
  delete <filename>                  delete a file
  search <keyword>                   search cache and storage servers by file name
  ls [username]                      list a user's files and their distribution
  clear-cache                        clear the local cache
  integrity                          verify and repair replicas of all files
  status                             show active clients, servers and file distribution
  config                             show system configuration
  init                               create the directory structure
  cleanup                            delete user data (config is preserved)
  help                               show this help
  exit                               exit the program"""


def cmd_login(proxy, client, args):
    if len(args) != 2:
        print("Usage: login <username> <password>")
        return
    username, password = args
    if client.is_logged_in():
        print(f"Logging out {client.username} before logging in as {username}.")
        client.logout()
    client.login(username, password)
    print(f"Login successful. Welcome, {username}!")


def cmd_logout(proxy, client, args):
    if not client.is_logged_in():
        print("Not logged in.")
        return
    print(client.logout())


def cmd_create(proxy, client, args):
    if len(args) not in (1, 2):
        print("Usage: create <filename> <permission>")
        return
    permission = args[1] if len(args) == 2 else "private"
    print(client.create_file(args[0], permission))


def cmd_read(proxy, client, args):
    if len(args) != 1:
        print("Usage: read <filename>")
        return
    content = client.read_file(args[0])
    print(f"--- {args[0]} (source: {client.last_read_source}) ---")
    print(content)
    print("--- end of file ---")


def cmd_write(proxy, client, args):
    if len(args) < 2:
        print('Usage: write <filename> "<content>"')
        return
    content = " ".join(args[1:])
    print(client.write_file(args[0], content))


def cmd_delete(proxy, client, args):
    if len(args) != 1:
        print("Usage: delete <filename>")
        return
    print(client.delete_file(args[0]))


def cmd_search(proxy, client, args):
    if len(args) != 1:
        print("Usage: search <keyword>")
        return
    results = client.search(args[0])
    if not results:
        print("No matching files found.")
        return
    for row in results:
        locations = ", ".join(row["locations"]) or "-"
        print(f"{row['file_name']}  owner={row['owner']}  permission={row['permission']}  locations={locations}")


def cmd_ls(proxy, client, args):
    if len(args) > 1:
        print("Usage: ls [username]")
        return
    owner = args[0] if args else None
    rows = client.list_files(owner)
    if not rows:
        print("No files found.")
        return
    for row in rows:
        distribution = ", ".join(f"{server}={state}" for server, state in row["distribution"].items())
        print(f"{row['file_name']:<24} owner={row['owner']}  permission={row['permission']}  "
              f"size={row['size']}B  replicas: {distribution}")


def cmd_clear_cache(proxy, client, args):
    client.clear_cache()
    print("Cache cleared.")


def cmd_integrity(proxy, client, args):
    results = client.integrity()
    if not results:
        print("No files to check.")
        return
    for row in results:
        replicas = ", ".join(f"{server}={state}" for server, state in row["replicas"].items())
        print(f"{row['file_name']} (owner={row['owner']}): {row['status']} [{replicas}]")


def cmd_status(proxy, client, args):
    info = client.status()
    print("Active clients:")
    if not info["active_clients"]:
        print("  none")
    for row in info["active_clients"]:
        since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(row["login_time"]))
        print(f"  {row['client_id']}  user={row['username']}  pid={row['pid']}  since={since}")
    print("Storage servers:")
    for server, info_server in info["servers"].items():
        state = "healthy" if info_server["healthy"] else "unavailable"
        print(f"  {server}: {state}, {info_server['files']} replica file(s)")
    print("File distribution:")
    if not info["files"]:
        print("  no files")
    for file_id, meta in info["files"].items():
        locations = ", ".join(meta["replicas"]) or "none"
        print(f"  {meta['file_name']} (owner={meta['owner']}): {locations}")


def cmd_config(proxy, client, args):
    cfg = client.config()
    print(f"Storage server count: {cfg['storage_server_count']} ({', '.join(cfg['storage_servers'])})")
    print(f"Maximum clients: {cfg['max_clients']}")
    print(f"Cache capacity limit: {cfg['cache_size']} file(s) per client")
    print(f"Operation timeout: {cfg['operation_timeout']} second(s)")
    print(f"Maximum file size: {cfg['max_file_size']} bytes")


def cmd_init(proxy, client, args):
    print(proxy.init_system())


def cmd_cleanup(proxy, client, args):
    print(proxy.cleanup_system())
    client.clear_cache()


def cmd_help(proxy, client, args):
    print(HELP_TEXT)


COMMANDS = {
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
    "help": cmd_help,
}


def run(stream=None):
    stream = stream if stream is not None else sys.stdin
    proxy = Proxy()
    client = Client(proxy)
    print("Distributed file system ready. Type 'help' for a list of commands.")
    try:
        for raw_line in stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                tokens = shlex.split(line)
            except ValueError:
                print("Invalid command syntax.")
                continue
            command = tokens[0].lower()
            args = tokens[1:]
            if command == "exit":
                break
            handler = COMMANDS.get(command)
            if handler is None:
                print(f"Unknown command: {command}. Type 'help' for usage.")
                continue
            try:
                handler(proxy, client, args)
            except FSError as error:
                print(error)
            except OSError as error:
                print(f"System error: {error}")
    finally:
        client.close()
    print("Goodbye.")


def main():
    run()


if __name__ == "__main__":
    main()
