[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _state = {}
  reads INITIAL_FUNDS = 300
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.62; horizontal, vertical, special, case, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.2 b13 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.25; target, case, special, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.25; counter, rider
  §2.1 b8 "Trigger condition: When system funds are ≥ 300, a new rider is automatically created"
      <- INITIAL_FUNDS  0.24; 300, fund
[Possible conflict] b3 ['0'] vs b8 ['300'] (shared: automatically, initializ, resource)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _state = {}
  reads INITIAL_FUNDS = 300
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.62; horizontal, vertical, special, case, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.2 b13 "Rider state transition logic:"
      <- init_system  0.32; state, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.25; target, case, special, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.25; special, case, state, order, rider
  §2.1 b3 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.25; counter, rider
  §2.1 b8 "Trigger condition: When system funds are ≥ 300, a new rider is automatically created"
      <- INITIAL_FUNDS  0.24; 300, fund
[Possible conflict] b3 ['0'] vs b8 ['300'] (shared: automatically, initializ, resource)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.PathPlanner.distance(a, b)
  path_planner.PathPlanner.step(pos, target, speed)
  reads _state = {}
  reads GRID = 100
  reads SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.move  0.68; vertical, horizontal, special, case, handl
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.55; transition, state
  §2.3 b24 "Order completion handling:"
      <- Rider.move  0.44; handl, order
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.43; record, time, handl, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.37; deliver, transition, state, order
  §2.5 b34 "Status monitoring features:"
      <- Order.__init__  0.35; statu
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.33; angle, right, path

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.44, §2.2 b18 0.35, §2.2 b13 0.34, §2.2 b12 0.31, §2.2 b14 0.30, §2.3 b25 0.30, §2.1 b3 0.30, §2.6 b43 0.29
