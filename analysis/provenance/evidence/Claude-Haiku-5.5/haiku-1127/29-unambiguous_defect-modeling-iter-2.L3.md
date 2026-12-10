[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed, planner)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid_map.GridCell.__init__(grid_x, grid_y)
  grid_map.GridMap.__init__()
  reads _global_dict: Dict[str, Any] = {}
  reads logger = logging.getLogger(__name__)
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.61; deduct, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.56; assign, location, statu, order, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 38 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed, planner)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid_map.GridCell.__init__(grid_x, grid_y)
  grid_map.GridMap.__init__()
  reads _global_dict: Dict[str, Any] = {}
  reads logger = logging.getLogger(__name__)
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.1 b10 "Recruitment Cost: a fixed cost per rider (deducted from system funds)."
      <- SystemManager  0.61; deduct, cost, fund, recruitment, rider
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.5 b44 "Display of each rider's location, status, and number of assigned orders."
      <- Rider  0.56; assign, location, statu, order, rider
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.plan(start, goal)
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _global_dict: Dict[str, Any] = {}
  reads logger = logging.getLogger(__name__)
  reads CELL_HALF = CELL_SIZE // 2
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.plan  0.94; horizontal, vertical, movement, special, case, location
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.77; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.73; case, special, path, plann
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b18 0.44, §2.4 b37 0.43, §2.2 b13 0.43, §2.2 b19 0.43, §2.2 b14 0.42, §2.2 b16 0.42, §2.2 b17 0.39, §2.5 b42 0.39
