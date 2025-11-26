import sqlite3
import json
import hashlib
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from asset import Asset, News
import threading
import os
import shutil

class DatabaseManager:
    
    _local = threading.local()
    
    def __init__(self, db_path: str = "portfolio.db"):
        self.db_path = db_path
        self._ensure_connection()
    
    def _ensure_connection(self):
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(self.db_path)
            self._local.conn.row_factory = sqlite3.Row
            self._local.cursor = self._local.conn.cursor()
            self._create_tables()
    
    @property
    def conn(self):
        self._ensure_connection()
        return self._local.conn
    
    @property
    def cursor(self):
        self._ensure_connection()
        return self._local.cursor
    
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
                currency TEXT DEFAULT 'USD',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        self._migrate_add_currency_column()
        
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
                content_hash TEXT UNIQUE NOT NULL,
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
        
        self.cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_news_content_hash ON news(content_hash)
        ''')
        
        self.conn.commit()
    
    def _migrate_add_currency_column(self):
        """Add currency column to existing tables if it doesn't exist."""
        try:
            self.cursor.execute("SELECT currency FROM assets LIMIT 1")
        except sqlite3.OperationalError:
            print("Adding currency column to assets table...")
            self.cursor.execute("ALTER TABLE assets ADD COLUMN currency TEXT DEFAULT 'USD'")
            self.conn.commit()
    
    def _calculate_news_hash(self, title: str, summary: str, content: str) -> str:
        combined = f"{title or ''}{summary or ''}{content or ''}"
        return hashlib.sha256(combined.encode('utf-8')).hexdigest()
    
    def save_asset(self, asset: Asset) -> int:
        existing_asset = self.get_asset_by_ticker(asset.ticker)
        
        if existing_asset:
            existing_quantity = existing_asset['quantity']
            existing_price = existing_asset['purchase_price']
            new_quantity = asset.quantity
            new_price = asset.purchase_price
            
            total_quantity = existing_quantity + new_quantity
            weighted_avg_price = ((existing_price * existing_quantity) + (new_price * new_quantity)) / total_quantity
            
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
                    currency = ?,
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
                asset.currency if hasattr(asset, 'currency') else 'USD',
                datetime.now().isoformat(),
                existing_asset['id']
            ))
            
            asset_id = existing_asset['id']
            for news in asset.news:
                self.save_news(news, asset_id)
            
            self.conn.commit()
            print(f"Updated existing asset {asset.ticker}: quantity {existing_quantity} + {new_quantity} = {total_quantity}, avg price: ${weighted_avg_price:.2f}")
            return asset_id
        else:
            top10_holdings_json = json.dumps(asset.top10_holdings) if asset.top10_holdings else None
            
            self.cursor.execute('''
                INSERT INTO assets (
                    name, ticker, isin, purchase_price, quantity, date, exchange,
                    etf, sector, region, past_year_performance, past_5year_performance,
                    top10_holdings, currency
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                asset.name, asset.ticker, asset.isin, asset.purchase_price,
                asset.quantity, asset.date, asset.exchange, asset.etf,
                asset.sector, asset.region, asset.pastYearPerformance,
                asset.past5YearPerformance, top10_holdings_json,
                asset.currency if hasattr(asset, 'currency') else 'USD'
            ))
            
            asset_id = self.cursor.lastrowid
            
            for news in asset.news:
                self.save_news(news, asset_id)
            
            self.conn.commit()
            print(f"Created new asset {asset.ticker}: quantity {asset.quantity}, price: ${asset.purchase_price:.2f}")
            return asset_id
    
    def save_news(self, news: News, asset_id: Optional[int] = None) -> int:
        content_hash = self._calculate_news_hash(news.title, news.summary, news.content)
        
        self.cursor.execute('SELECT id FROM news WHERE content_hash = ?', (content_hash,))
        existing = self.cursor.fetchone()
        
        if existing:
            print(f"Skipping duplicate news: {news.title[:50]}...")
            return existing['id']
        
        self.cursor.execute('''
            INSERT INTO news (
                asset_id, title, content, summary, author, date_published, sentiment, content_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            asset_id, news.title, news.content, news.summary, news.author,
            news.date_published, news.sentiment, content_hash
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
        if not kwargs:
            return False
        
        if 'top10_holdings' in kwargs and kwargs['top10_holdings']:
            kwargs['top10_holdings'] = json.dumps(kwargs['top10_holdings'])
        
        kwargs['updated_at'] = datetime.now().isoformat()
        
        fields = ', '.join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values()) + [asset_id]
        
        query = f"UPDATE assets SET {fields} WHERE id = ?"
        self.cursor.execute(query, values)
        self.conn.commit()
        
        return self.cursor.rowcount > 0
    
    def delete_asset(self, asset_id: int) -> bool:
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


def archive_old_news(days_to_keep: int = 7, source_db: str = "portfolio.db", backup_db: str = "backup/portfolio.db"):
    """Move old news data from main database to backup database.
    
    Args:
        days_to_keep: Number of days of news to keep in main database
        source_db: Path to the main database
        backup_db: Path to the backup database
    """
    cutoff_date = (datetime.now() - timedelta(days=days_to_keep)).isoformat()
    
    os.makedirs(os.path.dirname(backup_db), exist_ok=True)
    
    if not os.path.exists(backup_db):
        shutil.copy2(source_db, backup_db)
    
    source_conn = sqlite3.connect(source_db)
    source_conn.row_factory = sqlite3.Row
    source_cursor = source_conn.cursor()
    
    backup_conn = sqlite3.connect(backup_db)
    backup_cursor = backup_conn.cursor()
    
    backup_cursor.execute('''
        CREATE TABLE IF NOT EXISTS news (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset_id INTEGER,
            title TEXT NOT NULL,
            content TEXT,
            summary TEXT,
            author TEXT,
            date_published TEXT,
            sentiment REAL,
            content_hash TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (asset_id) REFERENCES assets (id) ON DELETE CASCADE
        )
    ''')
    
    backup_cursor.execute('CREATE INDEX IF NOT EXISTS idx_news_asset_id ON news(asset_id)')
    backup_cursor.execute('CREATE INDEX IF NOT EXISTS idx_news_content_hash ON news(content_hash)')
    
    source_cursor.execute(
        'SELECT * FROM news WHERE created_at < ?',
        (cutoff_date,)
    )
    old_news = source_cursor.fetchall()
    
    archived_count = 0
    for news_row in old_news:
        try:
            backup_cursor.execute('''
                INSERT OR IGNORE INTO news (
                    asset_id, title, content, summary, author, date_published, 
                    sentiment, content_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                news_row['asset_id'], news_row['title'], news_row['content'],
                news_row['summary'], news_row['author'], news_row['date_published'],
                news_row['sentiment'], news_row['content_hash'], news_row['created_at']
            ))
            archived_count += 1
        except Exception as e:
            print(f"Error archiving news: {e}")
    
    backup_conn.commit()
    
    source_cursor.execute('DELETE FROM news WHERE created_at < ?', (cutoff_date,))
    source_conn.commit()
    
    deleted_count = source_cursor.rowcount
    
    source_conn.close()
    backup_conn.close()
    
    print(f"Archived {archived_count} news items to backup database")
    print(f"Deleted {deleted_count} old news items from main database")
    
    return archived_count
