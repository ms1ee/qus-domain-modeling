[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads EXTENSION_START_M = 32000
  reads EXTENSION_STEP_FARE = 1
  reads EXTENSION_STEP_M = 20000
  reads FARE_TIERS = ((6000, 3), (12000, 4), (22000, 5), (32000, 6))
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.63; fractional, round, ceil, fare, distance
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.36; tier, fare, subway
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- _validate_distance  0.35; number, name
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- _validate_distance  0.27; fare, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.26; tier, yuan, fare, subway
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- _validate_distance  0.25; fare, distance
  §2.4 b30 "Number of transfers required"
      <- _validate_distance  0.20; number

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._validate_distance(distance)
  reads EXTENSION_START_M = 32000
  reads EXTENSION_STEP_FARE = 1
  reads EXTENSION_STEP_M = 20000
  reads FARE_TIERS = ((6000, 3), (12000, 4), (22000, 5), (32000, 6))
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.63; fractional, round, ceil, fare, distance
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.36; tier, fare, subway
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- _validate_distance  0.35; number, name
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- _validate_distance  0.27; fare, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.26; tier, yuan, fare, subway
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- _validate_distance  0.25; fare, distance
  §2.4 b30 "Number of transfers required"
      <- _validate_distance  0.20; number

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b18 0.60, §2.3 b15 0.59, §2.3 b16 0.40, §2.4 b23 0.34, §2.3 b14 0.32, §2.4 b28 0.29, §2.3 b17 0.27, §2.4 b21 0.23
