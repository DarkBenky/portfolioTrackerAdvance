import sqlite3
import json
from datetime import datetime
from typing import List, Optional, Dict, Any
from asset import Asset, News


class DatabaseManager:
    """Manager class for SQLite database operations for portfolio tracking."""
    
    def __init__(self, db_path: str = "portfolio.db"):
        """Initialize database connection and create tables if they don't exist.
        
        Args:
            db_path: Path to the SQLite database file
        """
        self.db_path = db_path
        self.conn = None
        self.cursor = None
        self._connect()
        self._create_tables()
    
    def _connect(self):
        """Establish connection to the database."""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row  # Enable column access by name
        self.cursor = self.conn.cursor()
    
    def _create_tables(self):
        """Create necessary tables if they don't exist."""
        # Assets table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                ticker TEXT NOT NULL,
                isin TEXT,
                purchase_price REAL NOT NULL,
                quantity REAL NOT NULL,
                date TEXT NOT NULL,
                exchange TEXT,
                etf BOOLEAN,
                sector TEXT,
                region TEXT,
                past_year_performance REAL,
                past_5year_performance REAL,
                top10_holdings TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # News table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS news (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                asset_id INTEGER,
                title TEXT NOT NULL,
                content TEXT,
                summary TEXT,
                author TEXT,
                date_published TEXT,
                sentiment REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (asset_id) REFERENCES assets (id) ON DELETE CASCADE
            )
        ''')
        
        # Create indexes for better query performance
        self.cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_assets_ticker ON assets(ticker)
        ''')
        
        self.cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_news_asset_id ON news(asset_id)
        ''')
        
        self.conn.commit()
    
    def save_asset(self, asset: Asset) -> int:
        """Save an Asset object to the database.
        If an asset with the same ticker already exists, update the quantity
        and calculate weighted average purchase price.
        
        Args:
            asset: Asset object to save
            
        Returns:
            ID of the asset (existing or newly created)
        """
        # Check if asset with same ticker already exists
        existing_asset = self.get_asset_by_ticker(asset.ticker)
        
        if existing_asset:
            # Asset exists - update quantity and recalculate average purchase price
            existing_quantity = existing_asset['quantity']
            existing_price = existing_asset['purchase_price']
            new_quantity = asset.quantity
            new_price = asset.purchase_price
            
            # Calculate weighted average purchase price
            total_quantity = existing_quantity + new_quantity
            weighted_avg_price = ((existing_price * existing_quantity) + (new_price * new_quantity)) / total_quantity
            
            # Update the existing asset
            top10_holdings_json = json.dumps(asset.top10_holdings) if asset.top10_holdings else None
            
            self.cursor.execute('''
                UPDATE assets SET
                    quantity = ?,
                    purchase_price = ?,
                    name = ?,
                    isin = ?,
                    exchange = ?,
                    etf = ?,
                    sector = ?,
                    region = ?,
                    past_year_performance = ?,
                    past_5year_performance = ?,
                    top10_holdings = ?,
                    updated_at = ?
                WHERE id = ?
            ''', (
                total_quantity,
                weighted_avg_price,
                asset.name,
                asset.isin,
                asset.exchange,
                asset.etf,
                asset.sector,
                asset.region,
                asset.pastYearPerformance,
                asset.past5YearPerformance,
                top10_holdings_json,
                datetime.now().isoformat(),
                existing_asset['id']
            ))
            
            asset_id = existing_asset['id']
            
            # Save associated news (new news only)
            for news in asset.news:
                self.save_news(news, asset_id)
            
            self.conn.commit()
            print(f"Updated existing asset {asset.ticker}: quantity {existing_quantity} + {new_quantity} = {total_quantity}, avg price: ${weighted_avg_price:.2f}")
            return asset_id
        else:
            # Asset doesn't exist - create new entry
            top10_holdings_json = json.dumps(asset.top10_holdings) if asset.top10_holdings else None
            
            self.cursor.execute('''
                INSERT INTO assets (
                    name, ticker, isin, purchase_price, quantity, date, exchange,
                    etf, sector, region, past_year_performance, past_5year_performance,
                    top10_holdings
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                asset.name, asset.ticker, asset.isin, asset.purchase_price,
                asset.quantity, asset.date, asset.exchange, asset.etf,
                asset.sector, asset.region, asset.pastYearPerformance,
                asset.past5YearPerformance, top10_holdings_json
            ))
            
            asset_id = self.cursor.lastrowid
            
            # Save associated news
            for news in asset.news:
                self.save_news(news, asset_id)
            
            self.conn.commit()
            print(f"Created new asset {asset.ticker}: quantity {asset.quantity}, price: ${asset.purchase_price:.2f}")
            return asset_id
    
    def save_news(self, news: News, asset_id: Optional[int] = None) -> int:
        """Save a News object to the database.
        
        Args:
            news: News object to save
            asset_id: Optional asset ID to associate the news with
            
        Returns:
            ID of the inserted news
        """
        self.cursor.execute('''
            INSERT INTO news (
                asset_id, title, content, summary, author, date_published, sentiment
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            asset_id, news.title, news.content, news.summary, news.author,
            news.date_published, news.sentiment
        ))
        
        news_id = self.cursor.lastrowid
        self.conn.commit()
        return news_id
    
    def get_asset_by_id(self, asset_id: int) -> Optional[Dict[str, Any]]:
        """Retrieve an asset by its ID.
        
        Args:
            asset_id: ID of the asset to retrieve
            
        Returns:
            Dictionary containing asset data or None if not found
        """
        self.cursor.execute('SELECT * FROM assets WHERE id = ?', (asset_id,))
        row = self.cursor.fetchone()
        
        if row:
            asset_dict = dict(row)
            if asset_dict['top10_holdings']:
                asset_dict['top10_holdings'] = json.loads(asset_dict['top10_holdings'])
            
            # Get associated news
            asset_dict['news'] = self.get_news_by_asset_id(asset_id)
            return asset_dict
        return None
    
    def get_asset_by_ticker(self, ticker: str) -> Optional[Dict[str, Any]]:
        """Retrieve an asset by its ticker symbol.
        
        Args:
            ticker: Ticker symbol of the asset
            
        Returns:
            Dictionary containing asset data or None if not found
        """
        self.cursor.execute('SELECT * FROM assets WHERE ticker = ?', (ticker,))
        row = self.cursor.fetchone()
        
        if row:
            asset_dict = dict(row)
            if asset_dict['top10_holdings']:
                asset_dict['top10_holdings'] = json.loads(asset_dict['top10_holdings'])
            
            # Get associated news
            asset_dict['news'] = self.get_news_by_asset_id(asset_dict['id'])
            return asset_dict
        return None
    
    def get_all_assets(self) -> List[Dict[str, Any]]:
        """Retrieve all assets from the database.
        
        Returns:
            List of dictionaries containing asset data
        """
        self.cursor.execute('SELECT * FROM assets ORDER BY created_at DESC')
        rows = self.cursor.fetchall()
        
        assets = []
        for row in rows:
            asset_dict = dict(row)
            if asset_dict['top10_holdings']:
                asset_dict['top10_holdings'] = json.loads(asset_dict['top10_holdings'])
            
            # Get associated news
            asset_dict['news'] = self.get_news_by_asset_id(asset_dict['id'])
            assets.append(asset_dict)
        
        return assets
    
    def get_news_by_asset_id(self, asset_id: int) -> List[Dict[str, Any]]:
        """Retrieve all news for a specific asset.
        
        Args:
            asset_id: ID of the asset
            
        Returns:
            List of dictionaries containing news data
        """
        self.cursor.execute(
            'SELECT * FROM news WHERE asset_id = ? ORDER BY date_published DESC',
            (asset_id,)
        )
        rows = self.cursor.fetchall()
        return [dict(row) for row in rows]
    
    def update_asset(self, asset_id: int, **kwargs) -> bool:
        """Update an asset's fields.
        
        Args:
            asset_id: ID of the asset to update
            **kwargs: Fields to update (e.g., quantity=10, purchase_price=150.50)
            
        Returns:
            True if update was successful, False otherwise
        """
        if not kwargs:
            return False
        
        # Handle top10_holdings JSON serialization
        if 'top10_holdings' in kwargs and kwargs['top10_holdings']:
            kwargs['top10_holdings'] = json.dumps(kwargs['top10_holdings'])
        
        # Add updated_at timestamp
        kwargs['updated_at'] = datetime.now().isoformat()
        
        # Build UPDATE query
        fields = ', '.join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values()) + [asset_id]
        
        query = f"UPDATE assets SET {fields} WHERE id = ?"
        self.cursor.execute(query, values)
        self.conn.commit()
        
        return self.cursor.rowcount > 0
    
    def delete_asset(self, asset_id: int) -> bool:
        """Delete an asset and its associated news.
        
        Args:
            asset_id: ID of the asset to delete
            
        Returns:
            True if deletion was successful, False otherwise
        """
        self.cursor.execute('DELETE FROM assets WHERE id = ?', (asset_id,))
        self.conn.commit()
        return self.cursor.rowcount > 0
    
    def get_portfolio_summary(self) -> Dict[str, Any]:
        """Get a summary of the entire portfolio.
        
        Returns:
            Dictionary containing portfolio statistics
        """
        self.cursor.execute('''
            SELECT 
                COUNT(*) as total_assets,
                SUM(purchase_price * quantity) as total_invested,
                AVG(past_year_performance) as avg_year_performance,
                AVG(past_5year_performance) as avg_5year_performance
            FROM assets
        ''')
        
        row = self.cursor.fetchone()
        summary = dict(row)
        
        # Get sector distribution
        self.cursor.execute('''
            SELECT sector, COUNT(*) as count, SUM(purchase_price * quantity) as value
            FROM assets
            GROUP BY sector
        ''')
        summary['sector_distribution'] = [dict(row) for row in self.cursor.fetchall()]
        
        # Get region distribution
        self.cursor.execute('''
            SELECT region, COUNT(*) as count, SUM(purchase_price * quantity) as value
            FROM assets
            GROUP BY region
        ''')
        summary['region_distribution'] = [dict(row) for row in self.cursor.fetchall()]
        
        return summary
    
    def search_assets(self, **criteria) -> List[Dict[str, Any]]:
        """Search for assets based on criteria.
        
        Args:
            **criteria: Search criteria (e.g., sector='Technology', etf=True)
            
        Returns:
            List of matching assets
        """
        if not criteria:
            return self.get_all_assets()
        
        conditions = []
        values = []
        
        for key, value in criteria.items():
            if key in ['sector', 'region', 'exchange', 'ticker', 'name']:
                conditions.append(f"{key} LIKE ?")
                values.append(f"%{value}%")
            elif key == 'etf':
                conditions.append(f"{key} = ?")
                values.append(value)
        
        query = f"SELECT * FROM assets WHERE {' AND '.join(conditions)}"
        self.cursor.execute(query, values)
        rows = self.cursor.fetchall()
        
        assets = []
        for row in rows:
            asset_dict = dict(row)
            if asset_dict['top10_holdings']:
                asset_dict['top10_holdings'] = json.loads(asset_dict['top10_holdings'])
            asset_dict['news'] = self.get_news_by_asset_id(asset_dict['id'])
            assets.append(asset_dict)
        
        return assets
    
    def close(self):
        """Close the database connection."""
        if self.conn:
            self.conn.close()
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


# Utility functions

def create_database(db_path: str = "portfolio.db") -> DatabaseManager:
    """Create and initialize a new database.
    
    Args:
        db_path: Path to the database file
        
    Returns:
        DatabaseManager instance
    """
    return DatabaseManager(db_path)


def backup_database(source_path: str = "portfolio.db", backup_path: str = None) -> str:
    """Create a backup of the database.
    
    Args:
        source_path: Path to the source database
        backup_path: Path for the backup (auto-generated if not provided)
        
    Returns:
        Path to the backup file
    """
    import shutil
    
    if backup_path is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = f"portfolio_backup_{timestamp}.db"
    
    shutil.copy2(source_path, backup_path)
    return backup_path


def export_to_json(db_path: str = "portfolio.db", output_path: str = "portfolio_export.json"):
    """Export all portfolio data to JSON file.
    
    Args:
        db_path: Path to the database
        output_path: Path for the JSON export file
    """
    with DatabaseManager(db_path) as db:
        data = {
            'assets': db.get_all_assets(),
            'summary': db.get_portfolio_summary(),
            'exported_at': datetime.now().isoformat()
        }
    
    with open(output_path, 'w') as f:
        json.dump(data, f, indent=2, default=str)


def import_from_json(json_path: str, db_path: str = "portfolio.db"):
    """Import portfolio data from JSON file.
    
    Args:
        json_path: Path to the JSON file
        db_path: Path to the database
    """
    with open(json_path, 'r') as f:
        data = json.load(f)
    
    with DatabaseManager(db_path) as db:
        for asset_data in data.get('assets', []):
            # This would require reconstructing Asset objects
            # or directly inserting into the database
            pass


def get_assets_by_sector(sector: str, db_path: str = "portfolio.db") -> List[Dict[str, Any]]:
    """Get all assets in a specific sector.
    
    Args:
        sector: Name of the sector
        db_path: Path to the database
        
    Returns:
        List of assets in the sector
    """
    with DatabaseManager(db_path) as db:
        return db.search_assets(sector=sector)


def get_assets_by_region(region: str, db_path: str = "portfolio.db") -> List[Dict[str, Any]]:
    """Get all assets in a specific region.
    
    Args:
        region: Name of the region
        db_path: Path to the database
        
    Returns:
        List of assets in the region
    """
    with DatabaseManager(db_path) as db:
        return db.search_assets(region=region)


def get_etf_assets(db_path: str = "portfolio.db") -> List[Dict[str, Any]]:
    """Get all ETF assets.
    
    Args:
        db_path: Path to the database
        
    Returns:
        List of ETF assets
    """
    with DatabaseManager(db_path) as db:
        return db.search_assets(etf=True)


def calculate_portfolio_value(db_path: str = "portfolio.db") -> float:
    """Calculate total portfolio value based on purchase prices.
    
    Args:
        db_path: Path to the database
        
    Returns:
        Total portfolio value
    """
    with DatabaseManager(db_path) as db:
        summary = db.get_portfolio_summary()
        return summary.get('total_invested', 0.0) or 0.0
