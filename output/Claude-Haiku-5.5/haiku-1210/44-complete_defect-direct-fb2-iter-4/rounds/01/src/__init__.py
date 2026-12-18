"""Beijing Subway fare calculation system.

Package layout:
    data_loader     - loads src/subway_data.json
    models          - Edge, Graph and network construction
    pathfinding     - MinPQ, PathfindingConfig, ShortestPath (Dijkstra)
    fare_calculator - distance based fare and travel time estimation
    data_manager    - data integrity checks and data update helpers
    query_service   - orchestrates a single query and builds result dicts
    report          - console text / JSON rendering and file export
    cli             - command line interface (python -m src)
"""
