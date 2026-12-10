[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  system.init_system(config)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__()
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider.__repr__()
  reads _global_dict = {}
  reads IDLE = 0
  reads SPAWN_POINTS = [ (400, 400), (0, 0), (800, 800), (0, 800), (800, 0), (400, 0), (0, 400), (800, 400), (400, 800), (200, 200), (600, 600), (200, 600), (600, 200), ]
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider  0.78; case, special, path, handl
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.64; vertical, horizontal, special, case, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.57; parameter, initialize, core, initializ
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.55; position, unique, attribut, current, speed, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  system.init_system(config)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__()
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider.__repr__()
  reads _global_dict = {}
  reads IDLE = 0
  reads SPAWN_POINTS = [ (400, 400), (0, 0), (800, 800), (0, 800), (800, 0), (400, 0), (0, 400), (800, 400), (400, 800), (200, 200), (600, 600), (200, 600), (600, 200), ]
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider  0.78; case, special, path, handl
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.69; directly, below, above, target, special, case
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.64; vertical, horizontal, special, case, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.57; parameter, initialize, core, initializ
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.55; position, unique, attribut, current, speed, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan(start, target)
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads IDLE = 0
  reads PICKING_UP = 1
  reads SPAWN_POINTS = [ (400, 400), (0, 0), (800, 800), (0, 800), (800, 0), (400, 0), (0, 400), (800, 400), (400, 800), (200, 200), (600, 600), (200, 600), (600, 200), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider  0.78; case, special, path, handl
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.72; directly, below, above, target, special, case
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.71; horizontal, vertical, special, case, handl, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.55; position, unique, attribut, current, speed, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.49, §2.4 b37 0.47, §2.2 b16 0.44, §2.2 b14 0.42, §2.2 b13 0.41, §2.2 b15 0.40, §2.6 b51 0.40, §2.2 b17 0.39
