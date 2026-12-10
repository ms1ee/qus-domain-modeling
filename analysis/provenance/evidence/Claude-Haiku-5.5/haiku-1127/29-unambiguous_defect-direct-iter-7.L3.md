[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (200 == 435)
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.snap_axis(value)
  grid.snap_to_grid(x, y)
  rider.Rider.__init__(rider_id, x, y, speed)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAX_COORD = MAP_SIZE
  reads MIN_COORD = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.51; current, pick, deliver, idle, state, statu
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.snap_axis(value)
  grid.snap_to_grid(x, y)
  rider.Rider.__init__(rider_id, x, y, speed)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAX_COORD = MAP_SIZE
  reads MIN_COORD = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.54; pick, assign, idle, state, order, rider
  §2.6 b51 "`status`: Provides a snapshot of the simulation's current state, including system funds and the status (idle, picking up, delivering) and order list for all riders."
      <- Rider  0.51; current, pick, deliver, idle, state, statu
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)
[Possible conflict] b14 ['0', '1', '2'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  grid.manhattan(a, b)
  grid.snap_axis(value)
  reads _global_dict = {}
  reads CELL_SIZE = 100
  reads MAX_COORD = MAP_SIZE
  reads MIN_COORD = 0
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- Rider  0.76; horizontal, vertical, movement, special, case, rider
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider.move  0.73; complet, transition, deliver, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): When near the restaurant."
      <- Rider.move  0.65; transition, pick, deliver, restaurant, state, rider
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.62; case, special, path
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.61; pick, deliver, assign, idle, special, case
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider.move  0.60; transition, pick, idle, time, state, order
[Possible conflict] b18 ['0', '2'] vs b17 ['1', '2'] (shared: deliver, logic, state, transition)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)
[Possible conflict] b18 ['0', '2'] vs b16 ['0', '1'] (shared: idle, logic, order, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b38 0.52, §2.2 b13 0.51, §2.2 b18 0.51, §2.4 b37 0.50, §2.2 b19 0.50, §2.2 b16 0.49, §2.2 b14 0.48, §2.2 b20 0.45
