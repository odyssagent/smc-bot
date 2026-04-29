#!/usr/bin/env python3
"""SMC Trading Bot — Ostium testnet"""
import argparse, asyncio, logging, os, sys
from dotenv import load_dotenv; load_dotenv()

def main():
    parser = argparse.ArgumentParser(description="SMC Trading Bot")
    parser.add_argument("--testnet", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--intraday", action="store_true", help="Run intraday (H1/M15) strategy")
    args = parser.parse_args()

    log_path = os.path.join(os.path.dirname(__file__), "smc_bot.log")
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        handlers=[logging.FileHandler(log_path), logging.StreamHandler()],
    )

    private_key    = os.getenv("PRIVATE_KEY", "")
    rpc_url        = os.getenv("RPC_URL", "")
    wallet_address = os.getenv("WALLET_ADDRESS", "")
    use_testnet    = args.testnet or os.getenv("OSTIUM_ENV") == "testnet"

    if not private_key or private_key == "0x...":
        print("ERROR: Set PRIVATE_KEY in .env"); sys.exit(1)

    from bot.executor import OstiumExecutor
    from bot.monitor  import MarketMonitor

    executor = OstiumExecutor(private_key, rpc_url, use_testnet=use_testnet)
    monitor  = MarketMonitor(executor, wallet_address, intraday=args.intraday)

    mode = "INTRADAY" if args.intraday else "DAILY"
    print(f"[*] SMC Bot starting ({mode} | {'TESTNET' if use_testnet else 'MAINNET'}) ...")
    asyncio.run(monitor.run())

if __name__ == "__main__":
    main()
