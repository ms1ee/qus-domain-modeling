[Failing test] 2.3  test_pathfinding.py::TestPathfinding::test_shortest_path; test_pathfinding.py::TestPathfinding::test_least_transfer_mode; test_pathfinding.py::TestPathfinding::test_comprehensive_mode
  message: AssertionError: Path should start from Tiananmen East
  message: AssertionError: Should be able to find valid path
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._step_cost(edge, transfer_here)
  data_loader.load_subway_data(path)
  min_pq.MinPQ.__init__()
  min_pq.MinPQ.del_min()
  min_pq.MinPQ.insert(key, item)
  min_pq.MinPQ.is_empty()
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads PREFERENCE_PENALTY_METERS = 200.0
  reads TRANSFER_LEXICO_WEIGHT = 1e9
  reads TRANSFER_PENALTY_METERS = 3333.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._step_cost  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- ShortestPath  0.45; mapp, distance

[Failing test] 2.4  test_pathfinding.py::TestPathfinding::test_path_preferences; test_pathfinding.py::TestPathfinding::test_max_transfers_limit; test_pathfinding.py::TestPathfinding::test_line_preference
  message: AssertionError: With max_transfers=1, should be able to find a path
  message: AssertionError: After setting preferred line, should be able to find path
[Executed code during this test]
  pathfinding.ShortestPath._step_cost(edge, transfer_here)
  data_loader.load_subway_data(path)
  min_pq.MinPQ.__init__()
  min_pq.MinPQ.del_min()
  min_pq.MinPQ.insert(key, item)
  min_pq.MinPQ.is_empty()
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads PREFERENCE_PENALTY_METERS = 200.0
  reads TRANSFER_LEXICO_WEIGHT = 1e9
  reads TRANSFER_PENALTY_METERS = 3333.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._step_cost  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- ShortestPath  0.45; mapp, distance

[Failing test] 5.2  test_pathfinding.py::TestPathfinding::test_complex_transfer_handling
  message: AssertionError: Should be able to find valid path
[Executed code during this test]
  pathfinding.ShortestPath._step_cost(edge, transfer_here)
  data_loader.load_subway_data(path)
  min_pq.MinPQ.__init__()
  min_pq.MinPQ.del_min()
  min_pq.MinPQ.insert(key, item)
  min_pq.MinPQ.is_empty()
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads PREFERENCE_PENALTY_METERS = 200.0
  reads TRANSFER_LEXICO_WEIGHT = 1e9
  reads TRANSFER_PENALTY_METERS = 3333.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._step_cost  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- ShortestPath  0.45; mapp, distance

[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 32km boundary: distance 32000 meters fare should be 7 yuan, actually calculated as 6 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BASIC_FARE_TIERS = ((6000, 3), (12000, 4), (22000, 5), (32000, 6))
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_STEP_METERS = 20000
  reads EXTENDED_THRESHOLD_METERS = 32000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.67; fractional, round, ceil, fare, distance
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.57; basic, yuan, tier, subway, fare
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.29; base, calculate, meter, distance
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.26; extend, yuan, tier, subway, fare
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- BASIC_FARE_TIERS  0.26; 6000, meter, yuan, tier, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.24; extend, meter, yuan, tier, fare, distance
[Possible conflict] b17 ['0', '3', '5'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b17 ['0', '3', '5'] vs b23 ['12', '3', '6', '6000'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b17 ['0', '3', '5'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads BASIC_FARE_TIERS = ((6000, 3), (12000, 4), (22000, 5), (32000, 6))
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_STEP_METERS = 20000
  reads EXTENDED_THRESHOLD_METERS = 32000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.67; fractional, round, ceil, fare, distance
  §2.3 b17 "Basic Tier: 0-5 kilometers (3 yuan)"
      <- Sum_money  0.57; basic, yuan, tier, subway, fare
  §2.3 b16 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.33; tier, subway, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.29; base, calculate, meter, distance
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b19 "Extended Tier: Over 32 kilometers (1 yuan per additional 10 kilometers, e.g., 32-52 kilometers: 7 yuan, 52-72 kilometers: 8 yuan)"
      <- Sum_money  0.26; extend, yuan, tier, subway, fare
  §2.3 b23 "6 kilometers (6000 meters) calculated as 3 yuan (entering 6-12 kilometers tier)"
      <- BASIC_FARE_TIERS  0.26; 6000, meter, yuan, tier, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.24; extend, meter, yuan, tier, fare, distance
[Possible conflict] b17 ['0', '3', '5'] vs b19 ['1', '10', '32', '52', '7', '72', '8'] (shared: algorithm, beij, fare, kilometer, recogniz)
[Possible conflict] b17 ['0', '3', '5'] vs b23 ['12', '3', '6', '6000'] (shared: fare, kilometer, tier, yuan)
[Possible conflict] b17 ['0', '3', '5'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 9.1  test_pathfinding.py::TestPathfinding::test_shortest_path
  message: AssertionError: Path should start from Tiananmen East
[Executed code during this test]
  pathfinding.ShortestPath._step_cost(edge, transfer_here)
  data_loader.load_subway_data(path)
  min_pq.MinPQ.__init__()
  min_pq.MinPQ.del_min()
  min_pq.MinPQ.insert(key, item)
  min_pq.MinPQ.is_empty()
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads PREFERENCE_PENALTY_METERS = 200.0
  reads TRANSFER_LEXICO_WEIGHT = 1e9
  reads TRANSFER_PENALTY_METERS = 3333.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b51 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.83; max, maximum, limit, configur, transfer, line
  §2.6 b61 "Station data: station names, numbers, and lines"
      <- Edge  0.58; source, number, name, subway, station, line
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- ShortestPath  0.53; number, shortest, query, distance, station, path
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.53; query, path
  §2.5 b52 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._step_cost  0.52; preference, line
  §2.2 b14 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.5 b50 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- VALID_MODES  0.48; least, mode, comprehensive, shortest, transfer, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- ShortestPath  0.45; mapp, distance

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b51 0.64, §2.5 b52 0.53, §2.2 b11 0.51, §2.6 b61 0.51, §2.2 b14 0.51, §2.5 b50 0.50, §2.2 b6 0.50, §2.2 b10 0.49
