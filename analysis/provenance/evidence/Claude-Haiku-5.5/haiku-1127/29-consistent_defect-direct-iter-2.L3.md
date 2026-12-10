[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  system.init_system()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._now()
  reads _store: Dict[str, Any] = {}
  reads RIDER_SPEED = 20
  reads SPAWN_X = 400
  reads SPAWN_Y = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.75; startup, parameter, initialize, core, initializ
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.69; arriv, deliver, pick, state, restaurant, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.57; pick, idle, state, order, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.51; counter, startup, parameter, initialize, core, initializ
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.49; 1000, fund, startup, parameter, initialize, core
  §2.1 b3 "Rider List: Empty list (for dynamic management of rider resources)"
      <- init_system  0.47; empty, startup, parameter, initialize, core, initializ
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b4 ['0'] vs b2 ['1000'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 3.2b  test_rider_initialization.py::test_rider_initial_speed
  message: assert 20 == 10
[Executed code during this test]
  system.init_system()
  rider.Rider.__init__(rider_id)
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  rider.Rider._now()
  reads _store: Dict[str, Any] = {}
  reads RIDER_SPEED = 20
  reads SPAWN_X = 400
  reads SPAWN_Y = 400
[PRD items linked to the executed code]  (strength; shared terms)
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.75; startup, parameter, initialize, core, initializ
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider  0.69; arriv, deliver, pick, state, restaurant, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.57; pick, idle, state, order, rider
  §2.1 b4 "Rider ID Counter: 0 (to ensure unique rider IDs)"
      <- init_system  0.51; counter, startup, parameter, initialize, core, initializ
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.51; case, special
  §2.1 b2 "System Funds: 1000 (to support rider recruitment and operational costs)"
      <- init_system  0.49; 1000, fund, startup, parameter, initialize, core
  §2.1 b3 "Rider List: Empty list (for dynamic management of rider resources)"
      <- init_system  0.47; empty, startup, parameter, initialize, core, initializ
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b18 ['1', '2'] vs b16 ['0', '1'] (shared: logic, order, pick, state, transition)
[Possible conflict] b4 ['0'] vs b2 ['1000'] (shared: automatically, core, initializ, initialize, parameter)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x7ced4612b670>]
[Executed code during this test]
  order_model.Order.mark_completed(tick)
  rider.Rider.move()
  path_planner.PathPlanner.next_position(x, y, tx, ty, speed)
  rider.Rider._advance(target)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _store: Dict[str, Any] = {}
  reads GRID_CELL_SIZE = 100
  reads MAX_CELL_INDEX = GRID_CELLS - 1
  reads _id_counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.mark_completed  0.94; efficiency, record, completion, delivery, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_position  0.76; horizontal, vertical, movement, special, case, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_position  0.74; directly, below, above, target, movement, special
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.mark_completed  0.68; completion, order
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider._advance  0.66; along, street, movement, coordinate, grid, rider
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  path_planner.PathPlanner.next_position(x, y, tx, ty, speed)
  order_model.Order.__init__(res_pos, cus_pos)
  rider.Rider._advance(target)
  globalvar._init()
  globalvar.get_value(key, default)
  reads _store: Dict[str, Any] = {}
  reads GRID_CELL_SIZE = 100
  reads MAX_CELL_INDEX = GRID_CELLS - 1
  reads _id_counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_position  0.76; horizontal, vertical, movement, special, case, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_position  0.74; directly, below, above, target, movement, special
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order  0.74; efficiency, completion, delivery, time, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.__init__  0.68; completion, order
  §2.2 b20 "Pathfinding based on the grid coordinate system (prioritizing movement along streets)."
      <- Rider._advance  0.66; along, street, movement, coordinate, grid, rider
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x7360cb1e1e10>]
[Executed code during this test]
  order_model.Order.mark_completed(tick)
  rider.Rider.move()
  path_planner.PathPlanner.next_position(x, y, tx, ty, speed)
  system.init_system()
  globalvar._init()
  globalvar.get_value(key, default)
  reads _store: Dict[str, Any] = {}
  reads GRID_CELL_SIZE = 100
  reads MAX_CELL_INDEX = GRID_CELLS - 1
  reads _id_counter = itertools.count(1)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.mark_completed  0.94; efficiency, record, completion, delivery, time, order
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider.move  0.87; transition, pick, assign, idle, state, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b21 "Support for horizontal and vertical movement, with handling for special location cases."
      <- PathPlanner.next_position  0.76; horizontal, vertical, movement, special, case, rider
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.75; startup, parameter, initialize, core, initializ
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- PathPlanner.next_position  0.74; directly, below, above, target, movement, special
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider.move  0.74; complet, transition, deliver, pick, state, order
  §2.3 b29 "Order completion handling:"
      <- Order.mark_completed  0.68; completion, order
[Possible conflict] b16 ['0', '1'] vs b17 ['1', '2'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.73, §2.2 b14 0.66, §2.4 b37 0.66, §2.4 b38 0.66, §2.2 b17 0.64, §2.2 b19 0.64, §2.2 b13 0.63
