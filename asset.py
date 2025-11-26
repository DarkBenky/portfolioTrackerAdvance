import curl_cffi
curl_cffi.requests.Session(impersonate="chrome")
from transformers import BertTokenizer, BertForSequenceClassification
from transformers import pipeline
import yfinance as yf
from newspaper import Article
from etf_holdings import get_etf_holdings
import requests
from bs4 import BeautifulSoup

_finbert_model = None
_finbert_tokenizer = None
_nlp_pipeline = None

def get_sentiment_pipeline():
    global _finbert_model, _finbert_tokenizer, _nlp_pipeline
    if _nlp_pipeline is None:
        _finbert_model = BertForSequenceClassification.from_pretrained('yiyanghkust/finbert-tone',num_labels=3)
        _finbert_tokenizer = BertTokenizer.from_pretrained('yiyanghkust/finbert-tone')
        _nlp_pipeline = pipeline("sentiment-analysis", model=_finbert_model, tokenizer=_finbert_tokenizer, device=-1)
    return _nlp_pipeline

class News:
    def __init__(self, title, content, author, date_published, summary):
        self.title = title
        self.content = content
        self.summary = summary
        self.author = author
        self.date_published = date_published
        self.sentiment = self.analyze_sentiment()

    def analyze_sentiment(self):
        text = self.title + " " + self.content
        if not text.strip():
            return 0
        
        nlp = get_sentiment_pipeline()
        
        text_limit = min(len(text), 2048)
        text = text[:text_limit]
        
        score = 0
        count = 0
        for i in range(0, len(text), 512):
            chunk = text[i:i+512]
            if not chunk.strip():
                continue
            result = nlp(chunk)[0]
            label = result['label'].lower()
            
            if label == 'positive':
                score += 1
            elif label == 'negative':
                score -= 1
            count += 1
        
        if count == 0:
            return 0
        return score / count
    def __repr__(self):
        return f"News(title={self.title}, author={self.author}, date_published={self.date_published}, sentiment={self.sentiment})"
    def to_dict(self):
        return {
            "title": self.title,
            "content": self.content,
            "summary": self.summary,
            "author": self.author,
            "date_published": self.date_published,
            "sentiment": self.sentiment
        }
    
