[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_BASE_KM = 32
  reads EXTENDED_STEP_KM = 20
  reads FARE_TABLE = [(6, 3), (12, 4), (22, 5), (32, 6)]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.27; ceil, fare, distance
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- FARE_TABLE  0.25; 12, 22, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- _validate_distance  0.23; number, distance
  §2.4 b32 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.22; yuan, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.20; extend, meter, yuan, fare, distance
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_BASE_KM = 32
  reads EXTENDED_STEP_KM = 20
  reads FARE_TABLE = [(6, 3), (12, 4), (22, 5), (32, 6)]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b20 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.28; fare, distance
  §2.3 b27 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.27; ceil, fare, distance
  §2.3 b18 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-35 kilometers (6 yuan)"
      <- FARE_TABLE  0.25; 12, 22, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.25; base, meter, distance
  §2.3 b21 "Distance-to-fare mapping conversion"
      <- Sum_money  0.24; fare, distance
  §2.2 b11 "Shortest-Distance Path: Minimizing the number of stations passed"
      <- _validate_distance  0.23; number, distance
  §2.4 b32 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.22; yuan, fare
  §2.3 b26 "32 kilometers (32000 meters) calculated as 6 yuan (entering extended tier over 32 kilometers)"
      <- Sum_money  0.20; extend, meter, yuan, fare, distance
[Possible conflict] b18 ['12', '22', '35', '4', '5', '6'] vs b26 ['32', '32000', '6'] (shared: fare, kilometer, tier, yuan)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b10 0.40, §2.5 b50 0.40, §2.2 b11 0.38, §2.6 b61 0.38, §2.2 b6 0.37, §2.2 b7 0.37, §2.5 b51 0.36, §2.5 b47 0.32
