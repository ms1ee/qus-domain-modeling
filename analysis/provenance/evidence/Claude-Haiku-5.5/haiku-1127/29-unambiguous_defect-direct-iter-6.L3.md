[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (50 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.random_street_point(rng)
  reads DEFAULT_CONFIG = { "initial_funds": 10000, "rider_cost": 500, "max_riders": 12, "min_riders": 2, "delivery_fee": 60, "load_penalty": 100, "state_file": "dispatch_state.json", "log_file": "dispatch.log", }
  reads logger = logging.getLogger(__name__)
  reads _global_dict = {}
  reads _STREET_POINTS = tuple(PathPlanner.street_points())
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 50 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id)
  config.load_config(path)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  path_planner.PathPlanner.random_street_point(rng)
  reads DEFAULT_CONFIG = { "initial_funds": 10000, "rider_cost": 500, "max_riders": 12, "min_riders": 2, "delivery_fee": 60, "load_penalty": 100, "state_file": "dispatch_state.json", "log_file": "dispatch.log", }
  reads logger = logging.getLogger(__name__)
  reads _global_dict = {}
  reads _STREET_POINTS = tuple(PathPlanner.street_points())
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b18 "Delivering (2) → Idle (0): Upon completing the order delivery."
      <- Rider  0.63; delivery, deliver, idle, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider  0.61; movement, rider
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed`."
      <- Rider  0.57; identifier, unique, attribut, current, speed, rider
  §2.2 b14 "Status Management: `state` (0=idle, 1=picking up, 2=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.56; pick, deliver, assign, idle, special, case
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider  0.56; along, street, movement, coordinate, rider
[Possible conflict] b16 ['0', '1'] vs b18 ['0', '2'] (shared: idle, logic, order, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['0', '1', '2'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['0', '2'] vs b14 ['0', '1', '2'] (shared: deliver, idle, order, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  rider.Rider.move()
  order_model.to_cell_center(value)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads logger = logging.getLogger(__name__)
  reads _STREET_POINTS = tuple(PathPlanner.street_points())
  reads EVENT_ACCEPTED = "accepted_order"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.75; efficiency, delivery, completion, time, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.73; case, special, path, plann
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_cell_center  0.69; 100, cell, unit, grid
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  order_model.to_cell_center(value)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads logger = logging.getLogger(__name__)
  reads _STREET_POINTS = tuple(PathPlanner.street_points())
  reads EVENT_ACCEPTED = "accepted_order"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.75; efficiency, delivery, completion, time, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.73; case, special, path, plann
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_cell_center  0.69; 100, cell, unit, grid
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.to_cell_center(value)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads logger = logging.getLogger(__name__)
  reads _STREET_POINTS = tuple(PathPlanner.street_points())
  reads EVENT_ACCEPTED = "accepted_order"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.75; efficiency, delivery, completion, time, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.73; case, special, path, plann
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_cell_center  0.69; 100, cell, unit, grid
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  order_model.to_cell_center(value)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _global_dict = {}
  reads logger = logging.getLogger(__name__)
  reads _STREET_POINTS = tuple(PathPlanner.street_points())
  reads EVENT_ACCEPTED = "accepted_order"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.75; efficiency, delivery, completion, time, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.75; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.73; case, special, path, plann
  §2.4 b34 "Based on an 8x8 grid system with 100x100 unit cells."
      <- to_cell_center  0.69; 100, cell, unit, grid
  §2.3 b29 "Order completion handling:"
      <- Order  0.68; completion, order
  §2.2 b16 "Idle (0) → Picking Up (1): At an appropriate time after an order is assigned."
      <- Rider  0.66; pick, assign, idle, time, state, order
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.6 b52 "`orders`: Displays details for all orders, including start time, restaurant location, customer location, distance, time taken, and the assigned rider."
      <- Order  0.63; taken, distance, start, assign, time, restaurant

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b38 0.52, §2.2 b13 0.51, §2.2 b18 0.51, §2.4 b37 0.50, §2.2 b19 0.50, §2.2 b16 0.49, §2.2 b14 0.48, §2.2 b20 0.45
