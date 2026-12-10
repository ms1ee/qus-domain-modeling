[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key)
  globalvar.set_value(key, value)
  order_model.Order.set_next_id(next_id)
  path_planner.PathPlanner.__init__(cell_size, map_size)
  reads _store = {"riders": []}
  reads logger = logging.getLogger(__name__)
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.79; stat, flag, deliver, pick, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner  0.60; movement, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- PathPlanner  0.54; along, street, movement, grid, rider
[Possible conflict] b14 ['1', '2', '3'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b18 ['1', '2'] (shared: deliver, order, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b13 ['20'] (shared: design, object, structure)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key)
  globalvar.set_value(key, value)
  order_model.Order.set_next_id(next_id)
  path_planner.PathPlanner.__init__(cell_size, map_size)
  reads _store = {"riders": []}
  reads logger = logging.getLogger(__name__)
  reads CELL_SIZE = 100
  reads MAP_SIZE = 800
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.79; stat, flag, deliver, pick, special, case
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.2 b13 "Core Attributes: `rider_id` (unique identifier), `x`/`y` coordinates (current position), `speed` (fixed at 20 units/tick)."
      <- Rider  0.61; identifier, position, unique, attribut, tick, speed
  §2.2 b19 "Rider movement algorithm implementation:"
      <- PathPlanner  0.60; movement, rider
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- PathPlanner  0.54; along, street, movement, grid, rider
[Possible conflict] b14 ['1', '2', '3'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b18 ['1', '2'] (shared: deliver, order, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b13 ['20'] (shared: design, object, structure)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert 0 == 1
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._start_next_order()
  order_model._parse_point(point, label)
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key)
  reads _store = {"riders": []}
  reads logger = logging.getLogger(__name__)
  reads PENDING = "pending"
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.79; stat, flag, deliver, pick, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.76; pick, assign, idle, state, order, rider
  §2.6 b57 "Coordinate range validation (0-1000)."
      <- _parse_point  0.76; 1000, range, valid, error, coordinate
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
[Possible conflict] b14 ['1', '2', '3'] vs b17 ['1', '2'] (shared: deliver, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b18 ['1', '2'] (shared: deliver, order, pick, state)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._start_next_order()
  order_model._parse_point(point, label)
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key)
  reads _store = {"riders": []}
  reads logger = logging.getLogger(__name__)
  reads PENDING = "pending"
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.79; stat, flag, deliver, pick, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.76; pick, assign, idle, state, order, rider
  §2.6 b57 "Coordinate range validation (0-1000)."
      <- _parse_point  0.76; 1000, range, valid, error, coordinate
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
[Possible conflict] b14 ['1', '2', '3'] vs b17 ['1', '2'] (shared: deliver, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b18 ['1', '2'] (shared: deliver, order, pick, state)

[Failing test] 6.3a  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._start_next_order()
  order_model._parse_point(point, label)
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key)
  reads _store = {"riders": []}
  reads logger = logging.getLogger(__name__)
  reads PENDING = "pending"
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.79; stat, flag, deliver, pick, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.76; pick, assign, idle, state, order, rider
  §2.6 b57 "Coordinate range validation (0-1000)."
      <- _parse_point  0.76; 1000, range, valid, error, coordinate
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
[Possible conflict] b14 ['1', '2', '3'] vs b17 ['1', '2'] (shared: deliver, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b18 ['1', '2'] (shared: deliver, order, pick, state)

[Failing test] 6.3b  test_rider_history.py::test_rider_history
  message: AssertionError: assert 1 >= 4
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._start_next_order()
  order_model._parse_point(point, label)
  rider.Rider.__init__(rider_id, x, y, speed)
  globalvar._init()
  globalvar.get_value(key)
  reads _store = {"riders": []}
  reads logger = logging.getLogger(__name__)
  reads PENDING = "pending"
  reads CELL_SIZE = 100
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.79; stat, flag, deliver, pick, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.76; pick, assign, idle, state, order, rider
  §2.6 b57 "Coordinate range validation (0-1000)."
      <- _parse_point  0.76; 1000, range, valid, error, coordinate
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
[Possible conflict] b14 ['1', '2', '3'] vs b17 ['1', '2'] (shared: deliver, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b18 ['1', '2'] (shared: deliver, order, pick, state)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7cb1d09b9ff0>]
[Executed code during this test]
  rider.Rider.move()
  rider.Rider._start_next_order()
  order_model._parse_point(point, label)
  order_model.Order.mark_completed(tick)
  globalvar._init()
  globalvar.get_value(key)
  reads _store = {"riders": []}
  reads logger = logging.getLogger(__name__)
  reads ASSIGNED = "assigned"
  reads COMPLETED = "completed"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.79; stat, flag, deliver, pick, special, case
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider._start_next_order  0.76; pick, assign, idle, state, order, rider
  §2.6 b57 "Coordinate range validation (0-1000)."
      <- _parse_point  0.76; 1000, range, valid, error, coordinate
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.mark_completed  0.71; record, completion, delivery, time, order
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner  0.70; directly, above, below, target, movement, path
  §2.3 b30 "Keep completed orders in the rider's order list as delivery history."
      <- Order.mark_completed  0.68; history, complet, completion, delivery, order
[Possible conflict] b14 ['1', '2', '3'] vs b17 ['1', '2'] (shared: deliver, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b16 ['0', '1'] (shared: assign, idle, order, pick, state)
[Possible conflict] b14 ['1', '2', '3'] vs b18 ['1', '2'] (shared: deliver, order, pick, state)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.73, §2.2 b14 0.66, §2.4 b37 0.66, §2.4 b38 0.66, §2.2 b17 0.64, §2.2 b19 0.64, §2.2 b13 0.63
