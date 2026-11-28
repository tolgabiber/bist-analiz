import numpy as np
import pandas as pd


def ma_cross_backtest(df: pd.DataFrame, fast: int = 50, slow: int = 200, initial_capital: float = 100.0) -> dict:
    data = df[["Close"]].copy().dropna()
    data["ma_fast"] = data["Close"].rolling(fast).mean()
    data["ma_slow"] = data["Close"].rolling(slow).mean()
    data["signal"] = (data["ma_fast"] > data["ma_slow"]).astype(int)
    data["position"] = data["signal"].shift(1).fillna(0)

    data["ret"] = data["Close"].pct_change().fillna(0)
    data["strategy_ret"] = data["ret"] * data["position"]

    data["equity_strategy"] = initial_capital * (1 + data["strategy_ret"]).cumprod()
    data["equity_buy_hold"] = initial_capital * (1 + data["ret"]).cumprod()

    trades = data["signal"].diff().fillna(0)
    entries = trades[trades == 1].index
    exits = trades[trades == -1].index
    trade_count = int(len(entries))

    wins = 0
    checked = 0
    for e in entries:
        possible_exits = exits[exits > e]
        if len(possible_exits) == 0:
            continue
        x = possible_exits[0]
        entry_price = data.loc[e, "Close"]
        exit_price = data.loc[x, "Close"]
        checked += 1
        if exit_price > entry_price:
            wins += 1

    win_rate = (wins / checked * 100) if checked > 0 else 0.0

    strategy_total = float((data["equity_strategy"].iloc[-1] / initial_capital - 1) * 100)
    buy_hold_total = float((data["equity_buy_hold"].iloc[-1] / initial_capital - 1) * 100)

    roll_max = data["equity_strategy"].cummax()
    drawdown = data["equity_strategy"] / roll_max - 1
    max_dd = float(drawdown.min() * 100)

    return {
        "data": data,
        "strategy_total_return": strategy_total,
        "buy_hold_total_return": buy_hold_total,
        "max_drawdown": max_dd,
        "trade_count": trade_count,
        "win_rate": win_rate,
    }
