[Failing test] 3.2a  test_rider_initialization.py::test_rider_initial_position
  message: assert (400 == 435)
[Executed code during this test]
  rider.Rider.__init__(rider_id, speed)
  system.init_system()
  globalvar._default_values()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _store: Dict[str, Any] = _default_values()
  reads logger = logging.getLogger(__name__)
  reads INITIAL_FUNDS = 1000
[PRD items linked to the executed code]  (strength; shared terms)
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Rider  0.62; delivery, deliver, pick, state, order, rider
  §2.4 b37 "Special case handling:"
      <- Rider.__init__  0.62; case, special, path
  §2.4 b34 "Based on a 10x10 grid system with 100x100 unit cells."
      <- PathPlanner  0.61; 100, cell, unit, path, grid
  §2.2 b19 "Rider movement algorithm implementation:"
      <- Rider.__init__  0.60; movement, rider
  §2.2 b14 "Status Management: `state` (1=idle, 2=picking up, 3=delivering), `orders` (list of assigned orders), `special_case` (flag for special states)."
      <- Rider  0.60; deliver, pick, special, case, assign, idle
  §2.1 b1 "Automatically initialize core parameters on system startup:"
      <- init_system  0.57; parameter, initialize, core, initializ
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b14 ['1', '2', '3'] (shared: assign, idle, order, pick, state)
[Possible conflict] b18 ['1', '2'] vs b14 ['1', '2', '3'] (shared: deliver, order, pick, state)

[Failing test] 4.2  test_rider_state_transition.py::test_rider_state_transition
  message: assert not [<order_model.Order object at 0x770b7823f490>]
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.complete(time)
  globalvar._default_values()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _store: Dict[str, Any] = _default_values()
  reads GRID_CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.94; completion, handl, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.94; efficiency, record, completion, delivery, time, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 5.2  test_rider_movement.py::test_rider_movement
  message: assert 0 == 20
[Executed code during this test]
  rider.Rider.move()
  globalvar._default_values()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  order_model.Order.__init__(res_pos, cus_pos)
  reads _store: Dict[str, Any] = _default_values()
  reads GRID_CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.94; completion, handl, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Rider.move  0.76; record, completion, delivery, time, handl, order
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Failing test] 8.1  test_order_completion.py::test_order_completion
  message: assert not [<order_model.Order object at 0x76f8a0242d10>]
[Executed code during this test]
  rider.Rider.move()
  order_model.Order.complete(time)
  globalvar._default_values()
  globalvar._init()
  globalvar.get_value(key, default)
  globalvar.set_value(key, value)
  reads _store: Dict[str, Any] = _default_values()
  reads GRID_CELL_SIZE = 100
  reads MAP_SIZE = 800
  reads logger = logging.getLogger(__name__)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.3 b29 "Order completion handling:"
      <- Rider.move  0.94; completion, handl, order
  §2.3 b32 "Record order completion time and delivery efficiency data."
      <- Order.complete  0.94; efficiency, record, completion, delivery, time, order
  §2.2 b17 "Picking Up (1) → Delivering (2): Upon arriving at the restaurant's coordinates."
      <- Rider.move  0.77; arriv, transition, deliver, pick, state, restaurant
  §2.2 b16 "Idle (0) → Picking Up (1): When a new order is assigned."
      <- Rider  0.76; pick, assign, idle, state, order, rider
  §2.2 b18 "Delivering (2) → Picking Up (1): Upon completing the order delivery."
      <- Order  0.76; complet, delivery, deliver, pick, order, rider
  §2.4 b38 "Movement strategy for when a rider is directly above or below the target."
      <- Rider  0.74; directly, below, above, target, movement, special
  §2.4 b37 "Special case handling:"
      <- Rider.move  0.67; case, special, handl
  §2.2 b15 "Rider state transition logic:"
      <- Rider.move  0.64; transition, state, rider
[Possible conflict] b17 ['1', '2'] vs b16 ['0', '1'] (shared: logic, pick, state, transition)
[Possible conflict] b16 ['0', '1'] vs b18 ['1', '2'] (shared: logic, order, pick, state, transition)

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.2 b16 0.73, §2.2 b18 0.70, §2.2 b15 0.64, §2.4 b37 0.64, §2.2 b14 0.62, §2.2 b19 0.62, §2.3 b29 0.62, §2.4 b38 0.62
