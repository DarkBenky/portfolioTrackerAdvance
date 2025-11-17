import yfinance as yf
import plotly.graph_objects as go
from datetime import datetime, timedelta
import pandas as pd

STEP = 1.5

def round_to_x(x, step=1.5):
    return step * round(x / step)

def generate_heatmap(ticker, period="1y", interval="1d"):
    """
    Generate heatmap showing volume distribution at different price levels within each candle.
    Fetches intraday data to see where volume occurred inside each daily/weekly/monthly candle.
    """
    interval_map = {
        "4h": "5m",    # For 4-hour candles, use 5-min data
        "1d": "5m",    # For daily candles, use 5-min data
        "5d": "15m",   # For 5-day candles, use 15-min data
        "1wk": "30m",  # For weekly candles, use 30-min data
        "1mo": "1h",   # For monthly candles, use 1-hour data
        "3mo": "1d"    # For 3-month candles, use daily data
    }
    
    sub_interval = interval_map.get(interval, "15m")
    
    # Fetch the detailed intraday data
    print(f"Fetching {sub_interval} data for {ticker}...")
    
    # Determine how far back we can fetch based on sub_interval limitations
    # yfinance limitations: 1m=7d, 2m=60d, 5m=60d, 15m=60d, 30m=60d, 60m=730d, 1d=max
    if sub_interval in ["1m", "2m", "5m"]:
        fetch_period = min_period(period, "60d")
    elif sub_interval in ["15m", "30m"]:
        fetch_period = min_period(period, "60d")
    elif sub_interval in ["1h", "60m"]:
        fetch_period = min_period(period, "730d")
    else:
        fetch_period = period
    
    intraday_df = yf.Ticker(ticker).history(period=fetch_period, interval=sub_interval, prepost=True)
    
    if intraday_df.empty:
        return None
    
    print(f"Fetched {len(intraday_df)} {sub_interval} candles")
    
    # Group intraday data into the desired interval bins
    bins = {}
    
    for idx, row in intraday_df.iterrows():
        # Determine which bin this belongs to
        if interval == "4h":
            bin_key = idx.strftime('%Y-%m-%d %H:00')
        elif interval == "1d":
            bin_key = idx.strftime('%Y-%m-%d')
        elif interval == "5d":
            bin_key = idx.strftime('%Y-%m-%d')
        elif interval == "1wk":
            bin_key = idx.strftime('%Y-W%U')
        elif interval == "1mo":
            bin_key = idx.strftime('%Y-%m')
        elif interval == "3mo":
            bin_key = idx.strftime('%Y-Q') + str((idx.month - 1) // 3 + 1)
        else:
            bin_key = idx.strftime('%Y-%m-%d')
        
        if bin_key not in bins:
            bins[bin_key] = []
        
        # Add the price and volume from this intraday candle
        price_level = round_to_x(row['Close'], STEP)
        bins[bin_key].append({
            'price': price_level,
            'volume': row['Volume']
        })
    
    # Aggregate volume by price level for each bin
    clean = {}
    for key, value in bins.items():
        dt = {}
        for item in value:
            p = item['price']
            v = item['volume']
            if p in dt:
                dt[p] += v
            else:
                dt[p] = v
        clean[key] = dt
    
    # Get all unique price levels across all time periods
    all_prices = set()
    for price_dict in clean.values():
        all_prices.update(price_dict.keys())
    all_prices = sorted(all_prices)
    
    # Get all time periods (sorted)
    time_periods = sorted(clean.keys())
    
    # Create matrix for heatmap
    z_data = []
    for price in all_prices:
        row = []
        for period_key in time_periods:
            volume = clean[period_key].get(price, 0)
            row.append(volume)
        z_data.append(row)
    
    # Create the heatmap
    fig = go.Figure(data=go.Heatmap(
        z=z_data,
        x=time_periods,
        y=all_prices,
        colorscale='Hot',
        colorbar=dict(
            title=dict(text="Volume", font=dict(color='white')),
            tickfont=dict(color='white')
        ),
        hoverongaps=False,
        hovertemplate='Date: %{x}<br>Price: $%{y}<br>Volume: %{z:,.0f}<extra></extra>'
    ))
    
    # Update layout
    fig.update_layout(
        title=f'{ticker} - Intraday Volume by Price Level ({sub_interval} data aggregated by {interval})',
        xaxis_title='Time Period',
        yaxis_title='Price Level ($)',
        height=800,
        template='plotly_dark',
        paper_bgcolor="#101826",
        plot_bgcolor='#101826',
        font=dict(color='white'),
        xaxis=dict(
            tickangle=-45,
            tickmode='auto',
            nticks=20,
            gridcolor='#101826'
        ),
        yaxis=dict(
            tickmode='linear',
            tick0=min(all_prices) if all_prices else 0,
            dtick=max(1, (max(all_prices) - min(all_prices)) / 20) if all_prices else 1,
            gridcolor='#101826'
        )
    )
    
    return fig

def min_period(requested, max_allowed):
    """Helper to ensure we don't request more data than available for the interval"""
    period_days = {
        "1d": 1, "5d": 5, "1mo": 30, "3mo": 90, "6mo": 180, "1y": 365, "2y": 730, 
        "5y": 1825, "10y": 3650, "max": 36500, "60d": 60, "730d": 730
    }
    req_days = period_days.get(requested, 365)
    max_days = period_days.get(max_allowed, 60)
    
    if req_days <= max_days:
        return requested
    return max_allowed

if __name__ == "__main__":
    fig = generate_heatmap(ticker="AAPL", period="60d", interval="1d")
    if fig:
        fig.show()