[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
  reads DEFAULT_SPEED = 100
  reads DEFAULT_START = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.56; assign, idle, state, order, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.50; complet, idle, state, order, rider
  §2.2 b10 "Rider object data structure design:"
      <- Rider  0.38; object, rider
  §2.2 b13 "Rider state transition logic:"
      <- DEFAULT_CONFIG  0.32; state, rider
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.32; simul, idle, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; idle, special, case, state, order, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  rider.Rider._log(event, order_id)
  reads _global_dict = {}
  reads DEFAULT_SPEED = 100
  reads DEFAULT_START = (400, 400)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.56; assign, idle, state, order, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.__init__  0.50; complet, idle, state, order, rider
  §2.2 b10 "Rider object data structure design:"
      <- Rider  0.38; object, rider
  §2.2 b13 "Rider state transition logic:"
      <- DEFAULT_CONFIG  0.32; state, rider
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.32; simul, idle, state, order, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider.__init__  0.32; idle, special, case, state, order, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.is_vertically_aligned(a, b)
  rider.Rider.move()
  rider.Rider._set_path_to(target)
  path_planner.PathPlanner.validate_coordinate(value)
  rider.Rider._move()
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads BASE_FEE = 50
  reads GRID_COUNT = 8
  reads GRID_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_vertically_aligned  0.67; directly, below, above, target, special, case
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b30 "Special case handling:"
      <- Rider._set_path_to  0.61; case, special, path
  §2.6 b49 "Coordinate range validation (0-800)."
      <- PathPlanner.validate_coordinate  0.61; range, 800, error, coordinate
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.60; complet, delivery, deliver, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._move  0.58; pick, idle, state, order, rider
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.55; taken, distance, assign, time, restaurant, customer
[Possible conflict] b15 ['0', '2'] vs b14 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.46, §2.4 b30 0.45, §2.2 b15 0.44, §2.2 b13 0.40, §2.2 b12 0.35, §2.4 b27 0.34, §2.6 b43 0.34, §2.2 b16 0.33
