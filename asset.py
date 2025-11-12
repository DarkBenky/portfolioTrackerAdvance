from transformers import BertTokenizer, BertForSequenceClassification
from transformers import pipeline
import yfinance as yf
from newspaper import Article
from etf_holdings import get_etf_holdings

finbert = BertForSequenceClassification.from_pretrained('yiyanghkust/finbert-tone',num_labels=3)
tokenizer = BertTokenizer.from_pretrained('yiyanghkust/finbert-tone')

nlp = pipeline("sentiment-analysis", model=finbert, tokenizer=tokenizer, device=-1)  # device=-1 forces CPU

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
        if not text.strip():  # Handle empty text
            return 0
        
        score = 0
        count = 0
        for i in range(0, len(text), 512):
            chunk = text[i:i+512]
            if not chunk.strip():  # Skip empty chunks
                continue
            result = nlp(chunk)[0]
            label = result['label'].lower()  # Convert to lowercase for comparison
            
            if label == 'positive':
                score += 1
            elif label == 'negative':
                score -= 1
            # neutral contributes 0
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
    def __init__(self, ticker, isin, purchase_price, quantity, date, exchange):
        self.name = self.get_name_from_ticker(ticker)
        self.isin = isin
        self.ticker = ticker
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
        self.get_news()  # Fetch news during initialization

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
            return today_close - yesterday_close
        except Exception as e:
            print(f"Warning: Could not get current day change for {self.ticker}: {e}")
            return None

    def total_pnl(self):
        if self.current_price is not None:
            return (self.current_price - self.purchase_price) * self.quantity
        return None
    
    def total_pnl_percentage(self):
        if self.current_price is not None:
            return ((self.current_price - self.purchase_price) / self.purchase_price) * 100
        return None
    
    def current_day_change_percentage(self):
        try:
            change = self.current_day_change()
            if change is None or self.current_price is None:
                return None
            return (change / (self.current_price - change)) * 100
        except Exception as e:
            print(f"Warning: Could not get current day change percentage for {self.ticker}: {e}")
            return None
    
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
            for item in news_items:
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
                    for item in holding_news_items:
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

    def to_dict(self):
        return {
            "name": self.name,
            "ticker": self.ticker,
            "isin": self.isin,
            "purchase_price": self.purchase_price,
            "quantity": self.quantity,
            "date": self.date,
            "exchange": self.exchange,
            "etf": self.etf,
            "sector": self.sector,
            "region": self.region,
            "pastYearPerformance": self.pastYearPerformance,
            "past5YearPerformance": self.past5YearPerformance,
            "top10_holdings": self.top10_holdings,
            "news": [n.to_dict() for n in self.news]
        }
