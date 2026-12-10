[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499.0 meters
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._edge_cost(edge, is_transfer)
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads LINE_PREFERENCE_PENALTY_M = 300.0
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._edge_cost  0.66; preference, configur, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.65; graph, direction, direct, usable, connection, weight
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath._edge_cost  0.52; least, mode, comprehensive, shortest, configur, transfer
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath._run  0.48; dijkstra, weight, algorithm, station

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  pathfinding.ShortestPath._edge_cost(edge, is_transfer)
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads LINE_PREFERENCE_PENALTY_M = 300.0
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._edge_cost  0.66; preference, configur, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.65; graph, direction, direct, usable, connection, weight
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath._edge_cost  0.52; least, mode, comprehensive, shortest, configur, transfer
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath._run  0.48; dijkstra, weight, algorithm, station

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._edge_cost(edge, is_transfer)
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads LINE_PREFERENCE_PENALTY_M = 300.0
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._edge_cost  0.66; preference, configur, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.65; graph, direction, direct, usable, connection, weight
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath._edge_cost  0.52; least, mode, comprehensive, shortest, configur, transfer
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath._run  0.48; dijkstra, weight, algorithm, station

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BASIC_FARE_YUAN = 3
  reads BASIC_LIMIT_M = 6000
  reads EXTENDED_BASE_FARE_YUAN = 7
  reads EXTENDED_STEP_M = 20000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.67; fractional, round, ceil, fare, distance
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.52; basic, yuan, tier, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.44; 52, extend, 32, yuan, tier, fare
  §2.4 b39 "Number of transfers required"
      <- Sum_money  0.38; requir, number
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- Sum_money  0.33; progressive, yuan, tier, fare
  §2.4 b37 "Total travel distance (kept in meters only)"
      <- Sum_money  0.31; travel, meter, distance
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.31; extend, 32, meter, yuan, tier, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.29; base, calculate, meter, distance
[Possible conflict] b17 ['0', '3', '5'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b17 ['0', '3', '5'] vs b18 ['12', '22', '35', '4', '5', '6'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b17 ['0', '3', '5'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499.0 meters
[Executed code during this test]
  pathfinding.ShortestPath._edge_cost(edge, is_transfer)
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads LINE_PREFERENCE_PENALTY_M = 300.0
  reads MODE_COMPREHENSIVE = "comprehensive"
  reads MODE_LEAST_TRANSFER = "least_transfer"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._edge_cost  0.66; preference, configur, line
  §2.1 b2 "Implement subway network modeling based on graph theory, establishing a weighted directed graph data structure (each connection usable only in its listed direction)."
      <- Graph  0.65; graph, direction, direct, usable, connection, weight
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath._edge_cost  0.52; least, mode, comprehensive, shortest, configur, transfer
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath._run  0.48; dijkstra, weight, algorithm, station

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.60, §2.2 b11 0.51, §2.5 b52 0.51, §2.6 b61 0.50, §2.2 b14 0.48, §2.2 b6 0.47, §2.5 b50 0.47, §2.3 b21 0.46
