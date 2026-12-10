[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__init__(rider_id)
  system.SystemManager.__init__()
  reads _state = {}
  reads INITIAL_FUNDS = 300
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.58; pick, idle, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.54; pick, deliver, idle, special, case, state
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.43; pick, deliver, idle, state, statu, order
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.5 b34 "Status monitoring features:"
      <- Rider  0.35; statu
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__init__(rider_id)
  system.SystemManager.__init__()
  reads _state = {}
  reads INITIAL_FUNDS = 300
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager  0.58; current, fund, display
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.58; pick, idle, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.54; pick, deliver, idle, special, case, state
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.43; pick, deliver, idle, state, statu, order
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.5 b34 "Status monitoring features:"
      <- Rider  0.35; statu
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.step(x, y, tx, ty, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  gridmap.GridMap.cell_index(v)
  gridmap.GridMap.center(v)
  reads _state = {}
  reads _ids = itertools.count(1)
  reads _planner = PathPlanner()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.73; record, completion, delivery, time, order
  §2.3 b24 "Order completion handling:"
      <- Rider.move  0.70; completion, order
  §2.4 b30 "Special case handling:"
      <- Rider  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.58; pick, idle, state, order, rider
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.57; taken, distance, start, time, restaurant, customer
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.step  0.55; target, above, directly, below
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.54; pick, deliver, idle, special, case, state
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b30 0.45, §2.2 b14 0.38, §2.3 b25 0.38, §2.2 b15 0.36, §2.2 b12 0.36, §2.4 b27 0.34, §2.5 b35 0.34, §2.2 b13 0.33
