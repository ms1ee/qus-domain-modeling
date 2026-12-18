"""Beijing Subway fare calculation system.

Package layout:
    data_loader      - loading the subway_data.json dataset
    data_manager     - in-memory update operations (add line, modify station, update distance)
    data_checker     - data integrity checks (triggered by --check_data)
    models           - Edge, Graph, Route and PathSummary data structures
    network          - builds the weighted graph and resolves station names
    pathfinding      - MinPQ, PathfindingConfig and the Dijkstra-based ShortestPath
    fare_calculator  - fare tiers (Sum_money) and estimated travel time
    report           - route assembly, summaries, and console/JSON report export
    cli              - command-line interface and continuous query loop

Run from the project root with:  python -m src
"""
