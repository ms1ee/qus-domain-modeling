[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  lottery_system.services.result_manager.sort_prizes_by_level(prizes)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.prize_level(prize_name)
  reads EXPORT_HEADER: list[str] = [ "Prize Level", "Prize Name", "Name", "Department", "Winning Order", "Win Time", ]
  reads _LEVEL_KEYWORDS: tuple[tuple[str, int], ...] = ( ("first", 1), ("second", 2), ("third", 3), )
  reads _LEVEL_LABELS: dict[int, str] = {1: "First", 2: "Second", 3: "Third"}
  reads _OTHER_LEVEL = len(_LEVEL_KEYWORDS) + 1
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV with the relevant winner details."
      <- ResultManager.export_to_csv  0.69; path, yyyymmdd, csv, award, file, directory
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list by "prize level from high to low" and "winning time order within same prize" (including name, department, prize name)."
      <- ResultManager.get_winners_by_prize  0.45; high, level, low, order, winn, winner
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.export_to_csv  0.23; winn, time, winner, department, name, prize
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- ResultManager.export_to_csv  0.18; win, time, winner, prize
  §2.2 b6 "Prize sorting function: adjusts lottery round sequence by inputting serial numbers in command line, defaults to arrangement by addition order."
      <- sort_prizes_by_level  0.18; sort, sequence, prize
  §2.1 b3 "Group information extraction: parses department groups from the list, supports viewing current valid group list and number of people in each group."
      <- ResultManager.export_to_csv  0.17; department, group, current
  §2.2 b4 "Prize library management: supports preset prize library (e.g., "Third Prize - Movie Tickets", "Second Prize - Shopping Cards", "First Prize - 1 Day Annual Leave") and custom prize addition (input prize name, quantity, associated lottery person)."
      <- _LEVEL_LABELS  0.16; third, second, first
  §2.1 b1 "Supports two list loading modes: loading built-in default team building list (containing name, department group information); uploading custom txt list (in a suitable line-based format)."
      <- ResultManager.export_to_csv  0.15; txt, department, group, name

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.39, §2.5 b14 0.33, §2.3 b9 0.25, §2.2 b6 0.17, §2.4 b13 0.16, §2.2 b4 0.12, §2.3 b7 0.10, §2.1 b3 0.09
