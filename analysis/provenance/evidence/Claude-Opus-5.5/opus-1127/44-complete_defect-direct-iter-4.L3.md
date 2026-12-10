[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_BASE_DISTANCE = 32000
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_STEP = 20000
  reads FARE_TIERS = [ (6000, 3), (12000, 4), (22000, 5), (32000, 6), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.35; tier, fare, calcul
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.32; fare, distance, calcul
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.30; fare, distance, calcul
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.30; ceil, fare, distance, calcul
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.29; base, meter, distance, calcul
  §2.5 b49 "Fare calculation exception handling"
      <- Sum_money  0.28; error, fare, calcul
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.25; tier, yuan, fare, calcul

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  reads EXTENDED_BASE_DISTANCE = 32000
  reads EXTENDED_BASE_FARE = 6
  reads EXTENDED_STEP = 20000
  reads FARE_TIERS = [ (6000, 3), (12000, 4), (22000, 5), (32000, 6), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- Sum_money  0.35; tier, fare, calcul
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.32; fare, distance, calcul
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.30; fare, distance, calcul
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.30; ceil, fare, distance, calcul
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.29; base, meter, distance, calcul
  §2.5 b49 "Fare calculation exception handling"
      <- Sum_money  0.28; error, fare, calcul
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- Sum_money  0.25; tier, yuan, fare, calcul

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b15 0.58, §2.3 b18 0.47, §2.3 b16 0.43, §2.4 b23 0.39, §2.3 b17 0.35, §2.3 b14 0.32, §2.4 b28 0.31, §2.5 b49 0.25
