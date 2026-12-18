"""Command line user interface: lobby, battle setup, history and analysis."""

import time

from data.analytics import AnalyticsCenter
from data.database import STATUS_ONGOING
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, DEFAULT_EXPORT_PATH

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {
    "compact": "紧凑 (compact)",
    "standard": "标准 (standard)",
    "expanded": "扩展 (expanded)",
}


def format_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class Lobby:
    """Main menu and all submenus."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- top level -----
    def run(self):
        self._report_unfinished()
        while True:
            self._show_main_menu()
            choice = self._read_choice(["1", "2", "3", "4", "5"])
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            else:
                self.exit_system()
                return

    def _show_main_menu(self):
        print("\n========== 棋类对战与数据统计系统 ==========")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    def _read_choice(self, valid, prompt="请输入选项编号: "):
        while True:
            raw = input(prompt).strip()
            if raw in valid:
                return raw
            print("输入无效，请输入菜单中列出的数字编号。")

    def _report_unfinished(self):
        ongoing = self.db.list_games(status=STATUS_ONGOING)
        if ongoing:
            print(f"检测到 {len(ongoing)} 局未完成对局（上次退出前已自动保存），"
                  f"可在“继续对局”中恢复。")

    def exit_system(self):
        ongoing = len(self.db.list_games(status=STATUS_ONGOING))
        self.config.save()
        print(f"未完成对局 {ongoing} 局已保存，系统已退出。再见！")

    # ----- helpers -----
    def _name_map(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, f"玩家{player_id}")

    def _create_player_interactive(self):
        name = input("请输入新玩家名称（1-20 个字符）: ").strip()
        player = self.players.create_player(name)
        if player is None:
            print("玩家名称无效（不能为空，且长度不能超过20）。")
            return None
        print(f"已创建玩家 #{player.player_id}：{player.name}")
        return player

    def _choose_player(self, label, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n可选玩家（{label}）:")
            if not players:
                print("  (暂无玩家档案)")
            for player in players:
                if player.player_id != exclude_id:
                    print(f"  {player.player_id}. {player.name}")
            raw = input("输入玩家编号选择；n 新建玩家；b 返回: ").strip().lower()
            if raw == "b":
                return None
            if raw == "n":
                player = self._create_player_interactive()
                if player is not None:
                    return player
                continue
            if raw.isdigit():
                player = self.players.get_player(int(raw))
                if player is None:
                    print("未找到该玩家编号。")
                    continue
                if player.player_id == exclude_id:
                    print("不能选择同一名玩家作为对手。")
                    continue
                return player
            print("输入无效，请输入玩家编号、n 或 b。")

    def _build_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    # ----- start new battle -----
    def start_new_battle(self):
        print("\n-- 开始新对局 --")
        print("1. 五子棋 (Gomoku)")
        print("2. 中国象棋 (Xiangqi)")
        print("3. 玩家管理 (Player Profiles)")
        print("4. 棋盘显示风格 (Board Style)")
        print("5. 清空系统数据 (Clear All Data)")
        print("0. 返回主菜单")
        choice = self._read_choice(["0", "1", "2", "3", "4", "5"])
        if choice == "1":
            self._new_battle("gomoku")
        elif choice == "2":
            self._new_battle("xiangqi")
        elif choice == "3":
            self.manage_players()
        elif choice == "4":
            self.board_style_menu()
        elif choice == "5":
            self.clear_all_data()

    def _new_battle(self, game_type):
        player1 = self._choose_player("先手方（五子棋黑 / 象棋红）")
        if player1 is None:
            return
        player2 = self._choose_player("后手方（五子棋白 / 象棋黑）", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._build_game(game_type, player1, player2)
        game.play()
        if not game.finished and game.game_id is not None:
            print("对局已暂停，进度已保存，可在“继续对局”中恢复。")

    def manage_players(self):
        while True:
            print("\n-- 玩家管理 --")
            print("1. 创建玩家 (Create)")
            print("2. 删除玩家 (Delete)")
            print("3. 查看玩家列表 (List)")
            print("0. 返回")
            choice = self._read_choice(["0", "1", "2", "3"])
            if choice == "0":
                return
            if choice == "1":
                self._create_player_interactive()
            elif choice == "2":
                raw = input("请输入要删除的玩家编号: ").strip()
                if not raw.isdigit():
                    print("输入无效，请输入玩家编号。")
                elif self.players.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家编号。")
            else:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家档案。")
                for player in players:
                    print(f"  {player.player_id}. {player.name}")

    def board_style_menu(self):
        current = self.config.get_board_style()
        print(f"\n当前棋盘风格：{STYLE_NAMES.get(current, current)}")
        print("1. 紧凑 (compact)")
        print("2. 标准 (standard)")
        print("3. 扩展 (expanded)")
        print("0. 返回")
        choice = self._read_choice(["0", "1", "2", "3"])
        if choice == "0":
            return
        style = BOARD_STYLES[int(choice) - 1]
        if self.config.set_board_style(style):
            print(f"棋盘风格已切换为：{STYLE_NAMES[style]}")
        else:
            print("切换失败。")

    def clear_all_data(self):
        print("警告：此操作将清空所有对局、玩家数据和设置，并恢复默认状态。")
        if input("输入 YES 确认清空: ").strip() != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_defaults()
        print("系统数据已清空，已恢复默认状态。")

    # ----- continue battle -----
    def continue_battle(self):
        ongoing = self.db.list_games(status=STATUS_ONGOING)
        if not ongoing:
            print("没有未完成的对局。")
            return
        names = self._name_map()
        print("\n未完成对局：")
        for index, record in enumerate(ongoing, start=1):
            p1 = names.get(record["player1_id"], f"玩家{record['player1_id']}")
            p2 = names.get(record["player2_id"], f"玩家{record['player2_id']}")
            print(f"{index}. [{GAME_TYPE_NAMES[record['game_type']]}] 对局#{record['game_id']} "
                  f"{p1} vs {p2}  手数:{record['total_moves']}  "
                  f"开始:{format_time(record['start_time'])}")
        raw = input("选择要恢复的对局编号（b 返回）: ").strip().lower()
        if raw == "b":
            return
        if not raw.isdigit() or not (1 <= int(raw) <= len(ongoing)):
            print("输入无效，请输入列表中的编号。")
            return
        record = ongoing[int(raw) - 1]
        game = self._build_game(
            record["game_type"],
            self._load_player(record["player1_id"]),
            self._load_player(record["player2_id"]),
        )
        try:
            game.resume(record["game_id"], record["move_sequence"])
        except ValueError as exc:
            print(f"对局恢复失败：{exc}")
            return
        print("对局已恢复。")
        game.play()
        if not game.finished:
            print("对局已暂停，进度已保存。")

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局数据。")
            return
        names = self._name_map()
        print(f"\n{'ID':>4} {'类型':<8} {'玩家一':<10} {'玩家二':<10} {'开始时间':<19} "
              f"{'结束时间':<19} {'手数':>4} {'胜者':<10} {'状态':<8} 关键走法(前5手)")
        for game in games:
            p1 = names.get(game["player1_id"], f"玩家{game['player1_id']}")
            p2 = names.get(game["player2_id"], f"玩家{game['player2_id']}")
            winner = "-"
            if game["winner_id"] is not None:
                winner = names.get(game["winner_id"], f"玩家{game['winner_id']}")
            key_moves = ";".join(game["move_sequence"].split(";")[:5]) or "-"
            print(f"{game['game_id']:>4} {GAME_TYPE_NAMES[game['game_type']]:<8} {p1:<10} {p2:<10} "
                  f"{format_time(game['start_time']):<19} {format_time(game['end_time']):<19} "
                  f"{game['total_moves']:>4} {winner:<10} {game['status']:<8} {key_moves}")

    # ----- analysis -----
    def analysis_center(self):
        print("\n-- 数据分析中心 --")
        print("1. 近7日对局活跃度排名 (Activity Ranking)")
        print("2. 胜率统计 (Win Rate)")
        print("3. 开局热力图与高频走法 (Opening Heatmap & Sequences)")
        print("4. 导出分析报告 CSV (Export CSV)")
        print("0. 返回主菜单")
        choice = self._read_choice(["0", "1", "2", "3", "4"])
        if choice == "1":
            self._show_activity()
        elif choice == "2":
            self._show_win_rates()
        elif choice == "3":
            self._show_heatmap()
        elif choice == "4":
            self._export_csv()

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日内没有对局记录。")
            return
        print("\n近7日对局频率排名：")
        print(f"{'排名':>4}  {'玩家':<16} {'场次':>6}")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"{rank:>4}  {name:<16} {count:>6}")

    def _show_win_rates(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家档案。")
            return
        for player in players:
            print(f"  {player.player_id}. {player.name}")
        raw = input("输入要统计的玩家编号（b 返回）: ").strip().lower()
        if raw == "b" or not raw.isdigit():
            return
        pid = int(raw)
        if self.players.get_player(pid) is None:
            print("未找到该玩家编号。")
            return
        type_raw = input("游戏类型：1 五子棋，2 中国象棋，回车 全部: ").strip()
        game_type = {"1": "gomoku", "2": "xiangqi"}.get(type_raw)
        print(f"总胜率：{self.analytics.get_win_rate(pid, game_type):.1%}")
        for period in ("weekly", "monthly"):
            data = self.analytics.get_win_rate_by_period(pid, period, game_type)
            label = "按周" if period == "weekly" else "按月"
            if data:
                print(f"{label}胜率：")
                for key, rate in data.items():
                    print(f"  {key}: {rate:.1%}")
        levels = self.analytics.get_win_rate_by_opponent_level(pid, game_type)
        level_names = {"novice": "新手", "intermediate": "进阶", "advanced": "高手"}
        if levels:
            print("按对手水平胜率：")
            for level, rate in levels.items():
                print(f"  {level_names.get(level, level)}: {rate:.1%}")
        if not any([data for data in [self.analytics.get_win_rate_by_period(pid, "weekly", game_type)]]):
            print("暂无已完成对局。")

    def _show_heatmap(self):
        print(self.analytics.render_heatmap("gomoku"))
        sequences = self.analytics.mine_frequent_sequences("gomoku", min_support=2, top_k=10)
        print("\n五子棋开局高频走法序列（支持度 >= 2 局）：")
        if not sequences:
            print("  (暂无满足条件的序列)")
        for seq, support in sequences:
            print(f"  {' -> '.join(seq)}  (支持度 {support})")
        sequences = self.analytics.mine_frequent_sequences("xiangqi", min_support=2, top_k=10)
        print("\n象棋开局高频走法序列（支持度 >= 2 局）：")
        if not sequences:
            print("  (暂无满足条件的序列)")
        for seq, support in sequences:
            print(f"  {' -> '.join(seq)}  (支持度 {support})")

    def _export_csv(self):
        raw = input(f"导出路径（回车默认 {DEFAULT_EXPORT_PATH}）: ").strip()
        path = raw or DEFAULT_EXPORT_PATH
        try:
            self.analytics.export_csv(path, days=7)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"分析报告已导出：{path}")
