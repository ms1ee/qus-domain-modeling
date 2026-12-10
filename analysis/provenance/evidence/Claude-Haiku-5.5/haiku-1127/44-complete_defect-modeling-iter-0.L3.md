[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.rounded_up_distance_km(distance)
  fare_calculator._fare_for_km(km)
  fare_calculator._validate_distance(distance)
  fare_calculator.Sum_money(distance)
  reads FARE_RULES = ( FareRule(0, 6, 3), FareRule(6, 12, 4), FareRule(12, 22, 5), FareRule(22, 32, 6), FareRule(32, None, 6, 20), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- rounded_up_distance_km  0.46; convert, kilometer, meter, distance
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- rounded_up_distance_km  0.40; ceil, round, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- FARE_RULES  0.38; 12, 32, 22, fare
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- _fare_for_km  0.35; tier, fare, calcul
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- _validate_distance  0.32; fare, distance, calcul
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- _validate_distance  0.30; fare, distance, calcul
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- _fare_for_km  0.29; yuan, fare
  §2.5 b49 "Fare calculation exception handling"
      <- _validate_distance  0.28; error, fare, calcul

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.rounded_up_distance_km(distance)
  fare_calculator._fare_for_km(km)
  fare_calculator._validate_distance(distance)
  fare_calculator.Sum_money(distance)
  reads FARE_RULES = ( FareRule(0, 6, 3), FareRule(6, 12, 4), FareRule(12, 22, 5), FareRule(22, 32, 6), FareRule(32, None, 6, 20), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- rounded_up_distance_km  0.46; convert, kilometer, meter, distance
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- rounded_up_distance_km  0.40; ceil, round, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- FARE_RULES  0.38; 12, 32, 22, fare
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- _fare_for_km  0.35; tier, fare, calcul
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- _validate_distance  0.32; fare, distance, calcul
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- _validate_distance  0.30; fare, distance, calcul
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- _fare_for_km  0.29; yuan, fare
  §2.5 b49 "Fare calculation exception handling"
      <- _validate_distance  0.28; error, fare, calcul

[Failing test] 12.1  test_pathfinding.py::TestPathfinding::test_time_estimation
  message: AssertionError: Estimated time 6.672 minutes should be within reasonable range [2.1, 6.4]
[Executed code during this test]
  pathfinding.ShortestPath._edge_weight(edge)
  fare_calculator.calculate_estimated_time(distance, transfer_count)
  data_loader.load_subway_data(path)
  fare_calculator._validate_distance(distance)
  models.Edge.__init__(source, dest, distance, line)
  models.Edge.other(vertex)
  reads DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")
  reads AVERAGE_SPEED_KMH = 35.0
  reads BOARDING_TIME_MIN = 3.0
  reads TRANSFER_TIME_MIN = 5.0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b41 "`--max_transfers`: Set maximum transfer limit"
      <- PathfindingConfig  0.84; max, maximum, limit, configur, transfer, line
  §2.5 b40 "`--mode`: Specify path query mode, supporting `shortest_distance` (shortest distance), `least_transfer` (minimum transfers), `comprehensive` (comprehensive optimal)"
      <- PathfindingConfig  0.61; least, mode, comprehensive, query, shortest, configur
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- Edge  0.60; number, source, name, subway, station, line
  §2.5 b42 "`--line_preference`: Set line preference (e.g., "Line 1")"
      <- ShortestPath._edge_weight  0.53; preference, line
  §2.4 b31 "Estimated travel time"
      <- calculate_estimated_time  0.52; estimat, travel, time
  §2.2 b12 "Supports configuration of maximum transfer limits and line preference settings (configurable via command-line arguments `--max_transfers` and `--line_preference`)"
      <- PathfindingConfig  0.51; max, maximum, limit, configur, transfer, path
  §2.2 b10 "Provides various path query functions:"
      <- PathfindingConfig  0.50; query, path
  §2.2 b11 "Shortest-Distance Path: Minimizing total travel distance"
      <- calculate_estimated_time  0.46; travel, total, distance, calcul

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b18 0.56, §2.3 b15 0.55, §2.3 b16 0.43, §2.3 b14 0.39, §2.4 b28 0.37, §2.4 b23 0.32, §2.5 b49 0.29, §2.4 b21 0.29
