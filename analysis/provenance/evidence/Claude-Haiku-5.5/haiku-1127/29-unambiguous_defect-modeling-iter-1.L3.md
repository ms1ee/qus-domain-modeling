[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (100 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads IDLE = 0
  reads STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
  reads _SPAWN_POINTS = grid_map.all_intersections()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.5 b42 "Display of the current system fund balance."
      <- init_system  0.42; current, fund
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- STATE_NAMES  0.41; deliver, pick, state
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- STATE_NAMES  0.37; deliver, idle, state
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider.__init__  0.36; identifier, unique, speed, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider._record  0.35; current, deliver, state, statu, order, rider
  §2.5 b41 "Status monitoring features:"
      <- Rider._record  0.34; statu
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- STATE_NAMES  0.33; pick, idle, state
[Possible conflict] b17 ['1', '2'] vs b18 ['0', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  system.init_system()
  rider.Rider._record(event, order_id)
  globalvar._init()
  globalvar.get_value(key)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads IDLE = 0
  reads STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
  reads _SPAWN_POINTS = grid_map.all_intersections()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.5 b42 "Display of the current system fund balance."
      <- init_system  0.42; current, fund
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- STATE_NAMES  0.41; deliver, pick, state
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- STATE_NAMES  0.37; deliver, idle, state
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider.__init__  0.36; identifier, unique, speed, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider._record  0.35; current, deliver, state, statu, order, rider
  §2.5 b41 "Status monitoring features:"
      <- Rider._record  0.34; statu
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- STATE_NAMES  0.33; pick, idle, state
[Possible conflict] b17 ['1', '2'] vs b18 ['0', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.PathPlanner.plan(start, target)
  globalvar._init()
  globalvar.get_value(key)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads STATUS_PENDING = "pending"
  reads logger = logging.getLogger(__name__)
  reads DELIVERING = 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.76; directly, below, above, target, movement, special
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.71; delivery, transition, deliver, idle, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.65; transition, pick, deliver, restaurant, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.64; taken, distance, start, time, restaurant, customer
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.62; vertical, horizontal, case, special
  §2.4 b37 "Special case handling:"
      <- PathPlanner.plan  0.62; case, special, path
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.43, §2.2 b13 0.43, §2.2 b19 0.43, §2.2 b14 0.42, §2.2 b16 0.42, §2.2 b17 0.39, §2.5 b42 0.39
