[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  minpq.MinPQ.__init__()
  minpq.MinPQ._exchange(i, j)
  minpq.MinPQ._less(i, j)
  minpq.MinPQ._sink(k)
  reads DATA_FILE_PATH = os.path.join( os.path.dirname(os.path.abspath(__file__)), "subway_data.json" )
  reads COMPREHENSIVE_TRANSFER_PENALTY_M = 3300.0
  reads HARD_TRANSFER_LIMIT = 10
  reads LEAST_TRANSFER_PENALTY_M = 1_000_000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._run  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath._run  0.48; dijkstra, weight, algorithm, station
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.47; number, shortest, distance, station, path

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  minpq.MinPQ.__init__()
  minpq.MinPQ._exchange(i, j)
  minpq.MinPQ._less(i, j)
  minpq.MinPQ._sink(k)
  reads DATA_FILE_PATH = os.path.join( os.path.dirname(os.path.abspath(__file__)), "subway_data.json" )
  reads COMPREHENSIVE_TRANSFER_PENALTY_M = 3300.0
  reads HARD_TRANSFER_LIMIT = 10
  reads LEAST_TRANSFER_PENALTY_M = 1_000_000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._run  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath._run  0.48; dijkstra, weight, algorithm, station
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.47; number, shortest, distance, station, path

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  minpq.MinPQ.__init__()
  minpq.MinPQ._exchange(i, j)
  minpq.MinPQ._less(i, j)
  minpq.MinPQ._sink(k)
  reads DATA_FILE_PATH = os.path.join( os.path.dirname(os.path.abspath(__file__)), "subway_data.json" )
  reads COMPREHENSIVE_TRANSFER_PENALTY_M = 3300.0
  reads HARD_TRANSFER_LIMIT = 10
  reads LEAST_TRANSFER_PENALTY_M = 1_000_000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._run  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath._run  0.48; dijkstra, weight, algorithm, station
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.47; number, shortest, distance, station, path

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BOUNDARY_FARE_OVERRIDES = { 6000: 3, 12000: 4, 22000: 6, 32000: 6, }
  reads EXTENDED_BASE_FARE = 7
  reads EXTENDED_STEP_M = 20000
  reads EXTENDED_TIER_START_M = 32000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.57; 52, 72, extend, 32, yuan, tier
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.47; ceil, round, fare, distance
  §2.3 b25 "22 kilometers (22000 meters) calculated as 6 yuan (entering 22-32 kilometers tier)"
      <- Sum_money  0.35; 22000, 32, boundary, meter, yuan, tier
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.34; yuan, tier, subway, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.34; extend, 32, boundary, meter, yuan, tier
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.4 b37 "Total travel distance (kept in meters only)"
      <- Sum_money  0.31; travel, meter, distance
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- Sum_money  0.30; 6000, boundary, meter, yuan, tier, fare
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b25 ['22', '22000', '32', '6'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b17 ['0', '3', '5'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b19 ['1', '10', '32', '52', '7', '72', '8'] vs b26 ['32', '32000', '6'] (shared: extend, fare, kilometer, tier, yuan)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path Tiananmen East -> Xidan total distance incorrect. Expected: 2142 meters, Actual: 19499 meters
[Executed code during this test]
  pathfinding.ShortestPath._run()
  data_loader.load_subway_data(path)
  minpq.MinPQ.__init__()
  minpq.MinPQ._exchange(i, j)
  minpq.MinPQ._less(i, j)
  minpq.MinPQ._sink(k)
  reads DATA_FILE_PATH = os.path.join( os.path.dirname(os.path.abspath(__file__)), "subway_data.json" )
  reads COMPREHENSIVE_TRANSFER_PENALTY_M = 3300.0
  reads HARD_TRANSFER_LIMIT = 10
  reads LEAST_TRANSFER_PENALTY_M = 1_000_000.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._run  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- ShortestPath._run  0.48; dijkstra, weight, algorithm, station
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.47; number, shortest, distance, station, path

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.64, §2.5 b52 0.53, §2.2 b11 0.51, §2.6 b61 0.51, §2.2 b14 0.51, §2.5 b50 0.50, §2.2 b6 0.50, §2.2 b10 0.49
