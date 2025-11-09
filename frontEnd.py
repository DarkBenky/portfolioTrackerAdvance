import streamlit as st
from asset import Asset
from db_manager import DatabaseManager
from main import update_assets_loop



st.set_page_config(page_title="Portfolio Tracker", layout="wide")

def main():
    dbManager = DatabaseManager("portfolio.db")
    assets_data = dbManager.get_all_assets()

    if st.button("Update Assets Data"):
        # Convert database dictionaries to Asset objects
        assets_objects = []
        for asset_dict in assets_data:
            asset_obj = Asset(
                ticker=asset_dict['ticker'],
                isin=asset_dict['isin'],
                purchase_price=asset_dict['purchase_price'],
                quantity=asset_dict['quantity'],
                date=asset_dict['date'],
                exchange=asset_dict['exchange']
            )
            assets_objects.append(asset_obj)
        
        update_assets_loop(assets=assets_objects, db_manager=dbManager)
        assets_data = dbManager.get_all_assets()  # Refresh data after update

    st.write(assets_data)


if __name__ == "__main__":
    main()
