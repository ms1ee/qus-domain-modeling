[Failing test] 2.4.4  test_chenru_group_guarantee.py::test_chenru_group_guarantee_mechanism
  message: assert 0 == 3
[Executed code during this test]
  lottery_system.services.lottery_manager.LotteryManager._get_eligible_pool(prize)
  lottery_system.services.lottery_manager.LotteryManager.get_available_users()
  lottery_system.services.lottery_manager.LotteryManager.__init__(users, rng)
  lottery_system.services.lottery_manager.LotteryManager.is_fallback_active()
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.has_won(user)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b11 "Special lottery person rules: when lottery person is specified as "Li Bin", only filters previous winners, does not apply "avoidance groups" rules."
      <- LotteryManager  0.62; apply, special, bin, previou, group, rule
  §2.4 b12 "Fallback mechanism (Cheng Ru group protection): if neither of two consecutive lottery persons' (Chen Qixian, Jin Duo) results contain "Cheng Ru group" members, the next lottery person's (Ma Jiaqi) prize pool is forcibly limited to "Cheng Ru group" members (even if this group is the current prize's avoidance group)."
      <- LotteryManager  0.43; protection, cheng, jiaqi, duo, chen, qixian
  §2.4 b10 "Basic filtering logic: during each lottery round, automatically excludes previous winners."
      <- LotteryManager  0.37; exclud, previou, rule, winner, lottery
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV."
      <- ResultManager  0.23; award, export, winner
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group), supports multiple group selection."
      <- LotteryManager._get_eligible_pool  0.22; avoid, group, department, rule, prize
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- LotteryManager.get_available_users  0.18; anti, duplic, prize

[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  lottery_system.services.result_manager.ResultManager.has_won(user)
  lottery_system.services.result_manager.Winner.prize_name()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV."
      <- ResultManager.export_to_csv  0.82; path, yyyymmdd, csv, file, award, export
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list (including name, department, prize name)."
      <- Winner  0.32; order, winn, time, winner, prize
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- Winner  0.18; win, time, winner, prize
  §2.1 b2 "List verification function: automatically detects and prompts duplicate names, format error data; supports manually removing invalid data or terminating upload."
      <- ResultManager.export_to_csv  0.17; error, format, name
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- Winner  0.17; winn, time, winner, prize

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.39, §2.5 b14 0.27, §2.3 b9 0.18, §2.4 b13 0.14, §2.4 b11 0.07, §2.4 b10 0.06, §2.4 b12 0.06, §2.1 b3 0.06
