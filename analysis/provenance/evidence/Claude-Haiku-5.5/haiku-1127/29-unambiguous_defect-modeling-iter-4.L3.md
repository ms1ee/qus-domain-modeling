[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  order_model.Order.to_dict()
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  order_model.Order.assign_to(rider_id)
  order_model.Order.complete(tick)
  rider.Rider.__init__(rider_id)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.69; taken, distance, start, assign, time, restaurant
  §2.3 b29 "Order completion handling:"
      <- Order.to_dict  0.68; completion, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, attribut, current, speed, coordinat
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.65; transition, pick, deliver, restaurant, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.43, §2.2 b13 0.43, §2.2 b19 0.43, §2.2 b14 0.42, §2.2 b16 0.42, §2.2 b17 0.39, §2.5 b42 0.39
