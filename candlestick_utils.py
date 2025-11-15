"""
Module for generating candlestick chart data from portfolio assets
"""
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import streamlit as st
import hashlib
import json
from yfinance_config import yfinance_session

yf.set_tz_cache_location("/tmp/yfinance_cache")

@st.cache_data(ttl=300)  # Cache for 5 minutes
def get_candlestick_data_cached(ticker, period="1y", interval="1d"):
    """Cached version of get_candlestick_data"""
    return get_candlestick_data(ticker, period, interval)

@st.cache_data(ttl=300)  # Cache for 5 minutes
def get_portfolio_data_cached(assets_hash, period="1y", interval="1d"):
    """Cached version of portfolio candlestick data (raw data only)"""
    # This will be called with a hash of assets, then reconstructed
    # We'll implement the actual caching in the main function
    return None

class ChartSeries:
    def __init__(self, chart_type, data=None, options=None, price_scale=None):
        self.type = chart_type
        self.data = data or []
        self.options = options or {}
        self.price_scale = price_scale

def vwap(data, period=14):
    """
    Calculate Volume Weighted Average Price (VWAP)
    """
    vwap_data = []
    cumulative_volume = 0
    cumulative_vp = 0  # Volume * Price

    for candle in data:
        typical_price = (candle['high'] + candle['low'] + candle['close']) / 3
        volume = candle.get('volume', 1)  # Default to 1 if volume not provided

        cumulative_volume += volume
        cumulative_vp += typical_price * volume

        vwap = cumulative_vp / cumulative_volume if cumulative_volume != 0 else typical_price

        vwap_data.append({
            "time": candle['time'],
            "value": vwap
        })

    return ChartSeries('Line', vwap_data, {
        'color': 'rgba(255, 193, 7, 0.8)',
        'lineWidth': 2,
        'crosshairMarkerVisible': True
    })

def sma(data, period=14):
    """
    Calculate Simple Moving Average (SMA)
    """
    sma_data = []
    prices = []

    for candle in data:
        prices.append(candle['close'])
        if len(prices) > period:
            prices.pop(0)
        sma = sum(prices) / len(prices)

        sma_data.append({
            "time": candle['time'],
            "value": sma
        })

    return ChartSeries('Line', sma_data, {
        'color': 'rgba(76, 175, 80, 0.8)',
        'lineWidth': 1.5,
        'crosshairMarkerVisible': True
    })


def ema(data, period=14):
    """
    Calculate Exponential Moving Average (EMA)
    """
    ema_data = []
    k = 2 / (period + 1)
    ema = data[0]['close']  # Start EMA with the first close price

    for candle in data:
        ema = candle['close'] * k + ema * (1 - k)
        ema_data.append({
            "time": candle['time'],
            "value": ema
        })

    return ChartSeries('Line', ema_data, {
        'color': 'rgba(63, 81, 181, 0.8)',
        'lineWidth': 1.5,
        'crosshairMarkerVisible': True
    })

def wma(data, period=14):
    """
    Calculate Weighted Moving Average (WMA)
    """
    wma_data = []
    weights = list(range(1, period + 1))
    weight_sum = sum(weights)
    prices = []

    for candle in data:
        prices.append(candle['close'])
        if len(prices) > period:
            prices.pop(0)
        if len(prices) == period:
            wma = sum(p * w for p, w in zip(prices, weights)) / weight_sum
        else:
            wma = sum(prices) / len(prices)  # Fallback to simple average

        wma_data.append({
            "time": candle['time'],
            "value": wma
        })

    return ChartSeries('Line', wma_data, {
        'color': 'rgba(233, 30, 99, 0.8)',
        'lineWidth': 1.5,
        'crosshairMarkerVisible': True
    })


def _calculate_ema_values(values, period):
    """Helper function to calculate EMA values from a list of numbers"""
    if not values or period < 1:
        return []
    
    k = 2 / (period + 1)
    ema = values[0]
    ema_values = [ema]
    
    for value in values[1:]:
        ema = value * k + ema * (1 - k)
        ema_values.append(ema)
    
    return ema_values


