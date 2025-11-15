import curl_cffi
curl_cffi.requests.Session(impersonate="chrome")
from asset import Asset, News
import yfinance as yf
import pandas as pd
import random
import datetime
import os

today = datetime.date.today()
start_date = today - datetime.timedelta(days=364)

PATH = "trainData/data.csv"

def get_tickers_from_indices():
    """Get tickers from multiple market indices using yfinance"""
    all_tickers = set()
    
    # List of index tickers that contain component information
    indices = [
        "^GSPC",  # S&P 500
        "^DJI",   # Dow Jones Industrial Average
        "^IXIC",  # NASDAQ Composite
        "^RUT",   # Russell 2000
    ]
    
    # Try to get tickers from each index
    for index in indices:
        try:
            ticker_obj = yf.Ticker(index)
            # Some indices have a 'components' attribute or we can try info
            if hasattr(ticker_obj, 'components'):
                components = ticker_obj.components
                if components:
                    all_tickers.update(components)
        except Exception as e:
            print(f"Could not get components from {index}: {e}")
    
    # Fallback: Use the GitHub S&P 500 list
    if len(all_tickers) < 50:  # If we didn't get enough tickers
        try:
            url = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/master/data/constituents.csv"
            df = pd.read_csv(url)
            all_tickers.update(df['Symbol'].tolist())
            print("Using S&P 500 list from GitHub as primary source")
        except Exception as e:
            print(f"Error fetching S&P 500 list: {e}")
    
    # Additional popular indices tickers (manual list as backup)
    additional_tickers = [
        # Tech giants
        "AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA", "NFLX",
        # Financial
        "JPM", "BAC", "WFC", "GS", "MS", "C",
        # Healthcare
        "JNJ", "UNH", "PFE", "ABBV", "MRK", "TMO",
        # Consumer
        "WMT", "HD", "MCD", "NKE", "SBUX", "TGT",
        # Industrial
        "BA", "CAT", "GE", "MMM", "HON", "UPS"
    ]
    all_tickers.update(additional_tickers)
    
    return list(all_tickers)

def get_random_ticker_from_indices(date: datetime.date, n: int = 16):
    """
    Get random tickers from various market indices
    
    Args:
        date: The reference date for historical data
        n: Number of random tickers to select
    
    Returns:
        DataFrame with ticker data including features (X) and targets (Y)
    """
    all_tickers = get_tickers_from_indices()
    
    # Clean tickers (remove any special characters)
    all_tickers = [ticker.strip().strip('$') for ticker in all_tickers]
    
    print(f"Total tickers available: {len(all_tickers)}")
    
    # Randomly select n tickers
    selected_tickers = set()
    random.shuffle(all_tickers)
    
    for ticker in all_tickers:
        if len(selected_tickers) >= n:
            break
        selected_tickers.add(ticker)
    
    data_list = []

    for ticker in selected_tickers:
        try:
            # Get previous 30 days closing prices
            price_data = yf.Ticker(ticker).history(
                start=date - datetime.timedelta(days=30), 
                end=date, 
                interval="1d"
            )
            if price_data.empty:
                continue
                
            closing_prices = price_data['Close'].pct_change().dropna().tolist()
            volumes = price_data['Volume'].pct_change().dropna().tolist()

            # Get weekly data (12 weeks)
            weekly_data = yf.Ticker(ticker).history(
                start=date - datetime.timedelta(weeks=12), 
                end=date, 
                interval="1wk"
            )
            weekly_closing_prices = weekly_data['Close'].pct_change().dropna().tolist()

            # Get monthly data (12 months)
            monthly_data = yf.Ticker(ticker).history(
                start=date - datetime.timedelta(days=365), 
                end=date, 
                interval="1mo"
            )
            monthly_closing_prices = monthly_data['Close'].pct_change().dropna().tolist()

            # Get future price changes for targets (Y)
            future_day_close = yf.Ticker(ticker).history(
                start=date, 
                end=date + datetime.timedelta(days=2), 
                interval="1d"
            )
            future_day_close_pct = future_day_close['Close'].pct_change().dropna().tolist()

            future_week_close = yf.Ticker(ticker).history(
                start=date, 
                end=date + datetime.timedelta(weeks=1, days=1), 
                interval="1d"
            )
            future_week_close_pct = future_week_close['Close'].pct_change().dropna().tolist()

            future_month_close = yf.Ticker(ticker).history(
                start=date, 
                end=date + datetime.timedelta(days=31), 
                interval="1d"
            )
            future_month_close_pct = future_month_close['Close'].pct_change().dropna().tolist()

            future_year_close = yf.Ticker(ticker).history(
                start=date, 
                end=date + datetime.timedelta(days=366), 
                interval="1d"
            )
            future_year_close_pct = future_year_close['Close'].pct_change().dropna().tolist()

            # Combine all features into X
            X = closing_prices + volumes + weekly_closing_prices + monthly_closing_prices
            
            # Combine all targets into Y
            Y = [
                future_day_close_pct[0] if future_day_close_pct else None,
                future_week_close_pct[-1] if future_week_close_pct else None,
                future_month_close_pct[-1] if future_month_close_pct else None,
                future_year_close_pct[-1] if future_year_close_pct else None
            ]

            # Skip if any target is missing
            if None in Y:
                continue

            data_list.append({
                "ticker": ticker,
                "date": date.isoformat(),
                "X": str(X),  # Convert list to string for CSV storage
                "Y": str(Y),  # Convert list to string for CSV storage
                "X_length": len(X),
                "Y_length": len(Y)
            })
        except Exception as e:
            print(f"Error processing {ticker}: {e}")
            continue
    
    df = pd.DataFrame(data_list)
    return df

if __name__ == "__main__":
    # Create directory if it doesn't exist
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    
    while start_date < today:
        print(f"\nCollecting data for date: {start_date}")
        df = get_random_ticker_from_indices(start_date, 32)
        
        if not df.empty:
            # Append to csv
            file_exists = os.path.exists(PATH)
            df.to_csv(PATH, mode='a', header=not file_exists, index=False)
            print(f"Data for {start_date} collected and saved. ({len(df)} samples)")
        else:
            print(f"No data collected for {start_date}")
            
        start_date += datetime.timedelta(days=1)
    
    print("\n Data collection complete!")