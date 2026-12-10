[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.PathPlanner.__init__(avoid_conflicts)
  rider.Rider.__init__(rider_id)
  rider.Rider._now()
  rider.Rider._record(event, order_id)
  reads _store: Dict[str, Any] = {}
  reads LOGGER = logging.getLogger(__name__)
  reads SPAWN_POINT: Point = (50, 50)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.4 b33 "Mechanisms to avoid path conflicts and deadlocks."
      <- PathPlanner  0.75; conflict, avoid, deadlock, special, case, path
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.75; straight, turn, angle, right, line, path
  §2.4 b30 "Special case handling:"
      <- Rider  0.72; case, special, path, plann
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, below, above, target, special, case
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.69; transition, delivery, deliver, idle, state, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.62; vertical, horizontal, special, case, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  path_planner.PathPlanner.__init__(avoid_conflicts)
  rider.Rider.__init__(rider_id)
  rider.Rider._now()
  rider.Rider._record(event, order_id)
  reads _store: Dict[str, Any] = {}
  reads LOGGER = logging.getLogger(__name__)
  reads SPAWN_POINT: Point = (50, 50)
  reads STATE_IDLE = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.4 b33 "Mechanisms to avoid path conflicts and deadlocks."
      <- PathPlanner  0.75; conflict, avoid, deadlock, special, case, path
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.75; straight, turn, angle, right, line, path
  §2.4 b30 "Special case handling:"
      <- Rider  0.72; case, special, path, plann
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, below, above, target, special, case
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.69; transition, delivery, deliver, idle, state, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider  0.64; transition, state, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner  0.62; vertical, horizontal, special, case, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  path_planner.PathPlanner.is_special_case(start, goal)
  order_model.Order.__init__(res_pos, cus_pos)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.validate_coordinate(value, name)
  reads _store: Dict[str, Any] = {}
  reads MAX_COORD = MAP_SIZE
  reads MIN_COORD = 0
  reads CELL_HALF = CELL_SIZE // 2
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.87; transition, pick, assign, idle, state, order
  §2.4 b33 "Mechanisms to avoid path conflicts and deadlocks."
      <- PathPlanner  0.75; conflict, avoid, deadlock, special, case, path
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner  0.75; straight, turn, angle, right, line, path
  §2.4 b30 "Special case handling:"
      <- Rider  0.72; case, special, path, plann
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_special_case  0.72; directly, below, above, target, movement, special
  §2.3 b24 "Order completion handling:"
      <- Order.__init__  0.70; completion, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.69; taken, distance, start, assign, time, location
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.69; transition, delivery, deliver, idle, state, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.50, §2.4 b31 0.45, §2.4 b30 0.45, §2.2 b11 0.44, §2.2 b12 0.43, §2.2 b15 0.43, §2.4 b27 0.43, §2.2 b16 0.43
