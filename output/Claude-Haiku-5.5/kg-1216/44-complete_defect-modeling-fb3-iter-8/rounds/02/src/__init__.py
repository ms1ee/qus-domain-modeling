"""Beijing Subway fare calculation system.

Package layout:
    errors            - application exception hierarchy
    data_loader       - loads src/subway_data.json
    models            - graph and domain data classes
    pathfinding       - MinPQ, PathfindingConfig, ShortestPath (Dijkstra)
    fare_calculator   - fare rules and travel time estimation
    subway_network    - station/line/connection model built on Graph
    data_manager      - data loading, integrity checks and data updates
    route_planner     - end-to-end route computation
    report_generator  - text / JSON rendering, summaries and file export
    cli               - command-line interface

Run with: python -m src
"""

__all__ = [
    "errors",
    "data_loader",
    "models",
    "pathfinding",
    "fare_calculator",
    "subway_network",
    "data_manager",
    "route_planner",
    "report_generator",
    "cli",
]
