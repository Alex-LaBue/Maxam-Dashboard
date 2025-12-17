"""
Historical Data Provider
Fetches and manages historical market data for backtesting.
"""
import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
import numpy as np
import pandas as pd

from src.core.config import settings
from src.core.redis import redis_client

logger = logging.getLogger(__name__)


class DataProvider:
    """
    Historical data provider for backtesting.
    
    Supports multiple data sources:
    - Internal Market Data Service
    - Binance API
    - Coinbase API
    - CSV files
    """
    
    # Timeframe to milliseconds
    TIMEFRAME_MS = {
        "1m": 60 * 1000,
        "5m": 5 * 60 * 1000,
        "15m": 15 * 60 * 1000,
        "30m": 30 * 60 * 1000,
        "1h": 60 * 60 * 1000,
        "4h": 4 * 60 * 60 * 1000,
        "1d": 24 * 60 * 60 * 1000,
        "1w": 7 * 24 * 60 * 60 * 1000,
    }
    
    # Binance kline limits
    BINANCE_LIMIT = 1000
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
        self.cache_enabled = settings.cache_historical_data
    
    async def start(self):
        """Initialize HTTP session."""
        if not self.session:
            self.session = aiohttp.ClientSession()
    
    async def stop(self):
        """Close HTTP session."""
        if self.session:
            await self.session.close()
            self.session = None
    
    async def get_historical_data(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
        start_date: datetime,
        end_date: datetime,
        use_cache: bool = True,
    ) -> pd.DataFrame:
        """
        Fetch historical OHLCV data.
        
        Args:
            symbol: Trading pair (e.g., "BTCUSDT", "SOL/USD")
            exchange: Exchange name (binance, coinbase, etc.)
            timeframe: Candle timeframe (1m, 5m, 15m, 1h, 4h, 1d)
            start_date: Start datetime
            end_date: End datetime
            use_cache: Whether to use cached data
        
        Returns:
            DataFrame with columns: timestamp, open, high, low, close, volume
        """
        if use_cache and self.cache_enabled:
            cached = await self._get_cached_data(symbol, exchange, timeframe, start_date, end_date)
            if cached is not None:
                logger.info(f"Using cached data for {symbol}")
                return cached
        
        # Normalize symbol format
        symbol = self._normalize_symbol(symbol, exchange)
        
        # Fetch from appropriate source
        if exchange.lower() == "binance":
            data = await self._fetch_binance(symbol, timeframe, start_date, end_date)
        elif exchange.lower() == "coinbase":
            data = await self._fetch_coinbase(symbol, timeframe, start_date, end_date)
        elif exchange.lower() in ["jupiter", "raydium"]:
            data = await self._fetch_from_market_service(symbol, exchange, timeframe, start_date, end_date)
        else:
            # Try internal market data service first
            data = await self._fetch_from_market_service(symbol, exchange, timeframe, start_date, end_date)
        
        if data.empty:
            logger.warning(f"No data found for {symbol} on {exchange}")
            return pd.DataFrame()
        
        # Cache the data
        if self.cache_enabled:
            await self._cache_data(symbol, exchange, timeframe, data)
        
        return data
    
    def _normalize_symbol(self, symbol: str, exchange: str) -> str:
        """Normalize symbol format for exchange."""
        # Remove common separators
        symbol = symbol.upper().replace("/", "").replace("-", "").replace("_", "")
        
        if exchange.lower() == "binance":
            return symbol  # BTCUSDT format
        elif exchange.lower() == "coinbase":
            # Add hyphen for Coinbase (BTC-USD)
            if "USD" in symbol:
                base = symbol.replace("USDT", "").replace("USD", "")
                return f"{base}-USD"
        
        return symbol
    
    async def _fetch_binance(
        self,
        symbol: str,
        timeframe: str,
        start_date: datetime,
        end_date: datetime,
    ) -> pd.DataFrame:
        """Fetch data from Binance API."""
        if not self.session:
            await self.start()
        
        all_data = []
        current_start = int(start_date.timestamp() * 1000)
        end_ms = int(end_date.timestamp() * 1000)
        
        # Map timeframe
        tf_map = {
            "1m": "1m",
            "5m": "5m",
            "15m": "15m",
            "30m": "30m",
            "1h": "1h",
            "4h": "4h",
            "1d": "1d",
            "1w": "1w",
        }
        interval = tf_map.get(timeframe, "1h")
        
        while current_start < end_ms:
            url = "https://api.binance.com/api/v3/klines"
            params = {
                "symbol": symbol,
                "interval": interval,
                "startTime": current_start,
                "endTime": end_ms,
                "limit": self.BINANCE_LIMIT,
            }
            
            try:
                async with self.session.get(url, params=params) as response:
                    if response.status != 200:
                        logger.error(f"Binance API error: {response.status}")
                        break
                    
                    data = await response.json()
                    
                    if not data:
                        break
                    
                    all_data.extend(data)
                    
                    # Move to next batch
                    last_time = data[-1][0]
                    if last_time <= current_start:
                        break
                    current_start = last_time + self.TIMEFRAME_MS.get(timeframe, 60000)
                    
                    # Rate limiting
                    await asyncio.sleep(0.1)
                    
            except Exception as e:
                logger.error(f"Error fetching Binance data: {e}")
                break
        
        if not all_data:
            return pd.DataFrame()
        
        # Convert to DataFrame
        df = pd.DataFrame(all_data, columns=[
            "timestamp", "open", "high", "low", "close", "volume",
            "close_time", "quote_volume", "trades", "taker_buy_base",
            "taker_buy_quote", "ignore"
        ])
        
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        df = df[["timestamp", "open", "high", "low", "close", "volume"]]
        
        # Convert to float
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        
        # Remove duplicates
        df = df.drop_duplicates(subset=["timestamp"]).reset_index(drop=True)
        
        return df
    
    async def _fetch_coinbase(
        self,
        symbol: str,
        timeframe: str,
        start_date: datetime,
        end_date: datetime,
    ) -> pd.DataFrame:
        """Fetch data from Coinbase API."""
        if not self.session:
            await self.start()
        
        all_data = []
        
        # Map timeframe to seconds
        granularity_map = {
            "1m": 60,
            "5m": 300,
            "15m": 900,
            "1h": 3600,
            "4h": 14400,
            "1d": 86400,
        }
        granularity = granularity_map.get(timeframe, 3600)
        
        # Coinbase limits to 300 candles per request
        max_candles = 300
        current_end = end_date
        
        while current_end > start_date:
            current_start = max(
                start_date,
                current_end - timedelta(seconds=granularity * max_candles)
            )
            
            url = f"https://api.exchange.coinbase.com/products/{symbol}/candles"
            params = {
                "start": current_start.isoformat(),
                "end": current_end.isoformat(),
                "granularity": granularity,
            }
            
            try:
                async with self.session.get(url, params=params) as response:
                    if response.status != 200:
                        logger.error(f"Coinbase API error: {response.status}")
                        break
                    
                    data = await response.json()
                    
                    if not data:
                        break
                    
                    all_data.extend(data)
                    current_end = current_start - timedelta(seconds=1)
                    
                    await asyncio.sleep(0.1)
                    
            except Exception as e:
                logger.error(f"Error fetching Coinbase data: {e}")
                break
        
        if not all_data:
            return pd.DataFrame()
        
        # Coinbase returns [time, low, high, open, close, volume]
        df = pd.DataFrame(all_data, columns=[
            "timestamp", "low", "high", "open", "close", "volume"
        ])
        
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s")
        df = df[["timestamp", "open", "high", "low", "close", "volume"]]
        df = df.sort_values("timestamp").reset_index(drop=True)
        
        return df
    
    async def _fetch_from_market_service(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
        start_date: datetime,
        end_date: datetime,
    ) -> pd.DataFrame:
        """Fetch data from internal market data service."""
        if not self.session:
            await self.start()
        
        url = f"{settings.market_data_url}/api/v1/historical"
        params = {
            "symbol": symbol,
            "exchange": exchange,
            "timeframe": timeframe,
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        }
        
        try:
            async with self.session.get(url, params=params) as response:
                if response.status != 200:
                    logger.warning(f"Market data service error: {response.status}")
                    return pd.DataFrame()
                
                data = await response.json()
                
                if not data.get("candles"):
                    return pd.DataFrame()
                
                df = pd.DataFrame(data["candles"])
                df["timestamp"] = pd.to_datetime(df["timestamp"])
                
                return df
                
        except Exception as e:
            logger.error(f"Error fetching from market service: {e}")
            return pd.DataFrame()
    
    async def _get_cached_data(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
        start_date: datetime,
        end_date: datetime,
    ) -> Optional[pd.DataFrame]:
        """Get cached data from Redis."""
        try:
            cached = await redis_client.get_cached_ohlcv(symbol, exchange, timeframe)
            if cached:
                df = pd.DataFrame(cached)
                df["timestamp"] = pd.to_datetime(df["timestamp"])
                
                # Filter to requested range
                mask = (df["timestamp"] >= start_date) & (df["timestamp"] <= end_date)
                df = df[mask]
                
                if not df.empty:
                    return df
        except Exception as e:
            logger.warning(f"Cache read error: {e}")
        
        return None
    
    async def _cache_data(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
        data: pd.DataFrame,
    ):
        """Cache data in Redis."""
        try:
            records = data.to_dict(orient="records")
            # Convert timestamps to strings
            for r in records:
                r["timestamp"] = r["timestamp"].isoformat()
            
            await redis_client.cache_ohlcv(
                symbol, exchange, timeframe, records, ttl=3600
            )
        except Exception as e:
            logger.warning(f"Cache write error: {e}")
    
    async def get_available_symbols(self, exchange: str) -> List[str]:
        """Get list of available symbols for exchange."""
        if not self.session:
            await self.start()
        
        if exchange.lower() == "binance":
            url = "https://api.binance.com/api/v3/exchangeInfo"
            try:
                async with self.session.get(url) as response:
                    data = await response.json()
                    return [s["symbol"] for s in data.get("symbols", []) if s["status"] == "TRADING"]
            except Exception as e:
                logger.error(f"Error fetching Binance symbols: {e}")
        
        return []
    
    async def load_from_csv(
        self,
        file_path: str,
        symbol: str = "",
    ) -> pd.DataFrame:
        """Load historical data from CSV file."""
        try:
            df = pd.read_csv(file_path)
            
            # Try to identify timestamp column
            timestamp_cols = ["timestamp", "time", "date", "datetime", "Date", "Time"]
            ts_col = None
            for col in timestamp_cols:
                if col in df.columns:
                    ts_col = col
                    break
            
            if not ts_col:
                raise ValueError("No timestamp column found")
            
            df["timestamp"] = pd.to_datetime(df[ts_col])
            
            # Standardize column names
            column_map = {
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume",
            }
            df = df.rename(columns=column_map)
            
            # Select required columns
            required = ["timestamp", "open", "high", "low", "close", "volume"]
            df = df[[c for c in required if c in df.columns]]
            
            # Sort by timestamp
            df = df.sort_values("timestamp").reset_index(drop=True)
            
            return df
            
        except Exception as e:
            logger.error(f"Error loading CSV: {e}")
            return pd.DataFrame()
    
    def generate_synthetic_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        timeframe: str = "1h",
        initial_price: float = 100.0,
        volatility: float = 0.02,
        drift: float = 0.0001,
    ) -> pd.DataFrame:
        """Generate synthetic OHLCV data for testing."""
        # Calculate number of bars
        delta = self.TIMEFRAME_MS.get(timeframe, 3600000) / 1000
        total_seconds = (end_date - start_date).total_seconds()
        n_bars = int(total_seconds / delta)
        
        # Generate timestamps
        timestamps = pd.date_range(start=start_date, periods=n_bars, freq=f"{int(delta)}s")
        
        # Generate prices using geometric Brownian motion
        np.random.seed(42)  # For reproducibility
        returns = np.random.normal(drift, volatility, n_bars)
        
        prices = initial_price * np.exp(np.cumsum(returns))
        
        # Generate OHLCV
        data = []
        for i, (ts, price) in enumerate(zip(timestamps, prices)):
            # Add some intrabar variation
            high_var = abs(np.random.normal(0, volatility * 0.5))
            low_var = abs(np.random.normal(0, volatility * 0.5))
            
            open_price = prices[i - 1] if i > 0 else initial_price
            close_price = price
            high_price = max(open_price, close_price) * (1 + high_var)
            low_price = min(open_price, close_price) * (1 - low_var)
            
            # Generate volume
            volume = np.random.exponential(1000000) * (1 + abs(returns[i]) * 10)
            
            data.append({
                "timestamp": ts,
                "open": open_price,
                "high": high_price,
                "low": low_price,
                "close": close_price,
                "volume": volume,
            })
        
        df = pd.DataFrame(data)
        return df


# Global instance
data_provider = DataProvider()
