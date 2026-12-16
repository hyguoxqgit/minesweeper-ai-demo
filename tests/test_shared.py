"""共享棋盘模式测试：轮流模式与合作模式。"""

from src.game import CellState, GameState, SharedBoard, SharedMode, SharedWinner


def _reveal_all_non_mines(shared: SharedBoard, start_player: int = 1) -> None:
    """揭开所有非雷格（用于快速制造胜利）。

    轮流模式：自动根据当前玩家交替操作。
    合作模式：始终用 start_player。
    """
    for r in range(shared.board.rows):
        for c in range(shared.board.cols):
            cell = shared.board.cell(r, c)
            if not cell.is_mine and cell.state is CellState.COVERED:
                player = (
                    shared.current_player
                    if shared.mode is SharedMode.TURN_BASED
                    else start_player
                )
                shared.reveal(player, r, c)
            if shared.is_over:
                return


# ---------------- 轮流模式 ----------------


def test_turn_based_switches_player_after_action():
    """轮流模式：玩家 1 操作后，当前玩家应切到 2。"""
    shared = SharedBoard(10, 10, 15, SharedMode.TURN_BASED, seed=1)
    assert shared.current_player == 1

    # 玩家 1 揭开安全格
    shared.reveal(1, 0, 0)
    assert shared.current_player == 2


def test_turn_based_wrong_player_operation_ignored():
    """轮流模式：非当前玩家的操作被忽略，回合不切换。"""
    shared = SharedBoard(10, 10, 15, SharedMode.TURN_BASED, seed=1)
    shared.reveal(2, 0, 0)  # 玩家 2 抢先，应被忽略
    assert shared.current_player == 1
    assert shared.board.cell(0, 0).state is CellState.COVERED


def test_turn_based_winner_is_last_active_player():
    """轮流模式：最后一次有效操作的玩家获胜。"""
    shared = SharedBoard(10, 10, 15, SharedMode.TURN_BASED, seed=1)
    # 玩家 1 先操作（自动触发首击布雷）
    shared.reveal(1, 0, 0)
    # 自动根据当前玩家交替揭开所有非雷格
    _reveal_all_non_mines(shared)

    assert shared.is_over
    # 最后一次有效操作的玩家获胜
    assert shared.result.winner in (SharedWinner.PLAYER_1, SharedWinner.PLAYER_2)
    assert shared.result.reason == "last_move"


def test_turn_based_bust_punishes_operator():
    """轮流模式：踩雷者所在方输，对方获胜。"""
    shared = SharedBoard(10, 10, 15, SharedMode.TURN_BASED, seed=1)
    # 玩家 1 操作
    shared.reveal(1, 0, 0)
    # 玩家 2 踩雷
    mine = next(
        (r, c)
        for r in range(shared.board.rows)
        for c in range(shared.board.cols)
        if shared.board.cell(r, c).is_mine
    )
    shared.reveal(2, *mine)

    assert shared.is_over
    assert shared.result.winner is SharedWinner.PLAYER_1  # 玩家 2 踩雷，玩家 1 胜
    assert shared.result.reason == "busted"


# ---------------- 合作模式 ----------------


def test_coop_any_player_can_operate():
    """合作模式：任意玩家都可操作同一棋盘。"""
    shared = SharedBoard(10, 10, 15, SharedMode.COOP, seed=1)
    shared.reveal(1, 0, 0)
    shared.reveal(2, 1, 1)  # 玩家 2 也能操作，不被忽略
    assert shared.board.cell(0, 0).state is CellState.REVEALED
    # 合作模式没有回合切换
    assert shared.current_player == 1


def test_coop_both_can_win_together():
    """合作模式：清完即共同胜利。"""
    shared = SharedBoard(10, 10, 15, SharedMode.COOP, seed=1)
    _reveal_all_non_mines(shared, start_player=1)

    assert shared.is_over
    assert shared.result.winner is SharedWinner.COOP
    assert shared.result.reason == "coop_won"


def test_coop_bust_is_draw():
    """合作模式：踩雷共同失败，没有赢家。"""
    shared = SharedBoard(10, 10, 15, SharedMode.COOP, seed=1)
    # 先首击触发布雷
    shared.reveal(1, 0, 0)
    mine = next(
        (r, c)
        for r in range(shared.board.rows)
        for c in range(shared.board.cols)
        if shared.board.cell(r, c).is_mine
    )
    shared.reveal(1, *mine)

    assert shared.is_over
    assert shared.result.winner is SharedWinner.DRAW
    assert shared.result.reason == "busted"
