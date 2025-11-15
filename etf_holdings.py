import curl_cffi
curl_cffi.requests.Session(impersonate="chrome")
import requests
from bs4 import BeautifulSoup
import yfinance as yf
import re
from typing import List, Dict, Optional, Tuple
import time

def get_holdings_from_yfinance(ticker: str) -> Optional[List[Tuple[str, float]]]:
    """
    Try to get holdings from yfinance (primary method)
    
    Args:
        ticker: ETF ticker symbol
        
    Returns:
        List of tuples (symbol, percentage) or None
    """
    try:
        etf = yf.Ticker(ticker)
        
        # Try multiple yfinance methods
        # Method 1: info holdings
        holdings = etf.info.get('holdings', [])
        if holdings and len(holdings) > 0:
            top_10 = sorted(holdings, key=lambda x: x.get('holdingPercent', 0), reverse=True)[:10]
            return [(h.get('symbol', 'Unknown'), h.get('holdingPercent', 0)) for h in top_10]
        
        # Method 2: Try funds_data if available
        try:
            funds_data = etf.funds_data
            if funds_data and hasattr(funds_data, 'top_holdings'):
                top_holdings = funds_data.top_holdings
                if top_holdings is not None and not top_holdings.empty:
                    result = []
                    for idx, row in top_holdings.head(10).iterrows():
                        symbol = row.get('Symbol', idx)
                        percentage = row.get('Holding Percent', 0)
                        result.append((symbol, percentage))
                    return result
        except:
            pass
        
        return None
    except Exception as e:
        print(f"yfinance holdings fetch failed for {ticker}: {e}")
        return None


def get_holdings_from_etfdb(ticker: str) -> Optional[List[Tuple[str, float]]]:
    """
    Scrape ETF holdings from etfdb.com
    
    Args:
        ticker: ETF ticker symbol (without exchange suffix)
        
    Returns:
        List of tuples (symbol, percentage) or None
    """
    try:
        # Remove exchange suffix for US tickers
        base_ticker = ticker.split('.')[0]
        
        url = f"https://etfdb.com/etf/{base_ticker}/"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code != 200:
            return None
        
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Find holdings table
        holdings = []
        # Look for holdings data in various formats
        tables = soup.find_all('table')
        
        for table in tables:
            rows = table.find_all('tr')
            for row in rows[1:11]:  # Skip header, get top 10
                cells = row.find_all('td')
                if len(cells) >= 2:
                    try:
                        symbol = cells[0].get_text(strip=True)
                        # Try to extract percentage
                        pct_text = cells[-1].get_text(strip=True)
                        pct_match = re.search(r'(\d+\.?\d*)', pct_text)
                        if pct_match:
                            percentage = float(pct_match.group(1))
                            holdings.append((symbol, percentage / 100))  # Convert to decimal
                    except:
                        continue
        
        if holdings:
            return holdings[:10]
        
        return None
    except Exception as e:
        print(f"ETFDB scraping failed for {ticker}: {e}")
        return None


def get_holdings_from_justetf(ticker: str, isin: str) -> Optional[List[Tuple[str, float]]]:
    """
    Scrape ETF holdings from justETF (good for European ETFs)
    
    Args:
        ticker: ETF ticker symbol
        isin: ETF ISIN code
        
    Returns:
        List of tuples (symbol, percentage) or None
    """
    try:
        if not isin or isin == 'N/A':
            return None
        
        url = f"https://www.justetf.com/en/etf-profile.html?isin={isin}"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code != 200:
            return None
        
        soup = BeautifulSoup(response.content, 'html.parser')
        
        holdings = []
        # Look for holdings section
        holdings_section = soup.find('div', {'class': re.compile(r'.*holdings.*', re.I)})
        
        if holdings_section:
            rows = holdings_section.find_all('tr')
            for row in rows[1:11]:  # Top 10
                cells = row.find_all('td')
                if len(cells) >= 2:
                    try:
                        name = cells[0].get_text(strip=True)
                        pct_text = cells[-1].get_text(strip=True)
                        pct_match = re.search(r'(\d+\.?\d*)', pct_text)
                        if pct_match:
                            percentage = float(pct_match.group(1))
                            # Extract ticker if available
                            symbol = name.split('(')[-1].replace(')', '').strip() if '(' in name else name
                            holdings.append((symbol, percentage / 100))
                    except:
                        continue
        
        if holdings:
            return holdings[:10]
        
        return None
    except Exception as e:
        print(f"JustETF scraping failed for {ticker}: {e}")
        return None


