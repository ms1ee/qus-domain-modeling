[Failing test] 2.4.2  test_comprehensive_lottery_system.py::TestLotteryManager::test_group_avoidance_filtering
  message: AssertionError: Should only have 1 eligible user
[Executed code during this test]
  lottery_system.services.lottery_manager.LotteryManager._split_tiers(prize)
  lottery_system.services.lottery_manager.LotteryManager.is_fallback_active(prize)
  lottery_system.services.lottery_manager.LotteryManager._available()
  lottery_system.services.lottery_manager.LotteryManager.__init__(users)
  lottery_system.services.lottery_manager.LotteryManager._get_eligible_pool(prize)
  lottery_system.services.lottery_manager.LotteryManager.has_won(user)
  reads FALLBACK_TARGET_DRAWER = "Ma Jiaqi"
  reads SPECIAL_DRAWER = "Li Bin"
[PRD items linked to the executed code]  (strength; shared terms)
  §2.4 b11 "Special lottery person rules: when lottery person is specified as "Li Bin", only filters previous winners, does not apply "avoidance groups" rules."
      <- LotteryManager._split_tiers  0.52; special, filter, previou, avoidance, group, rule
  §2.4 b12 "Fallback mechanism (Cheng Ru group protection): if neither of two consecutive lottery persons' (Chen Qixian, Jin Duo) results contain "Cheng Ru group" members, the next lottery person's (Ma Jiaqi) prize pool is forcibly limited to "Cheng Ru group" members (even if this group is the current prize's avoidance group)."
      <- LotteryManager.is_fallback_active  0.50; cheng, jiaqi, duo, chen, qixian, fallback
  §2.4 b10 "Basic filtering logic: during each lottery round, automatically excludes previous winners and members of current prize's "avoidance groups", with no exceptions for any lottery person."
      <- LotteryManager._split_tiers  0.38; filter, previou, member, avoidance, group, rule
  §2.2 b5 "Group avoidance rule configuration: sets "avoidance groups" for each prize (e.g., prize "Technology Department Exclusive Coupon" needs to avoid "Product Department" group); members of avoidance groups remain eligible but are drawn after other members, supports multiple group selection."
      <- LotteryManager._split_tiers  0.27; avoid, drawn, member, avoidance, group, rule
  §2.4 b13 "Anti-duplication verification: system maintains winner list in real time, ensuring the same person cannot win repeatedly (regardless of prize type)."
      <- LotteryManager._available  0.18; anti, duplic, prize
  §2.1 b1 "Supports two list loading modes: loading built-in default team building list (containing name, department group information); uploading custom txt list (format: each line "Name,Department Group", e.g., "Zhang San;Technology Department")."
      <- LotteryManager.__init__  0.15; contain, two, group, name

[Across 10 runs of this PRD] suspiciousness of PRD items (Ochiai):
  §2.4 b12 0.13, §2.4 b11 0.09, §2.4 b10 0.07, §2.4 b13 0.06, §2.2 b5 0.05, §2.1 b1 0.03
