[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator.rounded_distance_km(distance)
  fare_calculator._validate_distance(distance)
  reads EXTENSION_BASE_KM = 32.0
  reads EXTENSION_INCREMENT_KM = 20
  reads EXTENSION_STEP_YUAN = 1
  reads FARE_RULES = ( FareRule(0.0, 6.0, 3), FareRule(6.0, 12.0, 4), FareRule(12.0, 22.0, 5), FareRule(22.0, 32.0, 6), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.45; ceil, round, fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.32; base, meter, calculate, distance
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- rounded_distance_km  0.30; kilometer, meter, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.25; fare, distance
  §2.4 b21 "Total distance summary (displayed in both meters and kilometers, using meters for short distances and kilometers for long distances)"
      <- rounded_distance_km  0.24; kilometer, meter, distance
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- _validate_distance  0.21; number

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.Sum_money(distance)
  fare_calculator.rounded_distance_km(distance)
  fare_calculator._validate_distance(distance)
  reads EXTENSION_BASE_KM = 32.0
  reads EXTENSION_INCREMENT_KM = 20
  reads EXTENSION_STEP_YUAN = 1
  reads FARE_RULES = ( FareRule(0.0, 6.0, 3), FareRule(6.0, 12.0, 4), FareRule(12.0, 22.0, 5), FareRule(22.0, 32.0, 6), )
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- Sum_money  0.45; ceil, round, fare, distance
  §2.2 b7 "Base Weight: Actual inter-station distance (unit: meters)"
      <- Sum_money  0.32; base, meter, calculate, distance
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- rounded_distance_km  0.30; kilometer, meter, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- Sum_money  0.27; fare, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- Sum_money  0.25; fare, distance
  §2.4 b21 "Total distance summary (displayed in both meters and kilometers, using meters for short distances and kilometers for long distances)"
      <- rounded_distance_km  0.24; kilometer, meter, distance
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- _validate_distance  0.21; number

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b18 0.56, §2.3 b15 0.55, §2.3 b16 0.43, §2.3 b14 0.39, §2.4 b28 0.37, §2.4 b23 0.32, §2.5 b49 0.29, §2.4 b21 0.29
