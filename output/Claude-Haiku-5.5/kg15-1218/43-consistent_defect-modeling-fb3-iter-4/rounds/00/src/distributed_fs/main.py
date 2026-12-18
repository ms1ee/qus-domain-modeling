"""Command-line entry point.

Run as: python src/distributed_fs/main.py
Commands are read line by line from stdin until "exit" or end of input.
"""
import os
import re
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from distributed_fs.client import Client  # noqa: E402
from distributed_fs.errors import FSError  # noqa: E402
from distributed_fs.proxy import Proxy  # noqa: E402

WRITE_PATTERN = re.compile(r'^\S+\s+(\S+)\s+"(.*)"$', re.DOTALL)

HELP_TEXT = """Commands:
  login <username> <password>
  logout
  create <filename> <permission>      permission: writable | readonly | private
  read <filename>
  write <filename> "<content>"
  delete <filename>
  search <keyword>
  ls
  clear-cache
  integrity
  status
  config
  init
  cleanup
  help
  exit"""


def parse_write(text):
    match = WRITE_PATTERN.match(text)
    if match:
        return match.group(1), match.group(2)
    parts = text.split(None, 2)
    if len(parts) < 3:
        return None
    content = parts[2]
    if len(content) >= 2 and content[0] == '"' and content[-1] == '"':
        content = content[1:-1]
    return parts[1], content


def print_lines(lines, empty_message=""):
    if not lines:
        if empty_message:
            print(empty_message)
        return
    for line in lines:
        print(line)


def execute(line, proxy, client):
    """Run one command. Returns False when the session should end."""
    text = line.strip()
    if not text:
        return True
    parts = text.split()
    command = parts[0].lower()
    args = parts[1:]
    try:
        if command == "exit":
            return False
        elif command == "help":
            print(HELP_TEXT)
        elif command == "login":
            if len(args) != 2:
                print("Usage: login <username> <password>")
            else:
                client.login(args[0], args[1])
                print("Login successful.")
        elif command == "logout":
            print(client.logout())
        elif command == "create":
            if len(args) != 2:
                print("Usage: create <filename> <permission>")
            else:
                print(client.create_file(args[0], args[1]))
        elif command == "read":
            if len(args) != 1:
                print("Usage: read <filename>")
            else:
                content = client.read_file(args[0])
                print(f"--- Content of {args[0]} ---")
                print(content)
        elif command == "write":
            parsed = parse_write(text)
            if parsed is None:
                print('Usage: write <filename> "<content>"')
            else:
                print(client.write_file(parsed[0], parsed[1]))
        elif command == "delete":
            if len(args) != 1:
                print("Usage: delete <filename>")
            else:
                print(client.delete_file(args[0]))
        elif command == "search":
            if len(args) != 1:
                print("Usage: search <keyword>")
            else:
                print_lines(client.search(args[0]), "No matching files found.")
        elif command == "ls":
            print_lines(client.list_files(), "No files found.")
        elif command == "clear-cache":
            print(client.clear_cache())
        elif command == "integrity":
            print_lines(proxy.integrity_check(), "No files to check.")
        elif command == "status":
            print_lines(proxy.status())
        elif command == "config":
            print_lines(proxy.config_info())
        elif command == "init":
            print(proxy.init_system())
        elif command == "cleanup":
            print(proxy.cleanup_system())
            client.reset_local()
        else:
            print(f"Unknown command: {command}")
    except FSError as exc:
        print(str(exc))
    except OSError as exc:
        print(f"System error: {exc}")
    return True


def main():
    proxy = Proxy()
    client = Client(proxy)
    try:
        for raw_line in sys.stdin:
            if not execute(raw_line, proxy, client):
                break
    except KeyboardInterrupt:
        pass
    finally:
        if client.session_id is not None:
            try:
                client.logout()
            except (FSError, OSError):
                client.reset_local()
    return 0


if __name__ == "__main__":
    sys.exit(main())
