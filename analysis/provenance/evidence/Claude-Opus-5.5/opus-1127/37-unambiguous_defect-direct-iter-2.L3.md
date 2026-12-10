[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes, output_dir)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  lottery_system.models.Prize.__post_init__()
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.ResultManager.has_won(user)
  reads _LEVEL_PATTERNS = [ (re.compile(r"\b(special|grand)\b", re.I), 0), (re.compile(r"\bfirst\b", re.I), 1), (re.compile(r"\bsecond\b", re.I), 2), (re.compile(r"\bthird\b", re.I), 3), (re.compile(r"\bfourth\b", re.I), 4), (re.compile(r"\bfift...
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV with the relevant winner details."
      <- ResultManager.export_to_csv  0.51; path, csv, award, directory, export, txt
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list by "prize level from high to low" and "winning time order within same prize" (including name, department, prize name)."
      <- ResultManager.get_winners_by_prize  0.23; level, order, winner, name, prize
  §2.3 b7 "Multi-round lottery execution: starts lottery according to configured sequence, each round displays current prize name, quantity, and rule description."
      <- Prize  0.20; quantity, round, name, prize, lottery
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- ResultManager.export_to_csv  0.18; win, time, winner, prize
  §2.2 b6 "Prize sorting function: adjusts lottery round sequence by inputting serial numbers in command line, defaults to arrangement by addition order."
      <- ResultManager.get_winners_by_prize  0.18; sort, order, prize
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.export_to_csv  0.17; time, winner, department, name, prize
  §2.1 b1 "Supports two list loading modes: loading built-in default team building list (containing name, department group information); uploading custom txt list (in a suitable line-based format)."
      <- ResultManager.export_to_csv  0.15; txt, department, group, name

[Across 5 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.35, §2.3 b9 0.31, §2.5 b14 0.29, §2.4 b13 0.23, §2.2 b6 0.20, §2.2 b4 0.11, §2.3 b7 0.09, §2.1 b1 0.05
