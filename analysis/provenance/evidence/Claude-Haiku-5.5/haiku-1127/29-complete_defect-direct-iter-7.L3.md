[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  rider.Rider.recover()
  order_model.Order.complete(tick)
  rider.Rider._resolve_arrivals()
  order_model.Order.to_dict()
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_tick)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.recover  0.77; pick, assign, idle, state, order, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.73; record, completion, delivery, time, order
  §2.3 b24 "Order completion handling:"
      <- Order.complete  0.70; completion, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider._resolve_arrivals  0.69; transition, delivery, deliver, idle, state, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.to_dict  0.65; taken, distance, start, detail, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.recover  0.62; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.recover()
  order_model.Order.complete(tick)
  rider.Rider._resolve_arrivals()
  order_model.Order.to_dict()
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_tick)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.recover  0.77; pick, assign, idle, state, order, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.73; record, completion, delivery, time, order
  §2.3 b24 "Order completion handling:"
      <- Order.complete  0.70; completion, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider._resolve_arrivals  0.69; transition, delivery, deliver, idle, state, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.to_dict  0.65; taken, distance, start, detail, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.recover  0.62; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.recover()
  order_model.Order.complete(tick)
  rider.Rider._resolve_arrivals()
  order_model.Order.to_dict()
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_tick)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.recover  0.77; pick, assign, idle, state, order, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.73; record, completion, delivery, time, order
  §2.3 b24 "Order completion handling:"
      <- Order.complete  0.70; completion, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider._resolve_arrivals  0.69; transition, delivery, deliver, idle, state, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.to_dict  0.65; taken, distance, start, detail, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.recover  0.62; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.recover()
  order_model.Order.complete(tick)
  rider.Rider._resolve_arrivals()
  order_model.Order.to_dict()
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_tick)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.recover  0.77; pick, assign, idle, state, order, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.73; record, completion, delivery, time, order
  §2.3 b24 "Order completion handling:"
      <- Order.complete  0.70; completion, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider._resolve_arrivals  0.69; transition, delivery, deliver, idle, state, order
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.69; identifier, position, unique, speed, attribut, current
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.to_dict  0.65; taken, distance, start, detail, time, restaurant
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.recover  0.62; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.54, §2.2 b11 0.50, §2.4 b30 0.50, §2.2 b16 0.49, §2.2 b15 0.47, §2.2 b12 0.46, §2.2 b17 0.44, §2.2 b13 0.43
