[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._check_distance(distance)
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_BASE_KM = 32
  reads EXTENDED_STEP_KM = 20
  reads FARE_TIERS = [ (6, 3), (12, 4), (22, 5), (32, 6), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.63; fractional, round, ceil, fare, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.58; 22, 12, 32, yuan, tier, fare
  §2.6 b57 "Accuracy check of distance data"
      <- _check_distance  0.31; check, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.28; tier, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.27; base, meter, distance
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.25; fare, distance

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator._check_distance(distance)
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_BASE_KM = 32
  reads EXTENDED_STEP_KM = 20
  reads FARE_TIERS = [ (6, 3), (12, 4), (22, 5), (32, 6), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.63; fractional, round, ceil, fare, distance
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.58; 22, 12, 32, yuan, tier, fare
  §2.6 b57 "Accuracy check of distance data"
      <- _check_distance  0.31; check, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.28; tier, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.27; base, meter, distance
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.25; fare, distance

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b15 0.58, §2.3 b18 0.47, §2.3 b16 0.43, §2.4 b23 0.39, §2.3 b17 0.35, §2.3 b14 0.32, §2.4 b28 0.31, §2.5 b49 0.25
