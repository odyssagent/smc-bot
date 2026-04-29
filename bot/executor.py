"""
Ostium SDK wrapper — identical pattern to trading_bot_v2.
"""
import logging
from config import OSTIUM_PAIR_INDICES, OSTIUM_PRICE_FEEDS, STRATEGY

logger = logging.getLogger(__name__)


class OstiumExecutor:
    def __init__(self, private_key: str, rpc_url: str, use_testnet: bool = False):
        try:
            from ostium_python_sdk import OstiumSDK, NetworkConfig
        except ImportError as exc:
            raise ImportError("pip install ostium-python-sdk web3") from exc

        config = NetworkConfig.testnet() if use_testnet else NetworkConfig.mainnet()
        self.sdk = OstiumSDK(config, private_key, rpc_url, verbose=False)
        self.sdk.ostium.set_slippage_percentage(STRATEGY["slippage_pct"])
        logger.info("OstiumExecutor (%s)", "testnet" if use_testnet else "mainnet")

    async def get_current_price(self, symbol_key: str) -> tuple:
        asset, quote = OSTIUM_PRICE_FEEDS[symbol_key]
        result = await self.sdk.price.get_price(asset, quote)
        price   = float(result[0])
        is_open = bool(result[1]) if len(result) > 1 else True
        return price, is_open

    async def place_trade(
        self,
        symbol_key: str,
        direction: str,
        collateral_usdc: float = None,
        leverage: int = None,
        stop_price: float = 0.0,
        target_price: float = 0.0,
        entry_price: float = 0.0,
    ) -> dict:
        collateral  = collateral_usdc or STRATEGY["default_collateral_usdc"]
        lev         = leverage or STRATEGY["default_leverage"]
        pair_index  = OSTIUM_PAIR_INDICES[symbol_key]

        trade_params = {
            "asset_type": pair_index,
            "isBuy":      direction == "LONG",
            "collateral": int(collateral * 1e6),
            "leverage":   lev,
            "open_price": entry_price,
            "sl":         stop_price,
            "tp":         target_price,
        }

        logger.info(
            "Placing %s %s | collateral=%.0f USDC | lev=%dx | entry=%.5f | sl=%.5f | tp=%.5f",
            direction, symbol_key, collateral, lev, entry_price, stop_price, target_price,
        )
        return await self.sdk.ostium.perform_trade(trade_params, at_price=entry_price)

    async def get_open_trades(self, wallet_address: str) -> list:
        trades = await self.sdk.subgraph.get_open_trades(wallet_address)
        return trades or []

    async def close_trade(self, pair_id: int, trade_index: int) -> dict:
        return await self.sdk.ostium.close_trade(pair_id, trade_index)
