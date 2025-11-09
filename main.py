def update_assets_loop(assets, db_manager):
    for asset in assets:
        try:
            asset.update()
            
            # Update in database
            # Find the asset ID from database by ticker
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
        

    