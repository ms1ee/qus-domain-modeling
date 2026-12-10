[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._check_distance(distance)
  reads BASE_FARE_TABLE = ((6, 3), (12, 4), (22, 5), (32, 6))
  reads EXTENSION_STEP_FARE = 1
  reads EXTENSION_STEP_KM = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.63; fractional, round, ceil, fare, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- BASE_FARE_TABLE  0.48; 22, 12, 32, yuan, fare
  §2.6 b57 "Accuracy check of distance data"
      <- _check_distance  0.31; check, distance
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- Sum_money  0.30; kilometer, meter, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.28; tier, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.27; base, meter, distance
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._check_distance(distance)
  reads BASE_FARE_TABLE = ((6, 3), (12, 4), (22, 5), (32, 6))
  reads EXTENSION_STEP_FARE = 1
  reads EXTENSION_STEP_KM = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.63; fractional, round, ceil, fare, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- BASE_FARE_TABLE  0.48; 22, 12, 32, yuan, fare
  §2.6 b57 "Accuracy check of distance data"
      <- _check_distance  0.31; check, distance
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- Sum_money  0.30; kilometer, meter, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.28; tier, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.27; base, meter, distance
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance

[Failing test] 12.1  test_pathfinding.py::TestPathfinding::test_time_estimation
  message: AssertionError: Estimated time 6.7 minutes should be within reasonable range [2.1, 6.4]
[Executed code during this test]
  fare_calculator.calculate_estimated_time(distance, transfer_count)
  models.Edge.weight()
  data_loader.load_subway_data(path)
  fare_calculator._check_distance(distance)
  min_pq.MinPQ.__init__()
  min_pq.MinPQ._less(i, j)
  reads DATA_FILE_PATH = os.path.join(_THIS_DIR, "subway_data.json")
  reads AVERAGE_SPEED_KMH = 35.0
  reads BOARDING_TIME_MIN = 3.0
  reads TRANSFER_TIME_MIN = 5.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b41 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.84; max, maximum, limit, configur, transfer, line
  §2.5 b42 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- PathfindingConfig  0.66; preference, configur, line
  §2.2 b12 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.62; max, maximum, limit, preference, configur, transfer
  §2.5 b40 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- PathfindingConfig  0.61; least, mode, comprehensive, query, shortest, configur
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- Edge  0.60; number, source, name, subway, station, line
  §2.4 b31 "Estimated travel time"
      <- calculate_estimated_time  0.52; estimat, travel, time
  §2.2 b10 "Provides various path query functions:"
      <- ShortestPath  0.50; query, path
  §2.2 b6 "Implements Dijkstra's algorithm to calculate the shortest path between stations with the following weight factors:"
      <- Edge.weight  0.45; weight, algorithm, shortest, path

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b18 0.60, §2.3 b15 0.59, §2.3 b16 0.40, §2.4 b23 0.34, §2.3 b14 0.32, §2.4 b28 0.29, §2.3 b17 0.27, §2.4 b21 0.23