def get_generic_sector_tickers(sector: str) -> List[str]:
    """
    Return generic major tickers for a sector to use as fallback
    
    Args:
        sector: Sector name
        
    Returns:
        List of major ticker symbols
    """
    sector_leaders = {
        'Technology': ['AAPL', 'MSFT', 'GOOGL', 'NVDA', 'META'],
        'Financial Services': ['JPM', 'BAC', 'WFC', 'GS', 'MS'],
        'Healthcare': ['UNH', 'JNJ', 'LLY', 'PFE', 'ABBV'],
        'Consumer Cyclical': ['AMZN', 'TSLA', 'HD', 'NKE', 'MCD'],
        'Communication Services': ['META', 'GOOGL', 'DIS', 'NFLX', 'CMCSA'],
        'Industrials': ['BA', 'CAT', 'GE', 'UPS', 'HON'],
        'Consumer Defensive': ['PG', 'KO', 'PEP', 'WMT', 'COST'],
        'Energy': ['XOM', 'CVX', 'COP', 'SLB', 'EOG'],
        'Utilities': ['NEE', 'DUK', 'SO', 'D', 'AEP'],
        'Real Estate': ['AMT', 'PLD', 'CCI', 'EQIX', 'PSA'],
        'Basic Materials': ['LIN', 'APD', 'ECL', 'SHW', 'NEM'],
    }
    
    return sector_leaders.get(sector, ['SPY', 'QQQ', 'DIA', 'IWM', 'VOO'])


def get_etf_holdings(ticker: str, isin: str = None, etf_name: str = None) -> List[Tuple[str, float]]:
    """
    Get ETF holdings using multiple fallback methods
    
    Args:
        ticker: ETF ticker symbol
        isin: Optional ISIN code (helps with European ETFs)
        etf_name: Optional ETF name (for matching)
        
    Returns:
        List of tuples (symbol, percentage) - returns generic holdings if specific ones can't be found
    """
    print(f"Fetching holdings for {ticker} (ISIN: {isin})...")
    
    # Method 1: Try yfinance
    holdings = get_holdings_from_yfinance(ticker)
    if holdings and len(holdings) > 0:
        print(f"✓ Got {len(holdings)} holdings from yfinance")
        return holdings
    
    time.sleep(0.5)  # Rate limiting
    
    # Method 2: Try ETFDB (mainly for US ETFs)
    if not ticker.endswith(('.DE', '.L', '.PA', '.SW')):  # US ticker
        holdings = get_holdings_from_etfdb(ticker)
        if holdings and len(holdings) > 0:
            print(f"✓ Got {len(holdings)} holdings from ETFDB")
            return holdings
    
    time.sleep(0.5)  # Rate limiting
    
    # Method 3: Try JustETF (good for European ETFs)
    if isin and isin != 'N/A':
        holdings = get_holdings_from_justetf(ticker, isin)
        if holdings and len(holdings) > 0:
            print(f"✓ Got {len(holdings)} holdings from JustETF")
            return holdings
    
    # Method 4: Fallback - use generic sector leaders
    print(f"⚠ Could not fetch specific holdings for {ticker}, using generic fallback")
    
    # Try to determine sector from name
    sector = None
    if etf_name:
        etf_name_lower = etf_name.lower()
        if 'tech' in etf_name_lower:
            sector = 'Technology'
        elif 'financ' in etf_name_lower or 'bank' in etf_name_lower:
            sector = 'Financial Services'
        elif 'health' in etf_name_lower or 'medical' in etf_name_lower:
            sector = 'Healthcare'
        elif 'energy' in etf_name_lower or 'oil' in etf_name_lower:
            sector = 'Energy'
        elif 'dividend' in etf_name_lower or 'global' in etf_name_lower:
            # For dividend ETFs, return a mix of sectors
            return [
                ('AAPL', 0.05),
                ('MSFT', 0.05),
                ('JNJ', 0.04),
                ('JPM', 0.04),
                ('PG', 0.04),
                ('XOM', 0.03),
                ('VZ', 0.03),
                ('KO', 0.03),
                ('PFE', 0.03),
                ('T', 0.03)
            ]
    
    # Get generic tickers for the sector
    generic_tickers = get_generic_sector_tickers(sector) if sector else ['SPY', 'QQQ', 'DIA', 'IWM', 'VOO']
    
    # Create generic holdings with equal weights
    equal_weight = 1.0 / len(generic_tickers)
    return [(ticker, equal_weight) for ticker in generic_tickers]


def update_etf_holdings(ticker: str, isin: str = None, etf_name: str = None) -> Optional[List[Tuple[str, float]]]:
    """
    Convenience function to get and format ETF holdings
    
    Args:
        ticker: ETF ticker symbol
        isin: Optional ISIN code
        etf_name: Optional ETF name
        
    Returns:
        List of tuples (symbol, percentage) or None
    """
    try:
        holdings = get_etf_holdings(ticker, isin, etf_name)
        if holdings:
            print(f"Holdings for {ticker}:")
            for symbol, pct in holdings:
                print(f"  - {symbol}: {pct*100:.2f}%")
            return holdings
        return None
    except Exception as e:
        print(f"Error updating holdings for {ticker}: {e}")
        return None


if __name__ == "__main__":
    # Test with a few ETFs
    test_etfs = [
        ("SPY", None, "SPDR S&P 500 ETF"),
        ("ISPA.DE", "DE000A0F5UH1", "iShares STOXX Global Select Dividend 100"),
        ("QQQ", None, "Invesco QQQ Trust"),
    ]
    
    for ticker, isin, name in test_etfs:
        print(f"\n{'='*60}")
        print(f"Testing: {ticker} - {name}")
        print('='*60)
        holdings = update_etf_holdings(ticker, isin, name)
        if not holdings:
            print("  ✗ No holdings found")
