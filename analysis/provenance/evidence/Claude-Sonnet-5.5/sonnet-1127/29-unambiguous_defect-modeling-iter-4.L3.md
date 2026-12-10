[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
  reads INITIAL_FUNDS = 10000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider  0.62; case, special, path
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider  0.43; record, delivery, order
  §2.5 b41 "Status monitoring features:"
      <- Rider  0.34; statu
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.32; delivery, state, order, rider
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- Rider  0.32; path, grid
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.30; counter, parameter, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.30; special, case, state, statu, order, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
  reads INITIAL_FUNDS = 10000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider  0.62; case, special, path
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider  0.43; record, delivery, order
  §2.5 b41 "Status monitoring features:"
      <- Rider  0.34; statu
  §2.2 b15 "Rider state transition logic:"
      <- Rider.__init__  0.32; state, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.32; delivery, state, order, rider
  §2.4 b33 "Grid-based pathfinding algorithm:"
      <- Rider  0.32; path, grid
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.30; counter, parameter, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.30; special, case, state, statu, order, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.to_center(v)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.__init__(rider_id)
  reads _global_dict = {}
  reads _counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.94; completion, handl, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.72; record, delivery, completion, time, order
  §2.4 b37 "Special case handling:"
      <- Rider  0.62; case, special, path
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.56; transition, state
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.56; complet, transition, deliver, state, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.56; taken, distance, start, time, restaurant, customer
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_center  0.51; 100, cell, grid
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.49; deliver, transition, pick, state
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b37 0.44, §2.2 b14 0.37, §2.2 b18 0.36, §2.5 b44 0.35, §2.5 b41 0.34, §2.3 b32 0.34, §2.2 b15 0.33, §2.2 b16 0.33
