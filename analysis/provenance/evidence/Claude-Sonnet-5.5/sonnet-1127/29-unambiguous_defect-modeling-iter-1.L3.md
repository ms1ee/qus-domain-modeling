[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (300 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._record(event, order_id)
  reads _globals = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider  0.62; case, special, path
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider  0.43; record, delivery, order
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.41; assign, statu, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.37; assign, special, case, state, statu, order
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Rider.__init__  0.36; coordinate, order
  §2.5 b41 "Status monitoring features:"
      <- Rider  0.34; statu
  §2.2 b15 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.32; delivery, state, order, rider
[Possible conflict] b14 ['0', '1', '2'] vs b18 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._record(event, order_id)
  reads _globals = {}
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider  0.62; case, special, path
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider  0.43; record, delivery, order
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.41; assign, statu, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.37; assign, special, case, state, statu, order
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Rider.__init__  0.36; coordinate, order
  §2.5 b41 "Status monitoring features:"
      <- Rider  0.34; statu
  §2.2 b15 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.32; delivery, state, order, rider
[Possible conflict] b14 ['0', '1', '2'] vs b18 ['0', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.__init__(rider_id)
  rider.Rider._record(event, order_id)
  reads _globals = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.68; completion, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.63; complet, deliver, idle, state, order
  §2.4 b37 "Special case handling:"
      <- Rider  0.62; case, special, path
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.55; record, completion, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider.move  0.51; pick, idle, time, state, order
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.41; assign, statu, order, rider
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.41; deliver, pick, state
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.44, §2.2 b14 0.37, §2.2 b18 0.36, §2.5 b44 0.35, §2.5 b41 0.34, §2.3 b32 0.34, §2.2 b15 0.33, §2.2 b16 0.33
