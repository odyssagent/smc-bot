#!/usr/bin/env python3
"""Run SMC bot backtest — no live trading."""
import argparse
import logging
import sys
from backtest.engine import BacktestEngine, IntradayBacktestEngine
from config import BACKTEST

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    handlers=[logging.StreamHandler()],
)


def main():
    parser = argparse.ArgumentParser(description="SMC Bot Backtest")
    parser.add_argument("--intraday", action="store_true", help="Run intraday (H1) strategy")
    args = parser.parse_args()

    if args.intraday:
        print("Running INTRADAY backtest (Daily+H4+H1/M15)...\n")
        engine = IntradayBacktestEngine()
    else:
        print("Running DAILY backtest (1d strategy)...\n")
        engine = BacktestEngine()

    results = engine.run()
    print("\n" + engine.summary())

    if not results.empty:
        print("\nPer-symbol breakdown:")
        print(results.to_string(index=False))

    # Save results
    output = "intraday_results.md" if args.intraday else BACKTEST["output_file"]
    with open(output, "w") as f:
        title = "# Intraday SMC Bot Backtest Results\n\n" if args.intraday else "# SMC Bot Backtest Results\n\n"
        f.write(title)
        f.write(engine.summary() + "\n\n")
        if hasattr(engine, "equity_table"):
            f.write(engine.equity_table() + "\n\n")
        if not results.empty:
            f.write(results.to_string(index=False))
    print(f"\nResults saved to {output}")


if __name__ == "__main__":
    main()
