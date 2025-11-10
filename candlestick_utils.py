"""
Module for generating candlestick chart data from portfolio assets
"""
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta


def get_candlestick_data(ticker, period="1y", interval="1d"):
    """
    Fetch OHLC data from yfinance for a ticker and format it for candlestick chart.
    
    Args:
        ticker: Stock ticker symbol
        period: Period to fetch data for (e.g., "1mo", "3mo", "6mo", "1y", "5y", "10y", "ytd", "max")
        interval: Candle interval (e.g., "1d", "5d", "1wk", "1mo", "4h")
    
    Returns:
        List of candlestick data points formatted for streamlit-lightweight-charts
    """
    try:
        # Fetch historical data
        data = yf.download(ticker, period=period, interval=interval, progress=False)
        
        if data.empty:
            return []
        
        # Format data for candlestick chart
        candlestick_data = []
        for idx, row in data.iterrows():
            timestamp = int(idx.timestamp())
            candlestick_data.append({
                "time": timestamp,
                "open": float(row['Open']),
                "high": float(row['High']),
                "low": float(row['Low']),
                "close": float(row['Close']),
            })
        
        return candlestick_data
    
    except Exception as e:
        print(f"Error fetching data for {ticker}: {e}")
        return []


def get_portfolio_value_candlestick(assets_data, period="1y", interval="1d"):
    """
    Calculate portfolio value over time and format as candlestick data.
    
    Args:
        assets_data: List of asset dictionaries from database
        period: Period to fetch data for
        interval: Candle interval
    
    Returns:
        List of candlestick data points for portfolio value
    """
    try:
        # Create a date range based on period
        end_date = datetime.now()
        if period == "1mo":
            start_date = end_date - timedelta(days=30)
        elif period == "3mo":
            start_date = end_date - timedelta(days=90)
        elif period == "6mo":
            start_date = end_date - timedelta(days=180)
        elif period == "1y":
            start_date = end_date - timedelta(days=365)
        elif period == "2y":
            start_date = end_date - timedelta(days=730)
        elif period == "5y":
            start_date = end_date - timedelta(days=1825)
        elif period == "10y":
            start_date = end_date - timedelta(days=3650)
        elif period == "ytd":
            start_date = datetime(end_date.year, 1, 1)
        else:  # max
            start_date = end_date - timedelta(days=10000)
        
        # Collect all historical data for all assets
        all_data = {}
        
        for asset in assets_data:
            ticker = asset.get('ticker')
            quantity = asset.get('quantity', 0)
            
            if not ticker or quantity == 0:
                continue
            
            try:
                hist = yf.download(ticker, start=start_date, end=end_date, interval=interval, progress=False)
                
                if hist.empty:
                    continue
                
                for idx, row in hist.iterrows():
                    date_key = idx.strftime("%Y-%m-%d %H:%M:%S") if interval == "4h" else idx.strftime("%Y-%m-%d")
                    if date_key not in all_data:
                        all_data[date_key] = {
                            'open': [], 'high': [], 'low': [], 'close': [], 'date': idx
                        }
                    
                    # Asset position values
                    quantity_float = float(quantity)
                    all_data[date_key]['open'].append(float(row['Open']) * quantity_float)
                    all_data[date_key]['high'].append(float(row['High']) * quantity_float)
                    all_data[date_key]['low'].append(float(row['Low']) * quantity_float)
                    all_data[date_key]['close'].append(float(row['Close']) * quantity_float)
            
            except Exception as e:
                print(f"Warning: Could not fetch data for {ticker}: {e}")
                continue
        
        # Calculate OHLC for portfolio (sum of all assets at each time point)
        candlestick_data = []
        sorted_dates = sorted(all_data.keys())
        
        for date_key in sorted_dates:
            date_obj = all_data[date_key]['date']
            opens = all_data[date_key]['open']
            highs = all_data[date_key]['high']
            lows = all_data[date_key]['low']
            closes = all_data[date_key]['close']
            
            if not closes:
                continue
            
            timestamp = int(date_obj.timestamp())
            
            # Sum across all assets for portfolio OHLC
            portfolio_open = float(sum(opens))
            portfolio_high = float(sum(highs))
            portfolio_low = float(sum(lows))
            portfolio_close = float(sum(closes))
            
            candlestick_data.append({
                "time": timestamp,
                "open": portfolio_open,
                "high": portfolio_high,
                "low": portfolio_low,
                "close": portfolio_close,
            })
        
        return candlestick_data
    
    except Exception as e:
        print(f"Error calculating portfolio value: {e}")
        import traceback
        traceback.print_exc()
        return []


def get_individual_asset_candlestick(asset, period="1y", interval="1d"):
    """
    Get candlestick data for an individual asset weighted by quantity.
    
    Args:
        asset: Asset dictionary from database
        period: Period to fetch data for
        interval: Candle interval
    
    Returns:
        List of candlestick data points weighted by asset quantity
    """
    ticker = asset.get('ticker')
    quantity = float(asset.get('quantity', 1))
    purchase_price = float(asset.get('purchase_price', 0))
    
    try:
        candlestick_data = get_candlestick_data(ticker, period, interval)
        
        # Weight by quantity for position value
        weighted_data = []
        for candle in candlestick_data:
            weighted_data.append({
                "time": candle['time'],
                "open": float(candle['open'] * quantity),
                "high": float(candle['high'] * quantity),
                "low": float(candle['low'] * quantity),
                "close": float(candle['close'] * quantity),
            })
        
        return weighted_data
    
    except Exception as e:
        print(f"Error getting candlestick data for {ticker}: {e}")
        return []
