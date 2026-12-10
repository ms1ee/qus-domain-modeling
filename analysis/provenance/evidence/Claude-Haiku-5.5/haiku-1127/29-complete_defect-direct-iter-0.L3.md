[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (0 == 435)
[Executed code during this test]
  system.SystemManager.funds()
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.next_counter(key)
  reads _store: Dict[str, Any] = {}
  reads DEPOT: Point = (0, 0)
  reads STATE_IDLE = 0
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager.funds  0.72; balance, current, fund
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, speed, attribut, current, coordinat
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.6 b51 "System state consistency checks."
      <- SystemManager  0.60; check, consistency, state
  §2.1 b7 "Implement an automatic rider recruitment mechanism:"
      <- init_system  0.59; automatic, recruitment, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  system.SystemManager.funds()
  rider.Rider.__init__(rider_id, x, y, speed)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.next_counter(key)
  reads _store: Dict[str, Any] = {}
  reads DEPOT: Point = (0, 0)
  reads STATE_IDLE = 0
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.5 b35 "Display of the current system fund balance."
      <- SystemManager.funds  0.72; balance, current, fund
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.66; identifier, unique, speed, attribut, current, coordinat
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider  0.60; movement, rider
  §2.6 b51 "System state consistency checks."
      <- SystemManager  0.60; check, consistency, state
  §2.1 b7 "Implement an automatic rider recruitment mechanism:"
      <- init_system  0.59; automatic, recruitment, rider
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  grid.to_grid_center(x, y)
  path_planner.PathPlanner.plan(start, goal)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.next_counter(key)
  reads _store: Dict[str, Any] = {}
  reads CELL_CENTER_OFFSET = 50
  reads CELL_SIZE = 100
  reads COORD_MAX = MAP_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b24 "Order completion handling:"
      <- Rider.move  0.94; completion, handl, order
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.3 b25 "Record order completion time and delivery efficiency data."
      <- Order  0.76; efficiency, completion, delivery, time, order
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, delivery, idle, state, order
  §2.4 b27 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_grid_center  0.69; 100, cell, unit, grid
  §2.6 b44 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.67; taken, distance, start, assign, time, restaurant
  §2.4 b31 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.plan  0.67; directly, below, above, target, special, case
  §2.3 b19 "Order creation and coordinate transformation:"
      <- Order  0.66; creation, coordinate, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.54, §2.2 b11 0.50, §2.4 b30 0.50, §2.2 b16 0.49, §2.2 b15 0.47, §2.2 b12 0.46, §2.2 b17 0.44, §2.2 b13 0.43
