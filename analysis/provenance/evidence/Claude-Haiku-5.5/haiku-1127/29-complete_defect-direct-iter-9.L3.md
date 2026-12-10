[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._now()
  rider.Rider._record(event, order_id)
  reads _global_dict = {}
  reads DEFAULT_SPEED = 50
  reads logger = logging.getLogger("dispatch.rider")
  reads DEFAULT_CONFIG = { "initial_funds": 300, "rider_hire_threshold": 300, "rider_hire_cost": 300, "rider_speed": DEFAULT_SPEED, "order_revenue": 150, "fuel_cost_per_100_units": 2, }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.56; identifier, unique, speed, attribut, current, rider
  §2.2 b17 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.50; street, movement, coordinate, grid, rider
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.47; pick, current, deliver, idle, state, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._now()
  rider.Rider._record(event, order_id)
  reads _global_dict = {}
  reads DEFAULT_SPEED = 50
  reads logger = logging.getLogger("dispatch.rider")
  reads DEFAULT_CONFIG = { "initial_funds": 300, "rider_hire_threshold": 300, "rider_hire_cost": 300, "rider_speed": DEFAULT_SPEED, "order_revenue": 150, "fuel_cost_per_100_units": 2, }
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.77; pick, assign, idle, state, order, rider
  §2.4 b30 "Special case handling:"
      <- Rider.__init__  0.61; case, special, path
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.61; delivery, deliver, idle, state, order, rider
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
  §2.2 b11 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.56; identifier, unique, speed, attribut, current, rider
  §2.2 b17 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.50; street, movement, coordinate, grid, rider
  §2.6 b43 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.47; pick, current, deliver, idle, state, order
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider.__init__(rider_id, x, y, speed)
  path_planner.PathPlanner.plan(start, goal)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _global_dict = {}
  reads CELL_HALF = 50
  reads CELL_SIZE = 100
  reads COORD_MAX = MAP_SIZE
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.4 b30 "Special case handling:"
      <- Rider.move  0.78; case, special, plann, handl
  §2.2 b13 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.2 b15 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Order  0.63; complet, delivery, deliver, order, rider
  §2.6 b49 "Coordinate range validation (0-800)."
      <- Order.__init__  0.61; range, 800, error, coordinate
  §2.2 b16 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.4 b29 "Supports right-angle turns and straight-line movement."
      <- PathPlanner.plan  0.59; straight, turn, angle, right
  §2.2 b12 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.57; pick, deliver, assign, idle, special, case
[Possible conflict] b14 ['0', '1'] vs b15 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1'] vs b12 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b15 ['0', '2'] vs b12 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b14 0.54, §2.2 b11 0.50, §2.4 b30 0.50, §2.2 b16 0.49, §2.2 b15 0.47, §2.2 b12 0.46, §2.2 b17 0.44, §2.2 b13 0.43