def macd(data, short_period=12, long_period=26, signal_period=9):
    """
    Calculate Moving Average Convergence Divergence (MACD)
    """
    closes = [float(d['close']) for d in data]
    
    ema_short = _calculate_ema_values(closes, short_period)
    ema_long = _calculate_ema_values(closes, long_period)
    
    macd_line = [short - long for short, long in zip(ema_short, ema_long)]
    signal_line = _calculate_ema_values(macd_line, signal_period)
    histogram = [m - s for m, s in zip(macd_line, signal_line)]
    
    return {
        'macd': ChartSeries('Line', [{'time': d['time'], 'value': m} for d, m in zip(data, macd_line)], {
            'color': 'rgba(41, 98, 255, 0.8)',
            'lineWidth': 1.5,
            'crosshairMarkerVisible': True
        }),
        'signal': ChartSeries('Line', [{'time': d['time'], 'value': s} for d, s in zip(data, signal_line)], {
            'color': 'rgba(255, 109, 0, 0.8)',
            'lineWidth': 1.5,
            'crosshairMarkerVisible': True
        }),
        'histogram': ChartSeries('Histogram', [{'time': d['time'], 'value': h} for d, h in zip(data, histogram)], {
            'color': 'rgba(38, 166, 154, 0.5)',
            'lineWidth': 1
        })
    }


def rsi(data, period=14):
    """
    Calculate Relative Strength Index (RSI)
    """
    rsi_data = []
    gains = []
    losses = []

    for i in range(1, len(data)):
        change = data[i]['close'] - data[i - 1]['close']
        gains.append(max(0, change))
        losses.append(max(0, -change))

        if i >= period:
            avg_gain = sum(gains[-period:]) / period
            avg_loss = sum(losses[-period:]) / period

            rs = avg_gain / avg_loss if avg_loss != 0 else 0
            rsi = 100 - (100 / (1 + rs))

            rsi_data.append({
                "time": data[i]['time'],
                "value": rsi
            })

    return ChartSeries('Line', rsi_data, {
        'color': 'rgba(255, 152, 0, 0.8)',
        'lineWidth': 1.5,
        'crosshairMarkerVisible': True
    })

def bollanger_bands(data, period=20, num_std_dev=2):
    """
    Calculate Bollinger Bands
    Returns upper band, middle band, and lower band as separate ChartSeries
    """
    upper_data = []
    middle_data = []
    lower_data = []
    prices = []

    for candle in data:
        prices.append(candle['close'])
        if len(prices) > period:
            prices.pop(0)
        if len(prices) == period:
            sma_value = sum(prices) / period
            variance = sum((p - sma_value) ** 2 for p in prices) / period
            std_dev = variance ** 0.5

            upper_band = sma_value + (num_std_dev * std_dev)
            lower_band = sma_value - (num_std_dev * std_dev)

            upper_data.append({
                "time": candle['time'],
                "value": upper_band * 25.0
            })
            middle_data.append({
                "time": candle['time'],
                "value": sma_value * 25.0
            })
            lower_data.append({
                "time": candle['time'],
                "value": lower_band * 25.0
            })

    return {
        'upper': ChartSeries('Line', upper_data, {
            'color': 'rgba(211, 211, 211, 0.6)',
            'lineWidth': 1,
            'lineStyle': 2  # Dashed line
        }),
        'middle': ChartSeries('Line', middle_data, {
            'color': 'rgba(255, 193, 7, 0.8)',
            'lineWidth': 1.5,
            'crosshairMarkerVisible': True
        }),
        'lower': ChartSeries('Line', lower_data, {
            'color': 'rgba(211, 211, 211, 0.6)',
            'lineWidth': 1,
            'lineStyle': 2  # Dashed line
        })
    }


def volume_profile(data, period=30):
    """
    Calculate Volume Profile - shows price level with highest volume as a line
    Groups data into periods and finds the price with maximum volume in each period
    """
    profile_data = []
    
    for i in range(0, len(data)-period, period):
        price_volume = {}
        
        # Accumulate volume at each price level for this period
        for candle in data[i:i+period]:
            price = round(candle['close'], 1)
            volume = candle.get('volume', 1)
            if price in price_volume:
                price_volume[price] += volume
            else:
                price_volume[price] = volume
        
        # Find the price level with highest volume
        if price_volume:
            max_volume_price = max(price_volume, key=price_volume.get)
            
            # Add this price level for the entire period
            for j in range(i, min(i+period, len(data))):
                profile_data.append({
                    "time": data[j]['time'],
                    "value": max_volume_price
                })
    
    return ChartSeries('Line', profile_data, {
        'color': 'rgba(144, 202, 249, 0.8)',
        'lineWidth': 2,
        'lineStyle': 1,  # Solid line
        'crosshairMarkerVisible': True
    })


