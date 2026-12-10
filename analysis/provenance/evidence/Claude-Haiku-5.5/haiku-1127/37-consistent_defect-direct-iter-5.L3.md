[Failing test] 2.4.2  test_comprehensive_lottery_system.py::TestLotteryManager::test_group_avoidance_filtering
  message: AssertionError: Should only have 1 eligible user
[Executed code during this test]
  lottery_system.services.lottery_manager.LotteryManager._get_tiers(prize)
  lottery_system.services.lottery_manager.LotteryManager._get_eligible_pool(prize)
  lottery_system.models.normalize_text(text)
  lottery_system.services.lottery_manager.LotteryManager.__init__(users)
  lottery_system.services.lottery_manager.LotteryManager._is_winner(user)
  lottery_system.services.lottery_manager.LotteryManager._same_person(first, second)
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b11 "Special lottery person rules: when lottery person is specified as "Li Bin", only filters previous winners, does not apply "avoidance groups" rules."
      <- LotteryManager  0.75; apply, special, bin, previou, avoidance, person
  §2.4 b12 "Fallback mechanism (Cheng Ru group protection): if neither of two consecutive lottery persons' (Chen Qixian, Jin Duo) results contain "Cheng Ru group" members, the next lottery person's (Ma Jiaqi) prize pool is forcibly limited to "Cheng Ru group" members (even if this group is the current prize's avoidance group)."
      <- LotteryManager  0.63; cheng, jiaqi, next, duo, chen, qixian
  §2.4 b10 "Basic filtering logic: during each lottery round, automatically excludes previous winners and members of current prize's "avoidance groups", with no exceptions for any lottery person."
      <- LotteryManager  0.46; exclud, previou, member, avoidance, person, group
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group); members of avoidance groups remain eligible but are drawn after other members, supports multiple group selection."
      <- LotteryManager  0.42; eligible, drawn, remain, but, other, member
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- LotteryManager  0.27; duplic, anti, person, rule, winner, lottery
  §2.5 b14 "Real-time result display: after each lottery round, displays current round results in winning order; after all rounds completed, summarizes and displays complete winner list by "prize level from high to low" and "winning time order within same prize" (including name, department, prize name)."
      <- LotteryManager._get_tiers  0.21; order, same, winner, department, prize
  §2.3 b9 "Real-time progress display: dynamically displays "Currently drawing the Xth winner" during lottery, real-time refresh of winning results (format: "Congratulations [Name] ([Department]) for winning [Prize Name]")."
      <- LotteryManager._get_eligible_pool  0.18; currently, draw, prize

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b12 0.26, §2.4 b11 0.26, §2.4 b10 0.23, §2.2 b5 0.21, §2.4 b13 0.14, §2.3 b9 0.07, §2.5 b14 0.03
