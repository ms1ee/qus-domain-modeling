[Failing test] 2.5.2b  test_comprehensive_lottery_system.py::TestResultManager::test_csv_export_format
  message: AssertionError: Header format should be correct
[Executed code during this test]
  lottery_system.services.result_manager.ResultManager.export_to_csv(prizes)
  lottery_system.services.result_manager.ResultManager.get_winners_by_prize(prizes)
  lottery_system.services.result_manager.ResultManager.__init__()
  lottery_system.services.result_manager.ResultManager.add_winner(user, prize)
  lottery_system.services.result_manager.ResultManager.winner_names()
[PRD items linked to the executed code]  (strength; shared terms)
  §2.5 b15 "Result export function: supports exporting complete winner list as txt file (path: current directory/awards_result_YYYYMMDD.txt), format as CSV."
      <- ResultManager.export_to_csv  0.65; path, yyyymmdd, csv, award, export, txt
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- ResultManager  0.21; maintain, time, real, winner
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list (including name, department, prize name)."
      <- ResultManager.get_winners_by_prize  0.20; order, winner, name, prize
  §2.1 b1 "Supports two list loading modes: loading built-in default team building list (containing name, department group information); uploading custom txt list (format: each line "Name,Department Group", e.g., "Zhang San,Technology Department")."
      <- ResultManager.export_to_csv  0.17; txt, format, group, department, name
  §2.1 b2 "List verification function: automatically detects and prompts duplicate names, format error data; supports manually removing invalid data or terminating upload."
      <- ResultManager.export_to_csv  0.17; error, format, name
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- ResultManager.export_to_csv  0.16; format, department, name, winner, prize

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.5 b15 0.46, §2.5 b14 0.23, §2.3 b9 0.12, §2.3 b8 0.12, §2.1 b3 0.09, §2.1 b2 0.06, §2.1 b1 0.05, §2.4 b11 0.04
