from datetime import datetime, timedelta
import time
import threading
import subprocess
import sys
from db_manager import DatabaseManager, archive_old_news
from asset import Asset

PERIOD = 360
NEWS_RETENTION_DAYS = 2
LAST_ARCHIVE_DATE = None


def update_assets_loop(assets, db_manager, fetch_news: bool = True):
    """Update the list of Asset objects and optionally fetch and save news.

    Parameters:
        assets: list of Asset objects
        db_manager: DatabaseManager instance
        fetch_news: whether to fetch news and save it to the DB. If False, update only prices/metrics
    """
    for asset in assets:
        try:
            if fetch_news:
                asset.update()
            else:
                # Update asset values without fetching news
                asset.update_without_news()
            
            db_asset = db_manager.get_asset_by_ticker(asset.ticker)
            if db_asset:
                db_manager.update_asset(
                    db_asset['id'],
                    past_year_performance=asset.pastYearPerformance,
                    past_5year_performance=asset.past5YearPerformance,
                    sector=asset.sector,
                    region=asset.region,
                    top10_holdings=asset.top10_holdings
                )
                
                if fetch_news:
                    for news in asset.news:
                        db_manager.save_news(news, db_asset['id'])
            
        except Exception as e:
            print(f" Error updating {asset.ticker}: {e}")


def check_and_archive_news():
    global LAST_ARCHIVE_DATE
    today = datetime.now().date()
    
    if LAST_ARCHIVE_DATE is None or LAST_ARCHIVE_DATE < today:
        print(f"Running daily news archival at {datetime.now()}")
        try:
            archive_old_news(days_to_keep=NEWS_RETENTION_DAYS)
            LAST_ARCHIVE_DATE = today
        except Exception as e:
            print(f"Error archiving news: {e}")
        
def update_loop():
    time.sleep(60*60)
    while True:
        try:
            start = datetime.now()

            check_and_archive_news()

            db_manager = DatabaseManager('portfolio.db')
            assets_data = db_manager.get_all_assets()
            assets_objects = []
            for asset_dict in assets_data:
                asset_obj = Asset(
                    ticker=asset_dict['ticker'],
                    isin=asset_dict['isin'],
                    purchase_price=asset_dict['purchase_price'],
                    quantity=asset_dict['quantity'],
                    date=asset_dict['date'],
                    exchange=asset_dict['exchange'],
                    currency=asset_dict.get('currency', 'USD')
                )
                assets_objects.append(asset_obj)

            update_assets_loop(assets_objects, db_manager)
            end = datetime.now()
            elapsed = (end - start).total_seconds()
            sleep_time = max(0, PERIOD * 60 - elapsed)
            print(f"Sleeping for {sleep_time} seconds...")
            time.sleep(sleep_time)
        except Exception as e:
            print(f"Error in update loop: {e}")
            time.sleep(60)


if __name__ == "__main__":
    # Thread 1: Launch Streamlit frontend
    def run_streamlit():
        """Run Streamlit frontend in a separate thread."""
        print("Starting Streamlit frontend on port 4321...")
        subprocess.run([
            sys.executable, "-m", "streamlit", "run", "frontEnd.py"], cwd=".")
    
    # Thread 2: Run periodic update loop
    def run_update_loop():
        """Run periodic update loop in a separate thread."""
        print("Starting periodic update loop...")
        update_loop()
    
    # Create threads
    streamlit_thread = threading.Thread(target=run_streamlit, daemon=False)
    update_thread = threading.Thread(target=run_update_loop, daemon=False)
    
    # Start both threads
    streamlit_thread.start()
    update_thread.start()
    
    # Wait for both threads to complete
    streamlit_thread.join()
    update_thread.join()
    


    
