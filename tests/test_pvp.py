"""PvP 竞速测试：同 seed 雷图一致性、胜负判定。"""

import random

from src.game import CellState, GameState, PvpMatch, PvpWinner


def _mine_set(game):
    """提取某局游戏的雷坐标集合。"""
    return {
        (r, c)
        for r in range(game.board.rows)
        for c in range(game.board.cols)
        if game.board.cell(r, c).is_mine
    }


def test_same_seed_produces_identical_mine_layout():
    """同 seed 创建的两个 PvpMatch，雷图必须 100% 一致。"""
    match_a = PvpMatch(10, 10, 15, seed=42)
    match_b = PvpMatch(10, 10, 15, seed=42)

    assert _mine_set(match_a.p1) == _mine_set(match_b.p1)
    assert _mine_set(match_a.p1) == _mine_set(match_a.p2)  # 双方本身雷图也一致


def test_different_seed_produces_different_layout():
    """不同 seed 大概率产生不同雷图。"""
    match_a = PvpMatch(10, 10, 15, seed=1)
    match_b = PvpMatch(10, 10, 15, seed=2)

    # 同 seed 内部 p1 == p2，但不同 seed 之间一般不同
    assert _mine_set(match_a.p1) != _mine_set(match_b.p1)


def test_p1_busted_p2_wins():
    """玩家 1 踩雷，玩家 2 直接获胜。"""
    match = PvpMatch(10, 10, 15, seed=0)

    # 找出 p1 棋盘上的某颗雷（不是中心 3x3，避免与自动首击冲突）
    mine = next(
        (r, c)
        for r in range(match.rows)
        for c in range(match.cols)
        if match.p1.board.cell(r, c).is_mine
    )
    match.p1.reveal(*mine)

    result = match.evaluate()
    assert result is not None
    assert result.winner is PvpWinner.PLAYER_2
    assert result.reason == "p1_busted"


def test_p1_wins_immediately():
    """玩家 1 先清完非雷格，直接获胜（即使 p2 还没结束）。"""
    match = PvpMatch(10, 10, 15, seed=0)

    # 用 p1 揭开所有非雷格
    for r in range(match.rows):
        for c in range(match.cols):
            cell = match.p1.board.cell(r, c)
            if not cell.is_mine and cell.state is CellState.COVERED:
                match.p1.reveal(r, c)
            if match.p1.state is GameState.WON:
                break
        if match.p1.state is GameState.WON:
            break

    assert match.p1.state is GameState.WON
    assert match.p2.state is not GameState.WON  # p2 还没结束

    result = match.evaluate()
    assert result is not None
    assert result.winner is PvpWinner.PLAYER_1


def test_evaluate_returns_none_when_no_one_done():
    """双方都未结束时 evaluate 返回 None。"""
    match = PvpMatch(10, 10, 15, seed=0)
    assert match.evaluate() is None
    assert match.is_over is False


def test_result_cached_after_first_call():
    """第一次 evaluate 得到结果后，再次调用返回同一结果对象。"""
    match = PvpMatch(10, 10, 15, seed=0)

    mine = next(
        (r, c)
        for r in range(match.rows)
        for c in range(match.cols)
        if match.p1.board.cell(r, c).is_mine
    )
    match.p1.reveal(*mine)

    first = match.evaluate()
    second = match.evaluate()
    assert first is second
