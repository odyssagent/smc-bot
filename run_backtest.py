#!/usr/bin/env python3
"""Run SMC bot backtest — no live trading."""
import logging
import sys
from backtest.engine import BacktestEngine
from config import BACKTEST

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    handlers=[logging.StreamHandler()],
)

def main():
    engine = BacktestEngine()
    results = engine.run()

    print("\n" + engine.summary())

    if not results.empty:
        print("\nPer-symbol breakdown:")
        print(results.to_string(index=False))

    # Save results
    output = BACKTEST["output_file"]
    with open(output, "w") as f:
        f.write("# SMC Bot Backtest Results\n\n")
        f.write(engine.summary() + "\n\n")
        if not results.empty:
            f.write(results.to_string(index=False))
    print(f"\nResults saved to {output}")

if __name__ == "__main__":
    main()