def time_profile(data, period=30):
    """
    Calculate Time Profile - shows price level where price spent most time
    Groups data into periods and finds the price that appears most frequently
    """
    profile_data = []
    
    for i in range(0, len(data)-period, period):
        price_count = {}
        
        # Count how many times each price appears in this period
        for candle in data[i:i+period]:
            price = round(candle['close'], 1)
            if price in price_count:
                price_count[price] += 1
            else:
                price_count[price] = 1
        
        # Find the price level that appears most frequently
        if price_count:
            max_time_price = max(price_count, key=price_count.get)
            
            # Add this price level for the entire period
            for j in range(i, min(i+period, len(data))):
                profile_data.append({
                    "time": data[j]['time'],
                    "value": max_time_price
                })
    
    return ChartSeries('Line', profile_data, {
        'color': 'rgba(129, 199, 132, 0.8)',
        'lineWidth': 2,
        'lineStyle': 1,  # Solid line
        'crosshairMarkerVisible': True
    })

def clean_closes(data):
    """
    Find price levels that were never broken through (clear levels)
    Returns horizontal lines showing support/resistance levels that held
    """
    if not data or len(data) < 2:
        print("Clean closes: Not enough data")
        return {}
    
    # Find significant price levels - use high and low as potential levels
    price_levels = set()
    for candle in data:
        price_levels.add(round(candle['high'], 2))
        price_levels.add(round(candle['low'], 2))
        price_levels.add(round(candle['close'], 2))
    
    print(f"Clean closes: Analyzing {len(price_levels)} price levels from {len(data)} candles")
    
    # For each price level, check if it was never broken through
    clear_levels = []
    
    # Sort price levels for better processing
    sorted_levels = sorted(price_levels)
    
    for price_level in sorted_levels:
        was_broken = False
        touches = 0
        near_touches = 0
        
        # Check if price went through this level or just touched it
        for candle in data:
            high = candle['high']
            low = candle['low']
            close = candle['close']
            
            # Define tolerance for "touching" (0.5% of price level)
            tolerance = price_level * 0.005
            
            # Count direct touches (price reached within tolerance)
            if abs(high - price_level) <= tolerance or abs(low - price_level) <= tolerance:
                touches += 1
            
            # Count near misses (price came close but didn't quite touch)
            if abs(close - price_level) <= tolerance * 2:
                near_touches += 1
            
            # If a candle clearly crosses through this level (with tolerance)
            if low < price_level - tolerance and high > price_level + tolerance:
                was_broken = True
                break
        
        # A clear level is one that was touched/approached multiple times but never broken
        # Require at least 2 touches or 3 near touches
        if not was_broken and (touches >= 2 or near_touches >= 3):
            significance = touches * 2 + near_touches  # Weight actual touches more
            clear_levels.append((price_level, touches, near_touches, significance))
    
    print(f"Clean closes: Found {len(clear_levels)} potential clear levels")
    
    if not clear_levels:
        print("Clean closes: No clear levels found, returning empty dict")
        return {}
    
    # Filter out levels that are too close to each other (within 2% of each other)
    filtered_levels = []
    for level, touches, near_touches, sig in clear_levels:
        too_close = False
        for existing_level, _, _, existing_sig in filtered_levels:
            if abs(level - existing_level) / level < 0.02:  # Within 2%
                # Keep the more significant level
                if sig <= existing_sig:
                    too_close = True
                    break
        
        if not too_close:
            filtered_levels.append((level, touches, near_touches, sig))
    
    # Sort by significance and take top 10
    filtered_levels_sorted = sorted(filtered_levels, key=lambda x: x[3], reverse=True)[:10]
    
    print(f"Clean closes: Displaying top {len(filtered_levels_sorted)} levels after filtering")
    
    if not filtered_levels_sorted:
        print("Clean closes: No levels after filtering, returning empty dict")
        return {}
    
    # Return multiple horizontal lines as a dictionary
    lines = {}
    colors = [
        'rgba(255, 87, 34, 0.8)',   # Deep Orange
        'rgba(233, 30, 99, 0.8)',   # Pink
        'rgba(156, 39, 176, 0.8)',  # Purple
        'rgba(103, 58, 183, 0.8)',  # Deep Purple
        'rgba(63, 81, 181, 0.8)'    # Indigo
    ]
    
    for idx, (level, touches, near_touches, sig) in enumerate(filtered_levels_sorted):
        line_data = []
        for candle in data:
            line_data.append({
                "time": candle['time'],
                "value": level
            })
        
        lines[f'level_{idx}'] = ChartSeries('Line', line_data, {
            'color': colors[idx % len(colors)],
            'lineWidth': 2,
            'lineStyle': 2,  # Dashed
            'crosshairMarkerVisible': False,
            'title': f'S/R ${level:.2f} ({touches}t/{near_touches}n)'
        })
        print(f"Clean closes: Level {idx}: ${level:.2f} - {touches} touches, {near_touches} near")
    
    return lines

