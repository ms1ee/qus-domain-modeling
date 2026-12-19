"""Command line entry point.

Run as a script from the task root:
    python src/distributed_fs/main.py
"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>         Log in to the system
  logout                              Log out of the current session
  create <filename> <permission>      Create a file (writable, readonly, private, shared)
  read <filename>                     Read a file
  write <filename> "<content>"        Write content to a file
  delete <filename>                   Delete a file
  search <keyword>                    Search files by name keyword
  ls [username]                       List files of a user
  clear-cache                         Clear the local cache
  integrity                           Check data integrity of all files
  status                              Show system status
  config                              Show system configuration
  init                                Initialize system directories
  cleanup                             Delete all user data (configuration is kept)
  help                                Show this help
  exit                                Log out (if needed) and exit"""


def require_args(args, minimum, usage):
    if len(args) < minimum:
        raise FSError(f"Usage: {usage}")


def format_status(status):
    lines = [f"Active Sessions: {status['active_sessions']} / {status['max_clients']}"]
    lines.append("Storage Servers:")
    for sid, state in status["servers"].items():
        lines.append(f"  {sid}: {state}")
    lines.append("File Distribution:")
    for sid, count in status["distribution"].items():
        lines.append(f"  {sid}: {count} file(s)")
    lines.append(f"Total files: {status['file_count']}")
    return "\n".join(lines)


def format_config(config):
    return "\n".join([
        f"Storage servers: {config['storage_server_count']}",
        f"Maximum clients: {config['max_clients']}",
        f"Cache capacity limit: {config['cache_size']} file(s)",
        f"Operation timeout threshold: {config['operation_timeout']} seconds",
    ])


def format_files(files, title):
    if not files:
        return "No files found."
    lines = [title]
    for entry in files:
        distribution = ", ".join(f"{sid}={state}" for sid, state in sorted(entry["distribution"].items()))
        lines.append(
            f"  {entry['file_name']}  owner={entry['owner']}  permission={entry['permission']}"
            f"  size={entry['size']}  distribution: {distribution}"
        )
    return "\n".join(lines)


def format_search(results):
    if not results:
        return "No matching files found."
    lines = ["Search results:"]
    for entry in results:
        locations = ", ".join(entry["locations"]) if entry["locations"] else "none"
        owner = entry["owner"] or "-"
        permission = entry["permission"] or "-"
        lines.append(f"  {entry['file_name']}  owner={owner}  permission={permission}  locations={locations}")
    return "\n".join(lines)


def format_integrity(report):
    if not report:
        return "No files to check."
    lines = [f"Integrity check completed: {len(report)} file(s) checked."]
    for entry in report:
        lines.append(f"  {entry['identifier']}: {entry['result']}")
        if entry["states"]:
            states = ", ".join(f"{sid}={state}" for sid, state in sorted(entry["states"].items()))
            lines.append(f"    replicas: {states}")
    return "\n".join(lines)


def execute(client, proxy, tokens):
    command = tokens[0].lower()
    args = tokens[1:]

    if command == "login":
        require_args(args, 2, "login <username> <password>")
        return client.login(args[0], args[1])
    if command == "logout":
        return client.logout()
    if command == "create":
        require_args(args, 2, "create <filename> <permission>")
        return client.create_file(args[0], args[1])
    if command == "read":
        require_args(args, 1, "read <filename>")
        content = client.read_file(args[0])
        return f"--- Content of {args[0]} ---\n{content}"
    if command == "write":
        require_args(args, 2, 'write <filename> "<content>"')
        content = " ".join(args[1:])
        return client.write_file(args[0], content)
    if command == "delete":
        require_args(args, 1, "delete <filename>")
        return client.delete_file(args[0])
    if command == "search":
        require_args(args, 1, "search <keyword>")
        return format_search(client.search_files(args[0]))
    if command == "ls":
        owner = args[0] if args else None
        files = client.list_files(owner)
        return format_files(files, f"Files of {owner or client.username}:")
    if command == "clear-cache":
        return client.clear_cache()
    if command == "integrity":
        return format_integrity(client.integrity_check())
    if command == "status":
        return format_status(proxy.status())
    if command == "config":
        return format_config(proxy.config_info())
    if command == "init":
        return proxy.init_system()
    if command == "cleanup":
        message = proxy.cleanup_system()
        client.clear_cache()
        return message
    if command == "help":
        return HELP_TEXT
    raise FSError(f"Unknown command: {command}. Type 'help' for a list of commands.")


def main():
    proxy = Proxy()
    client = Client(proxy)
    print("Distributed file system started. Type 'help' for a list of commands.")
    while True:
        sys.stdout.write("dfs> ")
        sys.stdout.flush()
        line = sys.stdin.readline()
        if line == "":
            print()
            break
        line = line.strip()
        if not line:
            continue
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            print(f"Invalid command syntax: {exc}")
            continue
        if tokens[0].lower() == "exit":
            break
        try:
            output = execute(client, proxy, tokens)
            if output:
                print(output)
        except FSError as exc:
            print(str(exc))
        except Exception as exc:  # keep the shell running on unexpected errors
            print(f"Error: {exc}")

    if client.is_logged_in():
        try:
            client.logout()
        except Exception:
            pass
    print("Goodbye.")


if __name__ == "__main__":
    main()
