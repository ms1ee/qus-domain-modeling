"""Simplified distributed file system package.

Modules import each other through the absolute ``distributed_fs.<module>``
path, so the package works both when ``main.py`` is run as a script and when
``distributed_fs`` is imported with ``src/`` on ``sys.path``.
"""
