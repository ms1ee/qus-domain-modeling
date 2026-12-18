"""Simplified distributed file system (client - proxy - storage servers).

Standard library only. Modules import each other through the absolute
package name ``distributed_fs.<module>``, so both ``python src/distributed_fs/main.py``
and ``import distributed_fs.<module>`` (with ``src/`` on ``sys.path``) work.
"""
