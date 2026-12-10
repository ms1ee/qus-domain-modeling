[Failing test] 6.1  test_fare.py::TestFare::test_fare_boundary_conditions
  message: AssertionError: 6km boundary: distance 6000 meters fare should be 4 yuan, actually calculated as 3 yuan
[Executed code during this test]
  fare_calculator.FareCalculator.calculate(distance)
  fare_calculator._validate_number(value, name)
  fare_calculator.distance_to_km_ceiling(distance)
  fare_calculator.Sum_money(distance)
  reads _DEFAULT_CALCULATOR = FareCalculator()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- FareCalculator  0.72; conversion, calculat, fare, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- FareCalculator  0.57; conversion, calculat, fare, distance
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- FareCalculator.calculate  0.45; ceil, round, fare, distance
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- FareCalculator.calculate  0.44; tier, structure, fare
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- _validate_number  0.35; number, name
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- distance_to_km_ceiling  0.34; convert, meter, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- FareCalculator.calculate  0.28; tier, yuan, structure, fare

[Failing test] 6.2  test_fare.py::TestFare::test_extended_fare_rules
  message: AssertionError: 52km boundary: distance 52000 meters fare should be 8 yuan, actually calculated as 7 yuan
[Executed code during this test]
  fare_calculator.FareCalculator.calculate(distance)
  fare_calculator._validate_number(value, name)
  fare_calculator.distance_to_km_ceiling(distance)
  fare_calculator.Sum_money(distance)
  reads _DEFAULT_CALCULATOR = FareCalculator()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b16 "Provides accurate fare conversion based on the calculated distance:"
      <- FareCalculator  0.72; conversion, calculat, fare, distance
  §2.3 b17 "Distance-to-fare mapping conversion"
      <- FareCalculator  0.57; conversion, calculat, fare, distance
  §2.3 b18 "Support for ceiling rounding support for fractional distances"
      <- FareCalculator.calculate  0.45; ceil, round, fare, distance
  §2.3 b14 "Implements a fare calculation algorithm based on Beijing Subway fare structure, recognizing the following fare tiers:"
      <- FareCalculator.calculate  0.44; tier, structure, fare
  §2.6 b51 "Station data: station names, numbers, and lines"
      <- _validate_number  0.35; number, name
  §2.4 b28 "Total travel distance (converted from meters to kilometers)"
      <- distance_to_km_ceiling  0.34; convert, meter, distance
  §2.4 b23 "Computed fare result (formatted as "Fare: X yuan")"
      <- Sum_money  0.29; yuan, fare
  §2.3 b15 "Progressive Tier: 6-12 kilometers (4 yuan), 12-22 kilometers (5 yuan), 22-32 kilometers (6 yuan)"
      <- FareCalculator.calculate  0.28; tier, yuan, structure, fare

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.3 b15 0.57, §2.3 b18 0.52, §2.3 b16 0.42, §2.3 b17 0.41, §2.4 b28 0.36, §2.3 b14 0.30, §2.4 b23 0.30, §2.4 b21 0.23
