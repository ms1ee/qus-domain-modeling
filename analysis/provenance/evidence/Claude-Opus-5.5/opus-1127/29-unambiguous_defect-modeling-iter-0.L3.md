[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (300 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.clamp(value, low, high)
  path_planner.PathPlanner.is_on_street(x, y)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, idle, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.59; directly, above, below, target, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.55; position, unique, attribut, current, speed, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.46; current, pick, deliver, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.clamp(value, low, high)
  path_planner.PathPlanner.is_on_street(x, y)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, idle, state, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.59; directly, above, below, target, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.55; position, unique, attribut, current, speed, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.46; current, pick, deliver, idle, state, order
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 40 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.plan(start, target)
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads DEFAULT_SPEED = 20
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.94; completion, handl, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.82; complet, delivery, deliver, idle, state, order
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.78; case, special, path, handl
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.69; directly, below, above, target, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.64; vertical, horizontal, special, case, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.63; taken, distance, start, assign, time, restaurant
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.44, §2.2 b16 0.41, §2.2 b17 0.39, §2.2 b14 0.39, §2.2 b15 0.37, §2.3 b32 0.37, §2.6 b51 0.37
