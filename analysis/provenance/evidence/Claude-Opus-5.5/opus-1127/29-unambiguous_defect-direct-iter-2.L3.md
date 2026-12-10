[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__()
  rider.Rider.__repr__()
  reads _global_dict = {}
  reads DEFAULT_SPEED = 50
  reads IDLE = 0
  reads SPAWN_POINTS = [(400, 400), (0, 0), (800, 0), (0, 800), (800, 800), (400, 0), (0, 400), (800, 400), (400, 800), (200, 200), (600, 600), (200, 600), (600, 200)]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.62; directly, above, below, target, path, plann
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.55; position, unique, attribut, current, speed, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.52; turn, angle, right, path, plann
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.46; current, pick, deliver, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__()
  rider.Rider.__repr__()
  reads _global_dict = {}
  reads DEFAULT_SPEED = 50
  reads IDLE = 0
  reads SPAWN_POINTS = [(400, 400), (0, 0), (800, 0), (0, 800), (800, 800), (400, 0), (0, 400), (800, 400), (400, 800), (200, 200), (600, 600), (200, 600), (600, 200)]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.62; directly, above, below, target, path, plann
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.55; position, unique, attribut, current, speed, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.52; turn, angle, right, path, plann
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.46; current, pick, deliver, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, target)
  globalvar._init()
  globalvar.get_value(key, default)
  order_model.Order.__init__(res_pos, cus_pos)
  order_model.Order.assign_to(rider_id)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.90; complet, delivery, transition, deliver, idle, state
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider.move  0.73; transition, pick, assign, idle, time, state
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.67; directly, below, above, target, special, case
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Order  0.65; number, assign, statu, order, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b36 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.plan  0.63; straight, turn, angle, right, path
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.49, §2.4 b37 0.47, §2.2 b16 0.44, §2.2 b14 0.42, §2.2 b13 0.41, §2.2 b15 0.40, §2.6 b51 0.40, §2.2 b17 0.39
