[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path should start from Tiananmen East
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._key(penalized_distance, transfers)
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
  reads PREFERENCE_PENALTY_M = 1000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PathfindingConfig  0.66; preference, configur, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.62; max, maximum, limit, preference, configur, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath._key  0.54; least, mode, comprehensive, shortest, query, transfer
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.53; source, file, json, subway
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  pathfinding.ShortestPath._key(penalized_distance, transfers)
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
  reads PREFERENCE_PENALTY_M = 1000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PathfindingConfig  0.66; preference, configur, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.62; max, maximum, limit, preference, configur, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath._key  0.54; least, mode, comprehensive, shortest, query, transfer
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.53; source, file, json, subway
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._key(penalized_distance, transfers)
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
  reads PREFERENCE_PENALTY_M = 1000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PathfindingConfig  0.66; preference, configur, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.62; max, maximum, limit, preference, configur, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath._key  0.54; least, mode, comprehensive, shortest, query, transfer
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.53; source, file, json, subway
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_FARE_START = 7
  reads EXTENDED_STEP_METERS = 20000
  reads FARE_TIER_LIMITS = (6000, 12000, 22000, 32000)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.81; fractional, round, ceil, distanc, fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.46; 52, extend, 32, yuan, tier, subway
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.34; yuan, tier, subway, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.33; extend, 32, next, meter, yuan, tier
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.26; 32, next, meter, yuan, tier, fare
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b26 ['32', '32000', '6'] (shared: extend, fare, kilometer, tier, yuan)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b25 ['22', '22000', '32', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_FARE_START = 7
  reads EXTENDED_STEP_METERS = 20000
  reads FARE_TIER_LIMITS = (6000, 12000, 22000, 32000)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.81; fractional, round, ceil, distanc, fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.46; 52, extend, 32, yuan, tier, subway
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.34; yuan, tier, subway, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.33; extend, 32, next, meter, yuan, tier
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.26; 32, next, meter, yuan, tier, fare
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b26 ['32', '32000', '6'] (shared: extend, fare, kilometer, tier, yuan)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b25 ['22', '22000', '32', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path should start from Tiananmen East
[Executed code during this test]
  pathfinding.ShortestPath._key(penalized_distance, transfers)
  data_loader.load_subway_data(path)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.weight()
  models.Graph.__init__()
  models.Graph.add_edge(edge)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads MODE_LEAST_TRANSFER = "least_transfer"
  reads MODE_SHORTEST_DISTANCE = "shortest_distance"
  reads PREFERENCE_PENALTY_M = 1000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PathfindingConfig  0.66; preference, configur, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.62; max, maximum, limit, preference, configur, transfer
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- ShortestPath._key  0.54; least, mode, comprehensive, shortest, query, transfer
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.6 b60 "Supports comprehensive management of Beijing Subway network data, with data source from `subway_data.json` file, including:"
      <- load_subway_data  0.53; source, file, json, subway
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.64, §2.5 b52 0.53, §2.2 b11 0.51, §2.6 b61 0.51, §2.2 b14 0.51, §2.5 b50 0.50, §2.2 b6 0.50, §2.2 b10 0.49