def get_candlestick_data(ticker, period="1y", interval="1d"):
    try:
        data = yf.download(ticker, period=period, interval=interval, progress=False, session=yfinance_session, auto_adjust=True)
        
        if data.empty:
            return []
        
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


def create_performance_area(candlestick_data, reference_price):
    if not candlestick_data or not reference_price:
        return None
    
    line_data = []
    for candle in candlestick_data:
        line_data.append({
            "time": candle['time'],
            "value": float(reference_price)
        })
    
    current_value = candlestick_data[-1]['close'] if candlestick_data else reference_price
    is_positive = current_value >= reference_price
    
    color_config = {
        "color": 'rgba(100, 100, 100, 0.8)' if is_positive else 'rgba(100, 100, 100, 0.8)',
        "lineWidth": 2,
        "lineStyle": 2,
        "crosshairMarkerVisible": False,
        "lastValueVisible": True,
        "priceLineVisible": False
    }
    
    return ChartSeries('Line', line_data, color_config)


def build_chart_series(candlestick_data, additional_series=None):
    series = []
    
    if candlestick_data:
        series.append({
            "type": 'Candlestick',
            "data": candlestick_data,
            "options": {
                "upColor": '#26a69a',
                "downColor": '#ef5350',
                "borderVisible": False,
                "wickUpColor": '#26a69a',
                "wickDownColor": '#ef5350'
            }
        })
    
    if additional_series:
        for chart_series in additional_series:
            series_dict = {
                "type": chart_series.type,
                "data": chart_series.data,
                "options": chart_series.options
            }
            if chart_series.price_scale:
                series_dict["priceScale"] = chart_series.price_scale
            series.append(series_dict)
    
    return series


def get_portfolio_value_candlestick(assets_data, period="1y", interval="1d", additional_series=None, include_performance_area=True):
    """
    Get portfolio-wide candlestick chart with optional indicators.
    
    Args:
        assets_data: List of asset dictionaries
        period: Time period
        interval: Candle interval
        additional_series: List of ChartSeries to add (pre-calculated indicators)
        include_performance_area: Whether to show total purchase price reference line
    
    Returns:
        Chart series data ready for rendering
    """
    try:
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
        else:
            start_date = end_date - timedelta(days=10000)

        
        all_data = {}
        total_purchase_value = 0
        
        for asset in assets_data:
            ticker = asset.get('ticker')
            quantity = asset.get('quantity', 0)
            purchase_price = asset.get('purchase_price', 0)
            
            if not ticker or quantity == 0:
                continue
            
            total_purchase_value += purchase_price * quantity
            
            try:
                hist = yf.download(ticker, start=start_date, end=end_date, interval=interval, progress=False, session=yfinance_session, auto_adjust=True)
                
                if hist.empty:
                    continue
                
                for idx, row in hist.iterrows():
                    date_key = idx.strftime("%Y-%m-%d %H:%M:%S") if interval == "4h" else idx.strftime("%Y-%m-%d")
                    if date_key not in all_data:
                        all_data[date_key] = {
                            'open': [], 'high': [], 'low': [], 'close': [], 'volume': [], 'date': idx
                        }
                    
                    quantity_float = float(quantity)
                    all_data[date_key]['open'].append(float(row['Open']) * quantity_float)
                    all_data[date_key]['high'].append(float(row['High']) * quantity_float)
                    all_data[date_key]['low'].append(float(row['Low']) * quantity_float)
                    all_data[date_key]['close'].append(float(row['Close']) * quantity_float)
                    all_data[date_key]['volume'].append(float(row['Volume']))
            
            except Exception as e:
                print(f"Warning: Could not fetch data for {ticker}: {e}")
                continue
        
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
        
        if include_performance_area and candlestick_data and total_purchase_value > 0:
            perf_area = create_performance_area(candlestick_data, total_purchase_value)
            if perf_area:
                if additional_series is None:
                    additional_series = []
                additional_series.insert(0, perf_area)
        
        return build_chart_series(candlestick_data, additional_series)
    
    except Exception as e:
        print(f"Error calculating portfolio value: {e}")
        import traceback
        traceback.print_exc()
        return []


