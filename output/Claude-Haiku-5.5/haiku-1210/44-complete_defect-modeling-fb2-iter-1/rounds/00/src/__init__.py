"""Beijing Subway fare calculation system package.

Modules:
    data_loader     - reads and writes the subway_data.json dataset
    models          - Edge and Graph (weighted undirected graph)
    pathfinding     - MinPQ priority queue, PathfindingConfig and Dijkstra-based ShortestPath
    fare_calculator - distance based fare (Sum_money) and travel time estimation
    network         - SubwayNetwork: station/line/connection management and data updates
    data_check      - data integrity checks (coverage, connections, distances, connectivity)
    query_service   - combines network, path search and fare calculation into a query result
    report          - console text and JSON report rendering
    cli             - command-line interface with continuous query loop
    main            - program entry point
"""
