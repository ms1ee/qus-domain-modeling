[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  persistence.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _store: dict = {}
  reads DEFAULT_CONFIG: Dict[str, int] = { "initial_funds": 300, "hire_threshold": 300, "hire_cost": 300, "rider_speed": 50, "base_delivery_fee": 100, "distance_fee_divisor": 10, }
  reads logger = logging.getLogger(__name__)
  reads DEFAULT_SPEED = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.6 b49 "Coordinate range validation (0-800)."
      <- Rider.__init__  0.40; 800, error, coordinate
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.2 b10 "Rider object data structure design:"
      <- load_config  0.38; object, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.__init__  0.37; idle, state, order, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.36; movement, case, special, rider
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider.__init__  0.36; identifier, unique, speed, rider

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  rider.Rider._record(event, order_id)
  persistence.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _store: dict = {}
  reads DEFAULT_CONFIG: Dict[str, int] = { "initial_funds": 300, "hire_threshold": 300, "hire_cost": 300, "rider_speed": 50, "base_delivery_fee": 100, "distance_fee_divisor": 10, }
  reads logger = logging.getLogger(__name__)
  reads DEFAULT_SPEED = 50
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.50; case, special
  §2.6 b49 "Coordinate range validation (0-800)."
      <- Rider.__init__  0.40; 800, error, coordinate
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Rider._record  0.39; record, time, order
  §2.2 b10 "Rider object data structure design:"
      <- load_config  0.38; object, rider
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.__init__  0.37; idle, state, order, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider.__init__  0.36; movement, case, special, rider
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider.__init__  0.36; identifier, unique, speed, rider

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 100 == 20
[Executed code during this test]
  rider.Rider.sync_state()
  order_model.Order.__init__(res_pos, cus_pos)
  path_planner.cell_center(value)
  path_planner.PathPlanner.is_straight(points)
  rider.Rider._advance()
  globalvar._init()
  reads _store: dict = {}
  reads Point = Tuple[int, int]
  reads CELL_SIZE = 100
  reads GRID_CELLS = GRID_SIZE // CELL_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.sync_state  0.87; transition, pick, assign, idle, state, order
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order.__init__  0.71; taken, distance, start, assign, time, location
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- cell_center  0.69; 100, cell, unit, grid
  §2.6 b49 "Coordinate range validation (0-800)."
      <- cell_center  0.68; range, 800, valid, coordinate
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.is_straight  0.66; directly, below, above, target, special, case
  §2.2 b13 "Rider state transition logic:"
      <- Rider.sync_state  0.64; transition, state, rider
  §2.2 b18 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.is_straight  0.62; vertical, horizontal, special, case, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider._advance  0.60; movement, rider

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.54, §2.2 b11 0.50, §2.4 b30 0.50, §2.2 b16 0.49, §2.2 b15 0.47, §2.2 b12 0.46, §2.2 b17 0.44, §2.2 b13 0.43
