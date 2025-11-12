"""
Module for generating candlestick chart data from portfolio assets
"""
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import streamlit as st


class ChartSeries:
    """
    Wrapper for lightweight-charts series configuration.
    
    Args:
        chart_type: Chart type - 'Candlestick', 'Line', 'Area', 'Histogram', 'Bar', 'Baseline'
        data: List of data points. Format depends on chart type:
            - Candlestick/Bar: [{"time": timestamp, "open": float, "high": float, "low": float, "close": float}]
            - Line/Area/Baseline: [{"time": timestamp, "value": float}]
            - Histogram: [{"time": timestamp, "value": float, "color": "optional"}]
        options: Dict of series options (colors, line widths, etc.)
        price_scale: Optional dict for price scale configuration
    
    Example:
        area = ChartSeries('Area', area_data, {
            'topColor': 'rgba(38, 166, 154, 0.15)',
            'bottomColor': 'rgba(38, 166, 154, 0.05)',
            'lineColor': 'rgba(38, 166, 154, 0.4)',
            'lineWidth': 1
        })
    """
    def __init__(self, chart_type, data, options=None, price_scale=None):
        self.type = chart_type
        self.data = data
        self.options = options or {}
        self.price_scale = price_scale

def get_candlestick_data(ticker, period="1y", interval="1d"):
    try:
        data = yf.download(ticker, period=period, interval=interval, progress=False)
        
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
                hist = yf.download(ticker, start=start_date, end=end_date, interval=interval, progress=False)
                
                if hist.empty:
                    continue
                
                for idx, row in hist.iterrows():
                    date_key = idx.strftime("%Y-%m-%d %H:%M:%S") if interval == "4h" else idx.strftime("%Y-%m-%d")
                    if date_key not in all_data:
                        all_data[date_key] = {
                            'open': [], 'high': [], 'low': [], 'close': [], 'date': idx
                        }
                    
                    quantity_float = float(quantity)
                    all_data[date_key]['open'].append(float(row['Open']) * quantity_float)
                    all_data[date_key]['high'].append(float(row['High']) * quantity_float)
                    all_data[date_key]['low'].append(float(row['Low']) * quantity_float)
                    all_data[date_key]['close'].append(float(row['Close']) * quantity_float)
            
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


def get_individual_asset_candlestick(asset, period="1y", interval="1d", additional_series=None, include_performance_area=True):
    ticker = asset.get('ticker')
    quantity = float(asset.get('quantity', 1))
    purchase_price = float(asset.get('purchase_price', 0))

    st.write("---")
    
    try:
        candlestick_data = get_candlestick_data(ticker, period, interval)
        
        weighted_data = []
        for candle in candlestick_data:
            weighted_data.append({
                "time": candle['time'],
                "open": float(candle['open'] * quantity),
                "high": float(candle['high'] * quantity),
                "low": float(candle['low'] * quantity),
                "close": float(candle['close'] * quantity),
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
