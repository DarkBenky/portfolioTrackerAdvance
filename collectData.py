from asset import Asset, News
import yfinance as yf
import pandas as pd
import random
import datetime
import os

today = datetime.date.today()
start_date = today - datetime.timedelta(days=364)

PATH = "trainData/data.csv"

def get_random_ticker_from_github(date: datetime.date, n: int = 16):
    url = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/master/data/constituents.csv"

    GET Listing of all tickers from S&P 500 STOXX 600 MACSI Word Indices

    df = pd.read_csv(url)
    all_tickers = df['Symbol'].tolist()
    selected_tickers = set()
    while len(selected_tickers) < n:
        selected_tickers.add(random.choice(all_tickers).strip('$'))
    
    data_list = []

    for ticker in selected_tickers:
        try:
            # get previous 30 closing prices
            price_data = yf.Ticker(ticker).history(start=date - datetime.timedelta(days=30), end=date, interval="1d")
            if price_data.empty:
                continue
                
            closing_prices = price_data['Close'].pct_change().dropna().tolist()
            volumes = price_data['Volume'].pct_change().dropna().tolist()

            weekly_data = yf.Ticker(ticker).history(start=date - datetime.timedelta(weeks=12), end=date, interval="1wk")
            weekly_closing_prices = weekly_data['Close'].pct_change().dropna().tolist()

            monthly_data = yf.Ticker(ticker).history(start=date - datetime.timedelta(days=365), end=date, interval="1mo")
            monthly_closing_prices = monthly_data['Close'].pct_change().dropna().tolist()

            # Get future price changes for targets (Y)
            future_day_close = yf.Ticker(ticker).history(start=date, end=date + datetime.timedelta(days=2), interval="1d")
            future_day_close_pct = future_day_close['Close'].pct_change().dropna().tolist()

            future_week_close = yf.Ticker(ticker).history(start=date, end=date + datetime.timedelta(weeks=1, days=1), interval="1d")
            future_week_close_pct = future_week_close['Close'].pct_change().dropna().tolist()

            future_month_close = yf.Ticker(ticker).history(start=date, end=date + datetime.timedelta(days=31), interval="1d")
            future_month_close_pct = future_month_close['Close'].pct_change().dropna().tolist()

            future_year_close = yf.Ticker(ticker).history(start=date, end=date + datetime.timedelta(days=366), interval="1d")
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
        print(f"Collecting data for date: {start_date}")
        df = get_random_ticker_from_github(start_date, 64)
        
        if not df.empty:
            # append to csv
            file_exists = os.path.exists(PATH)
            df.to_csv(PATH, mode='a', header=not file_exists, index=False)
            print(f"Data for {start_date} collected and saved. ({len(df)} samples)")
        else:
            print(f"No data collected for {start_date}")
            
        start_date += datetime.timedelta(days=1)