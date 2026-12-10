[Failing test] 2.4.4  test_chenru_group_guarantee.py::test_chenru_group_guarantee_mechanism
  message: assert 0 == 3
[Executed code during this test]
  lottery_system.services.lottery_manager.LotteryManager._get_eligible_pool(prize)
  lottery_system.services.lottery_manager.LotteryManager.__init__(users)
  lottery_system.services.lottery_manager.LotteryManager.is_cheng_ru_protection_active(prize)
  lottery_system.services.lottery_manager.LotteryManager.remaining_users()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b11 "Special lottery person rules: when lottery person is specified as "Li Bin", relaxed filtering rules apply."
      <- LotteryManager  0.65; special, relax, bin, filter, engine, rule
  §2.4 b12 "Fallback mechanism (Cheng Ru group protection): if neither of two consecutive lottery persons' (Chen Qixian, Jin Duo) results contain "Cheng Ru group" members, the next lottery person's (Ma Jiaqi) prize pool is forcibly limited to "Cheng Ru group" members (even if this group is the current prize's avoidance group)."
      <- LotteryManager  0.52; cheng, jiaqi, duo, chen, mechanism, qixian
  §2.4 b10 "Basic filtering logic: during each lottery round, automatically excludes previous winners and members of current prize's "avoidance groups"."
      <- LotteryManager  0.46; basic, filter, avoidance, engine, group, round
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group), supports multiple group selection."
      <- LotteryManager._get_eligible_pool  0.27; avoid, avoidance, group, department, rule, prize
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- LotteryManager  0.20; start, round, rule, lottery

[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  lottery_system.services.result_manager.sort_prizes_by_level(prizes)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager._prize_rank(prize)
  reads _LEVEL_PATTERNS: list[tuple[int, re.Pattern[str]]] = [ (1, re.compile(r"\bfirst\b", re.IGNORECASE)), (2, re.compile(r"\bsecond\b", re.IGNORECASE)), (3, re.compile(r"\bthird\b", re.IGNORECASE)), ]
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV with the relevant winner details."
      <- ResultManager.export_to_csv  0.53; path, yyyymmdd, csv, award, export, txt
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list by "prize level from high to low" and "winning time order within same prize" (including name, department, prize name)."
      <- ResultManager.get_winners_by_prize  0.50; high, level, low, order, winn, time
  §2.2 b6 "Prize sorting function: adjusts lottery round sequence by inputting serial numbers in command line, defaults to arrangement by addition order."
      <- sort_prizes_by_level  0.24; sort, order, addition, prize
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.get_winners_by_prize  0.20; winn, time, winner, name, prize
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- ResultManager.export_to_csv  0.17; sequence, name, current, prize

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.40, §2.5 b14 0.35, §2.3 b9 0.22, §2.2 b6 0.21, §2.2 b4 0.15, §2.1 b3 0.12, §2.4 b10 0.11, §2.1 b1 0.10
