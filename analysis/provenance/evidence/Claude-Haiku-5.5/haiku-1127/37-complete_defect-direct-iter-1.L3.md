[Failing test] 2.4.4  test_chenru_group_guarantee.py::test_chenru_group_guarantee_mechanism
  message: assert False
[Executed code during this test]
  lottery_system.services.lottery_manager.LotteryManager._get_eligible_pool(prize)
  lottery_system.services.lottery_manager.LotteryManager.__init__(users, rng)
  lottery_system.services.lottery_manager.LotteryManager._is_fallback_active()
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.winner_names()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b11 "Special lottery person rules: when lottery person is specified as "Li Bin", only filters previous winners, does not apply "avoidance groups" rules."
      <- LotteryManager  0.69; apply, special, bin, previou, avoidance, group
  §2.4 b12 "Fallback mechanism (Cheng Ru group protection): if neither of two consecutive lottery persons' (Chen Qixian, Jin Duo) results contain "Cheng Ru group" members, the next lottery person's (Ma Jiaqi) prize pool is forcibly limited to "Cheng Ru group" members (even if this group is the current prize's avoidance group)."
      <- LotteryManager  0.60; cheng, jiaqi, next, pool, duo, chen
  §2.3 b8 "Manual control function: supports inputting "pause" command to interrupt lottery during process, inputting "continue" to resume; inputting "terminate" to end current round and skip."
      <- LotteryManager  0.47; end, terminate, continue, resume, pause, round
  §2.4 b10 "Basic filtering logic: during each lottery round, automatically excludes previous winners."
      <- LotteryManager  0.29; previou, round, rule, winner, lottery
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group), supports multiple group selection."
      <- LotteryManager._get_eligible_pool  0.28; avoid, avoidance, group, department, rule, prize
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list (including name, department, prize name)."
      <- ResultManager  0.22; order, winn, winner
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- LotteryManager  0.20; execution, round, rule, lottery

[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV."
      <- ResultManager.export_to_csv  0.67; path, yyyymmdd, csv, award, export, complete
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list (including name, department, prize name)."
      <- ResultManager.export_to_csv  0.26; complete, department, name, winner, prize

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.46, §2.5 b14 0.23, §2.3 b9 0.12, §2.3 b8 0.12, §2.1 b3 0.09, §2.1 b2 0.06, §2.1 b1 0.05, §2.4 b11 0.04
