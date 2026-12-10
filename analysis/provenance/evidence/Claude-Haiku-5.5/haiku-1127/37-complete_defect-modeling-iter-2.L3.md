[Failing test] 2.4.4  test_chenru_group_guarantee.py::test_chenru_group_guarantee_mechanism
  message: assert 0 == 3
[Executed code during this test]
  lottery_system.services.lottery_manager.LotteryManager._get_eligible_pool(prize)
  lottery_system.services.lottery_manager.LotteryManager._available_users()
  lottery_system.services.lottery_manager.LotteryManager.__init__(users)
  lottery_system.services.lottery_manager.LotteryManager.is_cheng_ru_member(user)
  lottery_system.services.lottery_manager.LotteryManager.is_fallback_active()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b11 "Special lottery person rules: when lottery person is specified as "Li Bin", only filters previous winners, does not apply "avoidance groups" rules."
      <- LotteryManager  0.59; special, bin, filter, previou, group, rule
  §2.4 b12 "Fallback mechanism (Cheng Ru group protection): if neither of two consecutive lottery persons' (Chen Qixian, Jin Duo) results contain "Cheng Ru group" members, the next lottery person's (Ma Jiaqi) prize pool is forcibly limited to "Cheng Ru group" members (even if this group is the current prize's avoidance group)."
      <- LotteryManager  0.58; cheng, protection, jiaqi, pool, duo, chen
  §2.4 b10 "Basic filtering logic: during each lottery round, automatically excludes previous winners."
      <- LotteryManager  0.41; filter, previou, round, rule, winner, lottery
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group), supports multiple group selection."
      <- LotteryManager._get_eligible_pool  0.22; avoid, group, department, rule, prize
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- LotteryManager._available_users  0.19; anti, duplic, winner
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- LotteryManager  0.17; draw, control, winner, prize, lottery
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list (including name, department, prize name)."
      <- LotteryManager.__init__  0.17; round, winner, name, prize
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- LotteryManager  0.15; control, round, rule, prize, lottery

[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV."
      <- ResultManager.export_to_csv  0.69; path, yyyymmdd, csv, award, export, txt
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- ResultManager.add_winner  0.25; same, win, person, winner, prize
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list (including name, department, prize name)."
      <- ResultManager.export_to_csv  0.21; department, current, name, winner, prize
  §2.1 b3 "Group information extraction: parses department groups from the list, supports viewing current valid group list and number of people in each group."
      <- ResultManager.export_to_csv  0.18; department, group, current
  §2.1 b1 "Supports two list loading modes: loading built-in default team building list (containing name, department group information); uploading custom txt list (format: each line "Name,Department Group", e.g., "Zhang San,Technology Department")."
      <- ResultManager.export_to_csv  0.17; txt, format, group, department, name
  §2.1 b2 "List verification function: automatically detects and prompts duplicate names, format error data; supports manually removing invalid data or terminating upload."
      <- ResultManager.export_to_csv  0.17; error, format, name
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.export_to_csv  0.16; format, department, name, winner, prize

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.39, §2.5 b14 0.27, §2.3 b9 0.18, §2.4 b13 0.14, §2.4 b11 0.07, §2.4 b10 0.06, §2.4 b12 0.06, §2.1 b3 0.06
