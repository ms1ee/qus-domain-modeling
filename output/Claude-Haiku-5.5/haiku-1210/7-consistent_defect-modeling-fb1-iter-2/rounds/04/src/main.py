"""Entry point: command-line menu for board battles and battle data statistics."""

import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import Player, PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_STYLES

DB_FILE_NAME = "battle_data.db"
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
MAIN_MENU = """
==================== 棋类对战与数据统计系统 ====================
1. 开始新对局 (Start New Battle)
2. 继续对局 (Continue Battle)
3. 查看历史数据 (View Historical Data)
4. 数据分析中心 (Data Analysis Center)
5. 退出系统 (Exit System)
==============================================================="""
BATTLE_MENU = """
--- 开始新对局 / 系统配置 ---
1. 五子棋 (Gomoku)
2. 中国象棋 (Chinese Chess)
3. 玩家管理 (Player Profiles)
4. 棋盘显示样式 (Board Style)
5. 清空所有数据 (Clear All Data)
0. 返回主菜单"""
ANALYSIS_MENU = """
--- 数据分析中心 ---
1. 7日对战频率排行 (Activity Ranking)
2. 胜率统计 (Win Rate)
3. 开局热力图与走法序列挖掘 (Opening Heatmap & Sequences)
4. 导出 CSV (Export CSV)
0. 返回主菜单"""


def ask(prompt=""):
    return input(prompt).strip()


def ask_index(prompt, valid):
    """Ask until the user enters one of the valid integer options."""
    valid = set(valid)
    while True:
        text = ask(prompt)
        if text.isdigit() and int(text) in valid:
            return int(text)
        print("输入无效，请输入菜单中的数字选项。")


def fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class App:
    def __init__(self, db_path):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager()
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    def close(self):
        self.db.close()

    def _name_of(self, player_id):
        player = self.players.get_player(player_id)
        return player.name if player else f"{player_id}(已删除)"

    # ---------------------------------------------------------- main loop
    def run(self):
        self._check_unfinished()
        while True:
            print(MAIN_MENU)
            choice = ask_index("请选择功能编号: ", range(1, 6))
            if choice == 1:
                self.start_battle_menu()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_menu()
            else:
                print("感谢使用，再见！")
                return

    def _check_unfinished(self):
        count = len(self.db.get_unfinished_games())
        if count:
            print(f"提示：检测到 {count} 场未完成的对局（可能因异常退出），可在“继续对局”中恢复。")

    # ------------------------------------------------------- new battle
    def start_battle_menu(self):
        while True:
            print(BATTLE_MENU)
            choice = ask_index("请选择: ", range(0, 6))
            if choice == 0:
                return
            if choice in (1, 2):
                self.start_new_battle("gomoku" if choice == 1 else "xiangqi")
            elif choice == 3:
                self.player_menu()
            elif choice == 4:
                self.style_menu()
            elif choice == 5:
                self.clear_all_data()

    def _pick_player(self, label, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"--- 选择{label} ---")
            if not players:
                print("  (暂无玩家)")
            for p in players:
                print(f"  {p.player_id}  {p.name}")
            print("  输入玩家ID选择；输入 new 创建新玩家；输入 0 取消")
            text = ask("> ")
            if text == "0":
                return None
            if text.lower() == "new":
                player = self.players.create_player(ask("请输入新玩家名称(1-20字符): "))
                if player is None:
                    print("名称无效（不能为空，最长20字符）。")
                    continue
                print(f"已创建玩家 {player.name}，ID: {player.player_id}")
                return player
            player = self.players.get_player(text.upper())
            if player is None:
                print("未找到该玩家ID。")
                continue
            if exclude_id is not None and player.player_id == exclude_id:
                print("不能选择同一位玩家。")
                continue
            return player

    def start_new_battle(self, game_type):
        p1 = self._pick_player("第一位玩家（先手）")
        if p1 is None:
            return
        p2 = self._pick_player("第二位玩家", exclude_id=p1.player_id)
        if p2 is None:
            return
        game = GAME_CLASSES[game_type](p1, p2, self.db, self.config)
        game.run()

    # ---------------------------------------------------- continue battle
    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            print("没有未完成的对局。")
            return
        print("--- 未完成的对局 ---")
        for i, g in enumerate(games, start=1):
            moves = len(self.db.get_moves(g["game_id"]))
            print(f"{i}. [{GAME_NAMES.get(g['game_type'], g['game_type'])}] "
                  f"{self._name_of(g['player1_id'])} vs {self._name_of(g['player2_id'])}  "
                  f"开始于 {fmt_time(g['start_time'])}  已记录 {moves} 步")
        print("0. 返回")
        idx = ask_index("请选择对局编号: ", range(0, len(games) + 1))
        if idx == 0:
            return
        row = games[idx - 1]
        game_class = GAME_CLASSES.get(row["game_type"])
        if game_class is None:
            print("无法识别的对局类型。")
            return
        p1 = self.players.get_player(row["player1_id"]) or Player(row["player1_id"], "未知玩家")
        p2 = self.players.get_player(row["player2_id"]) or Player(row["player2_id"], "未知玩家")
        game = game_class(p1, p2, self.db, self.config)
        game.restore(row, self.db.get_moves(row["game_id"]))
        print(f"已恢复对局，共 {len(game.records)} 步。")
        game.run()

    # ------------------------------------------------------------ history
    def view_history(self):
        rows = self.db.get_battle_history()
        if not rows:
            print("暂无对战记录。")
            return
        print(f"{'对局ID':<10}{'类型':<8}{'红/黑或黑/白':<24}{'开始时间':<21}{'结束时间':<21}"
              f"{'步数':>6}  {'结果':<22}{'状态':<10}")
        for r in rows:
            players = f"{r['player1_name'] or r['player1_id']} vs {r['player2_name'] or r['player2_id']}"
            print(f"{r['game_id'][:8]:<10}{GAME_NAMES.get(r['game_type'], r['game_type']):<8}"
                  f"{players[:22]:<24}{fmt_time(r['start_time']):<21}{fmt_time(r['end_time']):<21}"
                  f"{r['total_moves']:>6}  {(r['victory_result'] or '-'):<22}{r['status']:<10}")
        print(f"共 {len(rows)} 条记录")

    # ----------------------------------------------------------- settings
    def player_menu(self):
        while True:
            print("--- 玩家管理 ---")
            for p in self.players.list_players():
                print(f"  {p.player_id}  {p.name}")
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = ask_index("请选择: ", range(0, 3))
            if choice == 0:
                return
            if choice == 1:
                player = self.players.create_player(ask("玩家名称: "))
                print(f"已创建 {player.name}，ID: {player.player_id}" if player else "名称无效。")
            else:
                pid = ask("请输入要删除的玩家ID: ").upper()
                print("已删除。" if self.players.delete_player(pid) else "未找到该玩家ID。")

    def style_menu(self):
        print("--- 棋盘显示样式 ---")
        print(f"当前样式: {self.config.get_display_style()}")
        print("1. compact(紧凑)  2. standard(标准)  3. expanded(扩展)  0. 返回")
        choice = ask_index("请选择: ", range(0, 4))
        if choice == 0:
            return
        style = DISPLAY_STYLES[choice - 1]
        print("样式已切换为 " + style if self.config.set_display_style(style) else "保存失败。")

    def clear_all_data(self):
        if ask("警告：将清空所有对战数据与玩家，并恢复默认设置。输入 YES 确认: ") != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空并恢复默认状态。")

    # ----------------------------------------------------------- analysis
    def analysis_menu(self):
        while True:
            print(ANALYSIS_MENU)
            choice = ask_index("请选择: ", range(0, 5))
            if choice == 0:
                return
            if choice == 1:
                self.report_activity()
            elif choice == 2:
                self.report_win_rate()
            elif choice == 3:
                self.report_heatmap()
            else:
                self.report_export()

    def report_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("最近7天没有对战记录。")
            return
        print("--- 最近7天对战频率排行 ---")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"第{rank}名  {name}  对战 {count} 场")

    def _player_for_report(self):
        text = ask("请输入玩家ID（留空查看全部玩家）: ").upper()
        if not text:
            return self.players.list_players()
        player = self.players.get_player(text)
        if player is None:
            print("未找到该玩家ID。")
            return []
        return [player]

    def report_win_rate(self):
        for p in self._player_for_report():
            print(f"=== {p.name} ({p.player_id}) 胜率统计 ===")
            print(f"  总体胜率: {self.analytics.get_win_rate(p.player_id):.1%}")
            for gt, label in GAME_NAMES.items():
                print(f"  {label}胜率: {self.analytics.get_win_rate(p.player_id, gt):.1%}")
            for period, label in (("weekly", "周"), ("monthly", "月")):
                stats = self.analytics.get_win_rate_by_period(p.player_id, period)
                for key, rate in stats.items():
                    print(f"  {label}度 {key}: {rate:.1%}")
            for level, rate in self.analytics.get_win_rate_by_opponent_level(p.player_id).items():
                print(f"  对手等级 Lv.{level}: {rate:.1%}")

    def _pick_game_type(self):
        print("1. 五子棋  2. 中国象棋")
        return "gomoku" if ask_index("请选择类型: ", (1, 2)) == 1 else "xiangqi"

    def report_heatmap(self):
        game_type = self._pick_game_type()
        print(self.analytics.render_heatmap(game_type))
        patterns = self.analytics.mine_move_sequences(game_type)
        print("--- 高频走法序列 (support >= 2) ---")
        if not patterns:
            print("暂无满足条件的序列。")
        for seq, sup in patterns[:20]:
            print(f"  [{sup}] {seq}")

    def report_export(self):
        path = ask("导出文件路径(默认 battle_analysis.csv): ") or "battle_analysis.csv"
        game_type = self._pick_game_type()
        try:
            written = self.analytics.export_csv(path, game_type)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"已导出到 {written}")


def main():
    app = App(os.path.join(os.getcwd(), DB_FILE_NAME))
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")
    finally:
        app.close()


if __name__ == "__main__":
    main()
