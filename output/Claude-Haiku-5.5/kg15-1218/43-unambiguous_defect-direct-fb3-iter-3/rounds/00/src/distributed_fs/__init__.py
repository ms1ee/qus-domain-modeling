"""Simplified distributed file system package.

Modules inside this package import each other using absolute
``distributed_fs.<module>`` paths, so the package works both when
``main.py`` is run as a script and when ``src/`` is on ``sys.path``.
"""
