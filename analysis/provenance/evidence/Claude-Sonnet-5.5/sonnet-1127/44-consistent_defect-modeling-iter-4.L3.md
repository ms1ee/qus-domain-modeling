[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._run()
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_SHORTEST = "shortest_distance"
  reads TRANSFER_PENALTY = { MODE_SHORTEST: 0, MODE_LEAST_TRANSFER: 1000000, MODE_COMPREHENSIVE: 1500, }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- TRANSFER_PENALTY  0.44; least, mode, comprehensive, shortest, transfer
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- Graph  0.40; number, shortest, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- Graph  0.39; weight, shortest, station, path
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.37; load, file, json, subway, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.35; graph, direct, connection, weight
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._run  0.34; max, transfer, line
  §2.4 b28 "Implement path visualization based on route information and generate the following content:"
      <- ShortestPath  0.32; route, path

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._run()
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_SHORTEST = "shortest_distance"
  reads TRANSFER_PENALTY = { MODE_SHORTEST: 0, MODE_LEAST_TRANSFER: 1000000, MODE_COMPREHENSIVE: 1500, }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- TRANSFER_PENALTY  0.44; least, mode, comprehensive, shortest, transfer
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- Graph  0.40; number, shortest, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- Graph  0.39; weight, shortest, station, path
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.37; load, file, json, subway, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.35; graph, direct, connection, weight
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._run  0.34; max, transfer, line
  §2.4 b28 "Implement path visualization based on route information and generate the following content:"
      <- ShortestPath  0.32; route, path

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._run()
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_SHORTEST = "shortest_distance"
  reads TRANSFER_PENALTY = { MODE_SHORTEST: 0, MODE_LEAST_TRANSFER: 1000000, MODE_COMPREHENSIVE: 1500, }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- TRANSFER_PENALTY  0.44; least, mode, comprehensive, shortest, transfer
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- Graph  0.40; number, shortest, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- Graph  0.39; weight, shortest, station, path
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.37; load, file, json, subway, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.35; graph, direct, connection, weight
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._run  0.34; max, transfer, line
  §2.4 b28 "Implement path visualization based on route information and generate the following content:"
      <- ShortestPath  0.32; route, path

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.47; ceil, round, fare, distance
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.23; 6000, meter, yuan, fare, distance
  §2.4 b32 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.22; yuan, fare
  §2.3 b24 "12 kilometers (12000 meters) calculated as 4 yuan (entering 12-22 kilometers tier)"
      <- Sum_money  0.21; 12000, meter, yuan, fare, distance
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.21; 22000, meter, yuan, fare, distance
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.21; 32000, meter, yuan, fare, distance
[Possible conflict] b23 ['12', '3', '6', '6000'] vs b24 ['12', '12000', '22', '4'] (shared: accord, accurate, boundary, calculat, case)
[Possible conflict] b23 ['12', '3', '6', '6000'] vs b25 ['22', '22000', '32', '6'] (shared: accord, accurate, boundary, calculat, case)
[Possible conflict] b23 ['12', '3', '6', '6000'] vs b26 ['32', '32000', '6'] (shared: accord, accurate, boundary, calculat, case)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.47; ceil, round, fare, distance
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.23; 6000, meter, yuan, fare, distance
  §2.4 b32 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.22; yuan, fare
  §2.3 b24 "12 kilometers (12000 meters) calculated as 4 yuan (entering 12-22 kilometers tier)"
      <- Sum_money  0.21; 12000, meter, yuan, fare, distance
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.21; 22000, meter, yuan, fare, distance
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.21; 32000, meter, yuan, fare, distance
[Possible conflict] b23 ['12', '3', '6', '6000'] vs b24 ['12', '12000', '22', '4'] (shared: accord, accurate, boundary, calculat, case)
[Possible conflict] b23 ['12', '3', '6', '6000'] vs b25 ['22', '22000', '32', '6'] (shared: accord, accurate, boundary, calculat, case)
[Possible conflict] b23 ['12', '3', '6', '6000'] vs b26 ['32', '32000', '6'] (shared: accord, accurate, boundary, calculat, case)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
[Executed code during this test]
  data_loader.load_subway_data(path)
  pathfinding.ShortestPath._run()
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_SHORTEST = "shortest_distance"
  reads TRANSFER_PENALTY = { MODE_SHORTEST: 0, MODE_LEAST_TRANSFER: 1000000, MODE_COMPREHENSIVE: 1500, }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- TRANSFER_PENALTY  0.44; least, mode, comprehensive, shortest, transfer
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- Graph  0.40; number, shortest, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- Graph  0.39; weight, shortest, station, path
  §2.2 b5 "Integrates Beijing Subway network data (loaded from `subway_data.json` file, including station names, connectivity, distances, etc.)"
      <- load_subway_data  0.37; load, file, json, subway, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.37; file, json, subway
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.35; graph, direct, connection, weight
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- ShortestPath._run  0.34; max, transfer, line
  §2.4 b28 "Implement path visualization based on route information and generate the following content:"
      <- ShortestPath  0.32; route, path

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.45, §2.5 b50 0.43, §2.2 b11 0.41, §2.1 b2 0.40, §2.2 b6 0.40, §2.1 b3 0.36, §2.2 b5 0.35, §2.6 b60 0.35
