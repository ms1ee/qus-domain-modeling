[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (800 == 435)
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.Grid.__init__(map_size, cell_size)
  grid.Grid.is_horizontal_street(y)
  grid.Grid.is_road(x, y)
  reads _global_vars: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads POINT_STEP = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner  0.81; movement, algorithm
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider  0.62; case, special, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.61; deduct, cost, fund, recruitment, rider
  §2.5 b41 "Status monitoring features:"
      <- Rider  0.55; display, statu
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.Grid.__init__(map_size, cell_size)
  grid.Grid.is_horizontal_street(y)
  grid.Grid.is_road(x, y)
  reads _global_vars: Dict[str, Any] = {}
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads POINT_STEP = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner  0.81; movement, algorithm
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider  0.62; case, special, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.61; deduct, cost, fund, recruitment, rider
  §2.5 b41 "Status monitoring features:"
      <- Rider  0.55; display, statu
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos, start_time)
  globalvar._init()
  globalvar.get_value(key, default)
  grid.Grid.clamp(value)
  grid.Grid.is_horizontal_street(y)
  reads _global_vars: Dict[str, Any] = {}
  reads POINT_STEP = 50
  reads _GRID = Grid()
  reads _ORDER_ID_SEQUENCE = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner  0.81; movement, algorithm
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.78; directly, below, above, target, movement, special
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.71; delivery, transition, deliver, idle, state, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.69; taken, distance, start, assign, time, restaurant
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.65; transition, pick, deliver, restaurant, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.43, §2.2 b13 0.43, §2.2 b19 0.43, §2.2 b14 0.42, §2.2 b16 0.42, §2.2 b17 0.39, §2.5 b42 0.39
