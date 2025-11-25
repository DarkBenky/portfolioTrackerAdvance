from datetime import datetime, timedelta
import time
import threading
import subprocess
import sys
from db_manager import DatabaseManager
from asset import Asset

PERIOD = 120 #60 min


def update_assets_loop(assets, db_manager):
    for asset in assets:
        try:
            asset.update()
            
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
                
                for news in asset.news:
                    db_manager.save_news(news, db_asset['id'])
            
        except Exception as e:
            print(f" Error updating {asset.ticker}: {e}")
        
def update_loop():
    time.sleep(60*5)  # Initial delay to allow Streamlit to start
    while True:
        start = datetime.now()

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


if __name__ == "__main__":
    # Thread 1: Launch Streamlit frontend
    def run_streamlit():
        """Run Streamlit frontend in a separate thread."""
        print("Starting Streamlit frontend on port 1234...")
        subprocess.run([
            sys.executable, "-m", "streamlit", "run", "frontEnd.py",
            "--server.port=4321",
            "--server.address=0.0.0.0",
            "--logger.level=error"
        ], cwd=".")
    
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
    


    
