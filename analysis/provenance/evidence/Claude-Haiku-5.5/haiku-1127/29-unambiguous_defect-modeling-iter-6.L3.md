[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (100 == 435)
[Executed code during this test]
  globalvar._init()
  rider.Rider.__init__(rider_id)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.PathPlanner.random_road_node(rng)
  reads _store: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads IDLE = 0
  reads MAX_LOG_ENTRIES = 10000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.5 b42 "Display of the current system fund balance."
      <- _init  0.71; balance, current, fund
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.62; deduct, cost, fund, recruitment, rider, management
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  globalvar._init()
  rider.Rider.__init__(rider_id)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order.OrderManager.__init__()
  path_planner.PathPlanner.random_road_node(rng)
  reads _store: Dict[str, Any] = {}
  reads Point = Tuple[int, int]
  reads IDLE = 0
  reads MAX_LOG_ENTRIES = 10000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.5 b42 "Display of the current system fund balance."
      <- _init  0.71; balance, current, fund
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.62; deduct, cost, fund, recruitment, rider, management
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  globalvar._init()
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.move()
  globalvar.get_value(key, default)
  order_model.Order.restaurant_pos()
  order_model.Order.set_status(status)
  reads _store: Dict[str, Any] = {}
  reads STATUS_CREATED = "created"
  reads _GRID = Grid()
  reads _id_source = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.5 b42 "Display of the current system fund balance."
      <- _init  0.71; balance, current, fund
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- Grid  0.69; 100, cell, unit, grid
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.68; identifier, position, unique, attribut, current, speed
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.3 b22 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.65; taken, distance, start, assign, time, restaurant
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.65; complet, deliver, idle, state, order, rider

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.43, §2.2 b13 0.43, §2.2 b19 0.43, §2.2 b14 0.42, §2.2 b16 0.42, §2.2 b17 0.39, §2.5 b42 0.39
