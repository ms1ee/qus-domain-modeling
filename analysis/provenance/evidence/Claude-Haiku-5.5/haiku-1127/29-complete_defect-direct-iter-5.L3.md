[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  pathplanner.PathPlanner.__init__(turn_penalty)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  reads _global_dict: Dict[str, Any] = {}
  reads logger = logging.getLogger(__name__)
  reads TURN_PENALTY = 1
  reads DEFAULT_SPEED = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.61; directly, below, above, movement, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.1 b4 "System Running State: True (to control the main execution loop)"
      <- _init  0.59; runn, control, main, loop, startup, parameter
  §2.1 b6 "Simulated Time: The main program includes a loop where each iteration represents one unit of time (a "tick")."
      <- _init  0.46; tick, simulat, main, loop, time, startup
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider.__init__  0.46; identifier, unique, speed, current, rider
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.__init__  0.44; turn, angle, right
  §2.4 b28 "Prioritizes paths along streets (where x or y coordinates align with grid lines)."
      <- PathPlanner  0.41; align, street, path, grid

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 100 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  pathplanner.PathPlanner.__init__(turn_penalty)
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider.__repr__()
  reads _global_dict: Dict[str, Any] = {}
  reads logger = logging.getLogger(__name__)
  reads TURN_PENALTY = 1
  reads DEFAULT_SPEED = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.61; directly, below, above, movement, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.1 b4 "System Running State: True (to control the main execution loop)"
      <- _init  0.59; runn, control, main, loop, startup, parameter
  §2.1 b6 "Simulated Time: The main program includes a loop where each iteration represents one unit of time (a "tick")."
      <- _init  0.46; tick, simulat, main, loop, time, startup
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider.__init__  0.46; identifier, unique, speed, current, rider
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.__init__  0.44; turn, angle, right
  §2.4 b28 "Prioritizes paths along streets (where x or y coordinates align with grid lines)."
      <- PathPlanner  0.41; align, street, path, grid

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 150 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider.__init__(rider_id, x, y, speed)
  pathplanner.validate_coordinate(value)
  globalvar._init()
  pathplanner.PathPlanner.plan_route(start, stops)
  globalvar.get_value(key, default)
  reads _global_dict: Dict[str, Any] = {}
  reads logger = logging.getLogger(__name__)
  reads STATUS_PENDING = "pending"
  reads _ORDER_IDS = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.61; directly, below, above, movement, special, case
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.6 b49 "Coordinate range validation (0-800)."
      <- validate_coordinate  0.61; range, 800, error, coordinate
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.1 b4 "System Running State: True (to control the main execution loop)"
      <- _init  0.59; runn, control, main, loop, startup, parameter
  §2.4 b32 "Multi-destination path optimization (for the continuous path from restaurant to customer)."
      <- PathPlanner.plan_route  0.57; continuou, destin, restaurant, customer, multi

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.54, §2.2 b11 0.50, §2.4 b30 0.50, §2.2 b16 0.49, §2.2 b15 0.47, §2.2 b12 0.46, §2.2 b17 0.44, §2.2 b13 0.43
