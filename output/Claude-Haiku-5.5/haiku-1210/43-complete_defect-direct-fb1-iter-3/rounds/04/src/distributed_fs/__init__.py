"""Simplified distributed file system package.

Three-tier simulation: client -> proxy -> storage servers, using only the
Python standard library.
"""

__all__ = ["config", "logger", "locks", "auth", "session", "permissions",
           "storage", "proxy", "client", "cli"]
