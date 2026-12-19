"""Command-line entry point.

Run as a script from the task root:  python src/distributed_fs/main.py
"""

import os
import shlex
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.config import cleanup_system, init_system  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>     permission: full | writable | readonly | private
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


def _need(args, count, usage):
    if len(args) < count:
        raise FSError(f"Usage: {usage}")


def _format_listing(files):
    if not files:
        return "No files found."
    lines = [f"{'FILE':<24}{'OWNER':<12}{'PERMISSION':<12}{'SIZE':<8}DISTRIBUTION"]
    for item in files:
        replicas = ", ".join(item["replicas"]) or "none"
        lines.append(
            f"{item['file_name']:<24}{item['owner']:<12}{item['permission']:<12}"
            f"{item['size']:<8}{item['distribution']} [{replicas}]"
        )
    return "\n".join(lines)


def _format_search(result):
    lines = []
    if result["cache"]:
        lines.append("Local cache matches: " + ", ".join(result["cache"]))
    else:
        lines.append("Local cache matches: none")
    if result["servers"]:
        lines.append("Storage server matches:")
        for file_id, servers in result["servers"].items():
            lines.append(f"  {file_id}: {', '.join(servers)}")
    else:
        lines.append("Storage server matches: none")
    return "\n".join(lines)


def _format_status(status):
    lines = ["Active clients:"]
    if not status["active_clients"]:
        lines.append("  none")
    for item in status["active_clients"]:
        lines.append(f"  {item['client_id']} user={item['username']} login_time={item['login_time']}")
    lines.append(f"Maximum clients: {status['max_clients']}")
    lines.append("Storage servers:")
    for name, state in status["storage_servers"].items():
        lines.append(f"  {name}: {state}")
    lines.append("File distribution:")
    if not status["file_distribution"]:
        lines.append("  none")
    for file_id, servers in status["file_distribution"].items():
        lines.append(f"  {file_id}: {', '.join(servers) or 'none'}")
    return "\n".join(lines)


def _format_integrity(results):
    if not results:
        return "No files to check."
    lines = []
    for item in results:
        replicas = ", ".join(f"{s}={state}" for s, state in item["replicas"].items())
        lines.append(f"{item['file_id']}: {item['status']} | {replicas}")
    return "\n".join(lines)


def _format_config(config):
    servers = ", ".join(config["storage_servers"])
    return "\n".join(
        [
            f"Storage server count: {config['storage_server_count']} ({servers})",
            f"Maximum clients: {config['max_clients']}",
            f"Cache capacity limit: {config['cache_size']} files",
            f"Operation timeout threshold: {config['operation_timeout']} seconds",
            f"Maximum file size: {config['max_file_size']} bytes",
        ]
    )


def execute(tokens, client):
    """Run one parsed command and return the text to print (or None)."""
    command = tokens[0].lower()
    args = tokens[1:]

    if command == "login":
        _need(args, 2, "login <username> <password>")
        return client.login(args[0], args[1])
    if command == "logout":
        return client.logout()
    if command == "create":
        _need(args, 2, "create <filename> <permission>")
        return client.create_file(args[0], args[1])
    if command == "read":
        _need(args, 1, "read <filename>")
        return client.read_file(args[0])
    if command == "write":
        _need(args, 2, 'write <filename> "<content>"')
        return client.write_file(args[0], " ".join(args[1:]))
    if command == "delete":
        _need(args, 1, "delete <filename>")
        return client.delete_file(args[0])
    if command == "search":
        _need(args, 1, "search <keyword>")
        return _format_search(client.search(args[0]))
    if command == "ls":
        return _format_listing(client.list_files(args[0] if args else None))
    if command == "clear-cache":
        return client.clear_cache()
    if command == "integrity":
        return _format_integrity(client.integrity())
    if command == "status":
        return _format_status(client.status())
    if command == "config":
        return _format_config(client.config())
    if command == "init":
        init_system()
        return "System initialized."
    if command == "cleanup":
        cleanup_system()
        client.reset_local_state()
        return "System cleaned up."
    if command == "help":
        return HELP_TEXT
    raise FSError("Unknown command. Type 'help' for usage.")


def main():
    proxy = Proxy()
    client = Client(proxy)
    interactive = sys.stdin.isatty()
    if interactive:
        print("Distributed file system started. Type 'help' for commands.")

    while True:
        if interactive:
            sys.stdout.write("> ")
            sys.stdout.flush()
        line = sys.stdin.readline()
        if line == "":
            break
        line = line.strip()
        if not line:
            continue
        try:
            tokens = shlex.split(line)
        except ValueError:
            print("Invalid command syntax.")
            continue
        if not tokens:
            continue
        if tokens[0].lower() == "exit":
            print("Goodbye.")
            break
        try:
            output = execute(tokens, client)
        except FSError as exc:
            output = exc.message
        except OSError as exc:
            output = f"Error: {exc}"
        if output:
            print(output)

    if client.session_id:
        try:
            client.logout()
        except FSError:
            pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
