[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, start, speed)
  system.get_funds()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.to_lattice_point(point)
  reads _global_dict = {}
  reads HALF_CELL = CELL_SIZE // 2
  reads DEFAULT_START = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, idle, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.73; case, special, path, plann
  §2.5 b42 "Display of the current system fund balance."
      <- get_funds  0.71; balance, current, fund
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.71; identifier, unique, attribut, current, speed, object
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; object, pick, deliver, assign, idle, special
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 75 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, start, speed)
  system.get_funds()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.to_lattice_point(point)
  reads _global_dict = {}
  reads HALF_CELL = CELL_SIZE // 2
  reads DEFAULT_START = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, idle, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.73; case, special, path, plann
  §2.5 b42 "Display of the current system fund balance."
      <- get_funds  0.71; balance, current, fund
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.71; identifier, unique, attribut, current, speed, object
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; object, pick, deliver, assign, idle, special
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 50 == 20
[Executed code during this test]
  rider.Rider.__init__(rider_id, start, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner._reconstruct(parent, key)
  path_planner.PathPlanner.plan(start, goal)
  reads _global_dict = {}
  reads STATUS_PENDING = "pending"
  reads _ORDER_IDS = itertools.count(1)
  reads DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, idle, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.73; case, special, path, plann
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.71; identifier, unique, attribut, current, speed, object
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.66; straight, turn, angle, right, path, algorithm
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; object, pick, deliver, assign, idle, special
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b38 0.52, §2.2 b13 0.51, §2.2 b18 0.51, §2.4 b37 0.50, §2.2 b19 0.50, §2.2 b16 0.49, §2.2 b14 0.48, §2.2 b20 0.45