class Asset:
    def __init__(self, ticker, isin, purchase_price, quantity, date, exchange, currency='USD'):
        self.name = self.get_name_from_ticker(ticker)
        self.isin = isin
        self.ticker = ticker
        self.currency = currency
        self.purchase_price = purchase_price
        
        # Safely get current price
        try:
            self.current_price = yf.Ticker(ticker).info.get('regularMarketPrice', None)
        except Exception as e:
            print(f"Warning: Could not get current price for {ticker}: {e}")
            self.current_price = None
        
        self.current_pnl = (self.current_price - self.purchase_price) * quantity if self.current_price is not None else None
        self.current_pnl_percentage = ((self.current_price - self.purchase_price) / self.purchase_price) * 100 if self.current_price is not None else None
        self.quantity = quantity
        self.date = date
        self.exchange = exchange
        self.news = []
        self.etf = self.check_if_etf()
        self.sector = self.get_sector()
        self.region = self.get_region()
        self.pastYearPerformance = self.get_past_year_performance()
        self.past5YearPerformance = self.get_past_5year_performance()
        self.top10_holdings = self.get_top_10_holdings() if self.etf else None
        self.ter = self.get_ter() if self.etf else None  # Total Expense Ratio
        self.distribution_policy = self.get_distribution_policy() if self.etf else None
        # self.get_news()  # Fetch news during initialization

    def get_name_from_ticker(self, ticker):
        try:
            asset = yf.Ticker(ticker)
            return asset.info.get('shortName', 'Unknown Asset')
        except Exception as e:
            print(f"Warning: Could not get name for {ticker}: {e}")
            return ticker

    def current_day_change(self):
        try:
            asset = yf.Ticker(self.ticker)
            hist = asset.history(period="2d")
            if hist.empty or len(hist) < 2:
                return None
            yesterday_close = hist['Close'][-2]
            today_close = hist['Close'][-1]
            change = today_close - yesterday_close
            if change is not None:
                return change
            return 0.0
        except Exception as e:
            print(f"Warning: Could not get current day change for {self.ticker}: {e}")
            return 0.0

    def total_pnl(self):
        if self.current_price is not None:
            return (self.current_price - self.purchase_price) * self.quantity
        return 0.0
    
    def total_pnl_percentage(self):
        if self.current_price is not None:
            return ((self.current_price - self.purchase_price) / self.purchase_price) * 100
        return 0.0  
    
    def current_day_change_percentage(self):
        try:
            change = self.current_day_change()
            if change is None or self.current_price is None:
                return None
            return (change / (self.current_price - change)) * 100
        except Exception as e:
            print(f"Warning: Could not get current day change percentage for {self.ticker}: {e}")
            return 0.0
    
    def check_if_etf(self):
        try:
            asset = yf.Ticker(self.ticker)
            return asset.info.get('quoteType', '') == 'ETF'
        except Exception as e:
            print(f"Warning: Could not check if {self.ticker} is ETF: {e}")
            return False
    
    def get_sector(self):
        try:
            asset = yf.Ticker(self.ticker)
            return asset.info.get('sector', 'Unknown Sector')
        except Exception as e:
            print(f"Warning: Could not get sector for {self.ticker}: {e}")
            return 'Unknown Sector'
    
    def get_region(self):
        try:
            asset = yf.Ticker(self.ticker)
            return asset.info.get('region', 'Unknown Region')
        except Exception as e:
            print(f"Warning: Could not get region for {self.ticker}: {e}")
            return 'Unknown Region'
    
    def get_past_year_performance(self):
        try:
            asset = yf.Ticker(self.ticker)
            hist = asset.history(period="1y")
            if hist.empty:
                return None
            start_price = hist['Close'][0]
            end_price = hist['Close'][-1]
            return (end_price - start_price) / start_price
        except Exception as e:
            print(f"Warning: Could not get past year performance for {self.ticker}: {e}")
            return None
    
    def get_past_5year_performance(self):
        try:
            asset = yf.Ticker(self.ticker)
            hist = asset.history(period="5y")
            if hist.empty:
                return None
            start_price = hist['Close'][0]
            end_price = hist['Close'][-1]
            return (end_price - start_price) / start_price
        except Exception as e:
            print(f"Warning: Could not get past 5-year performance for {self.ticker}: {e}")
            return None
    
    def get_top_10_holdings(self):
        """
        Get top 10 holdings for ETF using multiple fallback methods
        """
        try:
            # Use the new ETF holdings fetcher with multiple fallback methods
            holdings = get_etf_holdings(
                ticker=self.ticker,
                isin=self.isin if hasattr(self, 'isin') else None,
                etf_name=self.name if hasattr(self, 'name') else None
            )
            
            if holdings and len(holdings) > 0:
                return holdings
            
            # If all methods fail, return None
            print(f"Could not fetch holdings for {self.ticker}")
            return None
            
        except Exception as e:
            print(f"Error getting holdings for {self.ticker}: {e}")
            return None

    def get_news(self):
        # find latest news for the asset if etf append also news for top 10 holdings
        asset = yf.Ticker(self.ticker)
        try:
            news_items = asset.news
            for item in news_items[:3]:  # Limit to latest 3 news items
                print('item:',item)
                content = item.get('content', item)  # Fallback to item if no 'content' key

                text = ''
                try:
                    canonicalUrl = content.get('canonicalUrl', '')
                    url = canonicalUrl.get('url', '')
                    article = Article(url)
                    article.download()
                    article.parse()
                    text = article.text
                except Exception as e:
                    print(f"Warning: Could not fetch article text for {self.ticker}: {e}")

                news = News(
                    title=content.get('title', ''),
                    content=text,
                    summary=content.get('summary', ''),
                    author=content.get('provider', {}).get('displayName', '') if isinstance(content.get('provider'), dict) else '',
                    date_published=content.get('pubDate', '')
                )
                self.news.append(news)
        except Exception as e:
            print(f"Warning: Could not fetch news for {self.ticker}: {e}")
        
        if self.etf and self.top10_holdings:
            for holding, _ in self.top10_holdings:
                try:
                    holding_asset = yf.Ticker(holding)
                    holding_news_items = holding_asset.news
                    for item in holding_news_items[:3]:  # Limit to latest 3 news items
                        content = item.get('content', item)
                        
                        text = ''
                        try:
                            canonicalUrl = content.get('canonicalUrl', '')
                            url = canonicalUrl.get('url', '')
                            article = Article(url)
                            article.download()
                            article.parse()
                            text = article.text
                        except Exception as e:
                            print(f"Warning: Could not fetch article text for {holding}: {e}")

                        news = News(
                            title=content.get('title', ''),
                            content=text,
                            summary=content.get('summary', ''),
                            author=content.get('provider', {}).get('displayName', '') if isinstance(content.get('provider'), dict) else '',
                            date_published=content.get('pubDate', '')
                        )
                        self.news.append(news)
                except Exception as e:
                    print(f"Warning: Could not fetch news for holding {holding}: {e}")
    
    def update(self):
        """Update asset data from yfinance API."""
        print(f"Updating data for {self.ticker}...")
        
        # Update current price and PnL
        self.current_price = yf.Ticker(self.ticker).info.get('regularMarketPrice', None)
        if self.current_price is not None:
            self.current_pnl = (self.current_price - self.purchase_price) * self.quantity
            self.current_pnl_percentage = ((self.current_price - self.purchase_price) / self.purchase_price) * 100
        
        # Update performance metrics
        self.pastYearPerformance = self.get_past_year_performance()
        self.past5YearPerformance = self.get_past_5year_performance()
        
        # Update sector and region (in case they changed)
        self.sector = self.get_sector()
        self.region = self.get_region()
        
        # Update name (in case it changed)
        self.name = self.get_name_from_ticker(self.ticker)
        
        # Update top 10 holdings for ETFs
        if self.etf:
            self.top10_holdings = self.get_top_10_holdings()
        
        # Clear old news and fetch new ones
        self.news = []
        self.get_news()
        
        performance_str = f"{self.pastYearPerformance:.2%}" if self.pastYearPerformance else "N/A"
        print(f"Updated {self.ticker}: 1Y Performance: {performance_str}, News: {len(self.news)} items")
    
    def __repr__(self):
        return f"Asset(name={self.name}, ticker={self.ticker}, isin={self.isin}, purchase_price={self.purchase_price}, quantity={self.quantity}, date={self.date}, exchange={self.exchange}, etf={self.etf}, sector={self.sector}, region={self.region}, pastYearPerformance={self.pastYearPerformance}, past5YearPerformance={self.past5YearPerformance}, top10_holdings={self.top10_holdings}, news_count={len(self.news)})"
    
    def current_value(self):
        self.current_price = yf.Ticker(self.ticker).info.get('regularMarketPrice', None)
        if self.current_price is not None:
            return self.current_price * self.quantity
        return None

    def update_without_news(self):
        """Update asset data but do not fetch news. This is useful for frontend-only updates
        where we only want to refresh numeric metrics and avoid unnecessary network calls.
        """
        print(f"Updating data (no news) for {self.ticker}...")
        try:
            # Update current price and PnL
            self.current_price = yf.Ticker(self.ticker).info.get('regularMarketPrice', None)
            if self.current_price is not None:
                self.current_pnl = (self.current_price - self.purchase_price) * self.quantity
                self.current_pnl_percentage = ((self.current_price - self.purchase_price) / self.purchase_price) * 100

            # Update performance metrics
            self.pastYearPerformance = self.get_past_year_performance()
            self.past5YearPerformance = self.get_past_5year_performance()

            # Update sector and region (in case they changed)
            self.sector = self.get_sector()
            self.region = self.get_region()

            # Update name (in case it changed)
            self.name = self.get_name_from_ticker(self.ticker)

            # Update top 10 holdings for ETFs without fetching news
            if self.etf:
                self.top10_holdings = self.get_top_10_holdings()
        except Exception as e:
            print(f"Warning: Could not update (no news) for {self.ticker}: {e}")

    def get_ter(self):
        """
        Get Total Expense Ratio (TER) for ETF.
        TER is the annual cost of owning the ETF as a percentage.
        Tries multiple sources: yfinance, JustETF, ETFDB
        """
        # Try yfinance first
        try:
            ticker_obj = yf.Ticker(self.ticker)
            info = ticker_obj.info
            
            # Try different possible fields for expense ratio
            ter = info.get('expenseRatio') or info.get('annualReportExpenseRatio') or info.get('fundOperatingExpense')
            
            if ter:
                # Convert to percentage if needed
                if ter < 1:
                    return f"{ter * 100:.2f}%"
                else:
                    return f"{ter:.2f}%"
        except Exception as e:
            print(f"Warning: yfinance TER lookup failed for {self.ticker}: {e}")
        
        # Try JustETF (works well for European ETFs)
        ter = self._get_ter_from_justetf()
        if ter:
            return ter
        
        # Try ETFDB (works well for US ETFs)
        ter = self._get_ter_from_etfdb()
        if ter:
            return ter
        
        return "N/A"
    
    def _get_ter_from_justetf(self):
        """
        Fetch TER from JustETF website using ISIN
        """
        try:
            if not self.isin or self.isin == 'N/A':
                return None
            
            # JustETF URL format: https://www.justetf.com/en/etf-profile.html?isin={ISIN}
            url = f"https://www.justetf.com/en/etf-profile.html?isin={self.isin}"
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            response = requests.get(url, headers=headers, timeout=5)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Look for TER/fee information in the page
            # JustETF usually has it in a table or specific div
            text = soup.get_text()
            
            # Search for TER value (pattern: number + % p.a. or similar)
            import re
            ter_pattern = r'([0-9]+\.[0-9]+|[0-9]+)\s*%\s*p\.a\.'
            matches = re.findall(ter_pattern, text, re.IGNORECASE)
            
            if matches:
                # Return the first match (usually the TER)
                return f"{matches[0]}% p.a."
        
        except Exception as e:
            print(f"Warning: JustETF TER lookup failed for {self.isin}: {e}")
        
        return None
    
    def _get_ter_from_etfdb(self):
        """
        Fetch TER from ETFDB website using ticker
        """
        try:
            # ETFDB search URL
            url = f"https://etfdb.com/search/?q={self.ticker}"
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            response = requests.get(url, headers=headers, timeout=5)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Look for ETF link and extract TER from the page
            etf_link = soup.find('a', {'data-symbol': self.ticker.upper()})
            
            if etf_link and etf_link.get('href'):
                # Follow the link to get detailed info
                etf_url = f"https://etfdb.com{etf_link['href']}"
                detail_response = requests.get(etf_url, headers=headers, timeout=5)
                detail_response.raise_for_status()
                
                detail_soup = BeautifulSoup(detail_response.content, 'html.parser')
                text = detail_soup.get_text()
                
                # Search for expense ratio
                import re
                expense_pattern = r'Expense Ratio[:\s]*([0-9]+\.?[0-9]*)\s*%'
                matches = re.findall(expense_pattern, text, re.IGNORECASE)
                
                if matches:
                    return f"{float(matches[0]):.2f}%"
        
        except Exception as e:
            print(f"Warning: ETFDB TER lookup failed for {self.ticker}: {e}")
        
        return None
    
    def get_distribution_policy(self):
        """
        Get distribution policy for ETF (Accumulating or Distributing).
        - Distributing: pays out dividends to shareholders
        - Accumulating: reinvests dividends automatically
        Tries multiple sources: yfinance, JustETF, ETFDB
        """
        # Try yfinance first
        try:
            ticker_obj = yf.Ticker(self.ticker)
            info = ticker_obj.info
            
            # Check for dividend/distribution information
            dividend_yield = info.get('dividendYield')
            three_year_avg_dividend_yield = info.get('threeYearAverageDividendYield')
            
            # Check fund strategy
            fund_family = info.get('fundFamily', '').lower()
            category = info.get('category', '').lower()
            
            # If there are dividends, it's distributing
            if dividend_yield and dividend_yield > 0:
                return "Distributing"
            elif three_year_avg_dividend_yield and three_year_avg_dividend_yield > 0:
                return "Distributing"
            
            # Check category and family names for clues
            if 'accumul' in category or 'accumul' in fund_family:
                return "Accumulating"
            elif 'distribut' in category or 'distribut' in fund_family:
                return "Distributing"
            
            # Try to infer from dividend payments
            hist = yf.Ticker(self.ticker).history(period="1y")
            if 'Dividends' in hist.columns and hist['Dividends'].sum() > 0:
                return "Distributing"
        except Exception as e:
            print(f"Warning: yfinance distribution policy lookup failed for {self.ticker}: {e}")
        
        # Try JustETF
        policy = self._get_distribution_policy_from_justetf()
        if policy:
            return policy
        
        # Try ETFDB
        policy = self._get_distribution_policy_from_etfdb()
        if policy:
            return policy
        
        return "N/A"
    
    def _get_distribution_policy_from_justetf(self):
        """
        Fetch distribution policy from JustETF website using ISIN
        """
        try:
            if not self.isin or self.isin == 'N/A':
                return None
            
            url = f"https://www.justetf.com/en/etf-profile.html?isin={self.isin}"
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            response = requests.get(url, headers=headers, timeout=5)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            text = soup.get_text().lower()
            
            # Look for distribution/accumulation indicators
            if 'distributing' in text or 'distribution policy' in text and 'distribut' in text:
                return "Distributing"
            elif 'accumulating' in text or 'reinvest' in text and 'dividend' in text:
                return "Accumulating"
        
        except Exception as e:
            print(f"Warning: JustETF distribution policy lookup failed for {self.isin}: {e}")
        
        return None
    
    def _get_distribution_policy_from_etfdb(self):
        """
        Fetch distribution policy from ETFDB website using ticker
        """
        try:
            url = f"https://etfdb.com/search/?q={self.ticker}"
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            response = requests.get(url, headers=headers, timeout=5)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Look for ETF link
            etf_link = soup.find('a', {'data-symbol': self.ticker.upper()})
            
            if etf_link and etf_link.get('href'):
                etf_url = f"https://etfdb.com{etf_link['href']}"
                detail_response = requests.get(etf_url, headers=headers, timeout=5)
                detail_response.raise_for_status()
                
                detail_soup = BeautifulSoup(detail_response.content, 'html.parser')
                text = detail_soup.get_text().lower()
                
                # Look for distribution policy keywords
                if 'distributing' in text:
                    return "Distributing"
                elif 'accumulating' in text or 'accumulation' in text:
                    return "Accumulating"
        
        except Exception as e:
            print(f"Warning: ETFDB distribution policy lookup failed for {self.ticker}: {e}")
        
        return None

    def to_dict(self):
        return {
            "name": self.name,
            "ticker": self.ticker,
            "isin": self.isin,
            "purchase_price": self.purchase_price,
            "quantity": self.quantity,
            "date": self.date,
            "exchange": self.exchange,
            "currency": self.currency,
            "etf": self.etf,
            "sector": self.sector,
            "region": self.region,
            "pastYearPerformance": self.pastYearPerformance,
            "past5YearPerformance": self.past5YearPerformance,
            "top10_holdings": self.top10_holdings,
            "ter": self.ter,
            "distribution_policy": self.distribution_policy,
            "news": [n.to_dict() for n in self.news]
        }

if __name__ == "__main__":
    # test text sentiment analysis
    news = News(
        title="Market rallies as economic outlook improves",
        content="The stock market saw a significant rally today as investors reacted positively to improved economic forecasts. Analysts believe that this trend may continue if the current conditions persist.",
        author="John Doe",
        date_published="2024-06-01",
        summary="Stock market rallies on positive economic outlook."
    )
    print(news)
    npl = news.analyze_sentiment()
    print(f"Sentiment score: {npl}")