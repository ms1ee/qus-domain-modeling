"""Simplified distributed file system (client - proxy - storage servers).

All modules use only the Python 3.10 standard library. Modules import each
other through the absolute package name ``distributed_fs.<module>``, so the
package works both when ``main.py`` is run as a script and when ``src/`` is on
``sys.path``.
"""
