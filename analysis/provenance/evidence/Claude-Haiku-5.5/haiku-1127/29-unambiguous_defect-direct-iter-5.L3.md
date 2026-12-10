[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (800 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, rng)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(rng)
  path_planner.PathPlanner.random_road_point()
  reads _store: Dict[str, Any] = {}
  reads BLOCK_SIZE = 100
  reads GRID_DIMENSION = MAP_SIZE // BLOCK_SIZE
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 80 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, rng)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.__init__(rng)
  path_planner.PathPlanner.random_road_point()
  reads _store: Dict[str, Any] = {}
  reads BLOCK_SIZE = 100
  reads GRID_DIMENSION = MAP_SIZE // BLOCK_SIZE
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 60 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._set_target(target)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.next_id(counter_key)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _store: Dict[str, Any] = {}
  reads STATUS_CREATED = "created"
  reads BLOCK_SIZE = 100
  reads GRID_DIMENSION = MAP_SIZE // BLOCK_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider._set_target  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.58; distance, start, assign, time, restaurant, customer
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b38 0.52, §2.2 b13 0.51, §2.2 b18 0.51, §2.4 b37 0.50, §2.2 b19 0.50, §2.2 b16 0.49, §2.2 b14 0.48, §2.2 b20 0.45
