[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._search()
  models.Edge.weight()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads LEXICOGRAPHIC_TRANSFER_WEIGHT = 1e12
  reads PREFERRED_LINE_PENALTY_M = 500.0
  reads TRANSFER_PENALTY_M = 2000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.76; max, maximum, limit, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath  0.66; preference, configur, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath  0.65; least, mode, optimal, comprehensive, shortest, configur
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.54; max, maximum, limit, preference, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.53; source, number, name, station, line
  §2.6 b68 "Provides data update mechanisms:"
      <- ShortestPath._search  0.49; update
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.47; number, shortest, distance, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- Edge.weight  0.45; weight, shortest, algorithm, path

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  pathfinding.ShortestPath._search()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  models.Graph.add_node(node)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads LEXICOGRAPHIC_TRANSFER_WEIGHT = 1e12
  reads PREFERRED_LINE_PENALTY_M = 500.0
  reads TRANSFER_PENALTY_M = 2000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.76; max, maximum, limit, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath  0.66; preference, configur, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath  0.65; least, mode, optimal, comprehensive, shortest, configur
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.54; max, maximum, limit, preference, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.53; source, number, name, station, line
  §2.6 b68 "Provides data update mechanisms:"
      <- ShortestPath._search  0.49; update
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.47; number, shortest, distance, station, path
  §2.1 b4 "Implement special processing for transfer stations, supporting path computation at multi-line interchange points."
      <- ShortestPath  0.44; interchange, comput, transfer, station, path, line

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._search()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  models.Graph.add_node(node)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads LEXICOGRAPHIC_TRANSFER_WEIGHT = 1e12
  reads PREFERRED_LINE_PENALTY_M = 500.0
  reads TRANSFER_PENALTY_M = 2000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.76; max, maximum, limit, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath  0.66; preference, configur, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath  0.65; least, mode, optimal, comprehensive, shortest, configur
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.54; max, maximum, limit, preference, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.53; source, number, name, station, line
  §2.6 b68 "Provides data update mechanisms:"
      <- ShortestPath._search  0.49; update
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.47; number, shortest, distance, station, path
  §2.1 b4 "Implement special processing for transfer stations, supporting path computation at multi-line interchange points."
      <- ShortestPath  0.44; interchange, comput, transfer, station, path, line

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BASIC_FARE_LIMIT_M = 6000
  reads EXTENDED_STEP_M = 20000
  reads FOURTH_FARE_LIMIT_M = 32000
  reads SECOND_FARE_LIMIT_M = 12000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- BASIC_FARE_LIMIT_M  0.52; basic, yuan, tier, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.50; 52, 72, extend, 32, yuan, fare
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.49; round, ceil, fare, distance, calcul
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.41; 32000, extend, 32, rule, next, meter
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.34; 22000, 32, rule, next, meter, yuan
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.33; fare, distance, calcul
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- THIRD_FARE_LIMIT_M  0.30; 22, yuan, tier, fare
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.29; 6000, rule, next, meter, yuan, fare
[Possible conflict] b17 ['0', '3', '5'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b17 ['0', '3', '5'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b17 ['0', '3', '5'] vs b25 ['22', '22000', '32', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BASIC_FARE_LIMIT_M = 6000
  reads EXTENDED_STEP_M = 20000
  reads FOURTH_FARE_LIMIT_M = 32000
  reads SECOND_FARE_LIMIT_M = 12000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- BASIC_FARE_LIMIT_M  0.52; basic, yuan, tier, fare
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.50; 52, 72, extend, 32, yuan, fare
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.49; round, ceil, fare, distance, calcul
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.41; 32000, extend, 32, rule, next, meter
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.34; 22000, 32, rule, next, meter, yuan
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.33; fare, distance, calcul
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- THIRD_FARE_LIMIT_M  0.30; 22, yuan, tier, fare
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.29; 6000, rule, next, meter, yuan, fare
[Possible conflict] b17 ['0', '3', '5'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b17 ['0', '3', '5'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b17 ['0', '3', '5'] vs b25 ['22', '22000', '32', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
[Executed code during this test]
  pathfinding.ShortestPath._search()
  models.Edge.weight()
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads LEXICOGRAPHIC_TRANSFER_WEIGHT = 1e12
  reads PREFERRED_LINE_PENALTY_M = 500.0
  reads TRANSFER_PENALTY_M = 2000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.76; max, maximum, limit, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath  0.66; preference, configur, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath  0.65; least, mode, optimal, comprehensive, shortest, configur
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.54; max, maximum, limit, preference, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.53; source, number, name, station, line
  §2.6 b68 "Provides data update mechanisms:"
      <- ShortestPath._search  0.49; update
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.47; number, shortest, distance, station, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- Edge.weight  0.45; weight, shortest, algorithm, path

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.60, §2.2 b11 0.51, §2.5 b52 0.51, §2.6 b61 0.50, §2.2 b14 0.48, §2.2 b6 0.47, §2.5 b50 0.47, §2.3 b21 0.46