def get_individual_asset_candlestick(asset, period="1y", interval="1d", additional_series=None, include_performance_area=True, candlestick_data=None):
    """
    Get candlestick chart for individual asset with optional indicators.
    
    Args:
        asset: Asset dictionary
        period: Time period
        interval: Candle interval
        additional_series: List of ChartSeries to add (pre-calculated indicators)
        include_performance_area: Whether to show purchase price reference line
        candlestick_data: Pre-fetched candlestick data (optional, to avoid double fetching)
    
    Returns:
        Chart series data ready for rendering
    """
    ticker = asset.get('ticker')
    quantity = float(asset.get('quantity', 1))
    purchase_price = float(asset.get('purchase_price', 0))
    
    try:
        # Use provided data or fetch it
        if candlestick_data is None:
            candlestick_data = get_candlestick_data_cached(ticker, period, interval)
        
        weighted_data = []
        for candle in candlestick_data:
            weighted_data.append({
                "time": candle['time'],
                "open": float(candle['open']),
                "high": float(candle['high']),
                "low": float(candle['low']),
                "close": float(candle['close']),
            })
        
        if include_performance_area and weighted_data:
            reference_value = purchase_price * quantity
            perf_area = create_performance_area(weighted_data, reference_value)
            if perf_area:
                if additional_series is None:
                    additional_series = []
                additional_series.insert(0, perf_area)
        
        return build_chart_series(weighted_data, additional_series)
    
    except Exception as e:
        print(f"Error getting candlestick data for {ticker}: {e}")
        return []


def get_indicators(candlestick_data, indicator_list=None):
    """
    Get multiple indicators for the candlestick data.
    
    Args:
        candlestick_data: List of candlestick data points
        indicator_list: List of indicator names to calculate
                       e.g. ["SMA", "EMA", "VWAP", "RSI", "MACD"]
    
    Returns:
        List of ChartSeries objects ready to be added to chart
    """
    if not indicator_list:
        return []
    
    indicators = []
    
    for indicator in indicator_list:
        try:
            indicator_upper = indicator.upper()
            
            if indicator_upper == "SMA":
                indicators.append(sma(candlestick_data, period=14))
            elif indicator_upper == "EMA":
                indicators.append(ema(candlestick_data, period=14))
            elif indicator_upper == "WMA":
                indicators.append(wma(candlestick_data, period=14))
            elif indicator_upper == "VWAP":
                indicators.append(vwap(candlestick_data, period=14))
            elif indicator_upper == "RSI":
                indicators.append(rsi(candlestick_data, period=14))
            elif indicator_upper == "MACD":
                macd_result = macd(candlestick_data)
                indicators.append(macd_result['macd'])
                indicators.append(macd_result['signal'])
                indicators.append(macd_result['histogram'])
            elif indicator_upper == "BOLLINGER BANDS":
                bb_result = bollanger_bands(candlestick_data, period=20)
                indicators.append(bb_result['upper'])
                indicators.append(bb_result['middle'])
                indicators.append(bb_result['lower'])
            elif indicator_upper == "VOLUME PROFILE":
                indicators.append(volume_profile(candlestick_data, period=60))
            elif indicator_upper == "TIME PROFILE":
                indicators.append(time_profile(candlestick_data, period=60))
            elif indicator_upper == "CLEAN CLOSES":
                clean_result = clean_closes(candlestick_data)
                # clean_closes returns a dict of multiple lines
                if isinstance(clean_result, dict):
                    for level_series in clean_result.values():
                        indicators.append(level_series)
                elif isinstance(clean_result, ChartSeries):
                    indicators.append(clean_result)
            
        except Exception as e:
            print(f"Error calculating indicator {indicator}: {e}")
    
    return indicators
