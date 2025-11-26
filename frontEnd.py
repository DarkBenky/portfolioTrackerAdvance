import curl_cffi
curl_cffi.requests.Session(impersonate="chrome")
import streamlit as st
from asset import Asset
from db_manager import DatabaseManager
from main import update_assets_loop
from candlestick_utils import get_candlestick_data, get_portfolio_value_candlestick, get_individual_asset_candlestick, get_indicators
from streamlit_lightweight_charts import renderLightweightCharts
import plotly.graph_objects as go
from collections import defaultdict
import yfinance as yf
from datetime import datetime, timedelta
from currency_converter import CurrencyConverter
from heatMap import generate_heatmap

st.set_page_config(page_title="Portfolio Tracker", layout="wide")

@st.cache_data(ttl=60*60)
def search_ticker_info(identifier, search_type="ticker"):
    try:
        if search_type == "ticker":
            exchanges = ["", ".L", ".TO", ".SW", ".PA", ".DE", ".HK", ".AX", ".T"]
            results = []
            
            for exchange_suffix in exchanges:
                ticker_symbol = identifier.upper() + exchange_suffix
                try:
                    ticker_obj = yf.Ticker(ticker_symbol)
                    info = ticker_obj.info
                    
                    if info and info.get('symbol'):
                        results.append({
                            'ticker': ticker_symbol,
                            'name': info.get('shortName', info.get('longName', 'Unknown')),
                            'exchange': info.get('exchange', 'Unknown'),
                            'isin': info.get('isin', 'N/A'),
                            'currency': info.get('currency', 'USD'),
                            'type': info.get('quoteType', 'Unknown'),
                            'price': info.get('regularMarketPrice', 'N/A')
                        })
                except:
                    continue
            
            return results
        else:
            try:
                ticker_obj = yf.Ticker(identifier)
                info = ticker_obj.info
                
                if info and info.get('symbol'):
                    return [{
                        'ticker': info.get('symbol', identifier),
                        'name': info.get('shortName', info.get('longName', 'Unknown')),
                        'exchange': info.get('exchange', 'Unknown'),
                        'isin': identifier,
                        'currency': info.get('currency', 'USD'),
                        'type': info.get('quoteType', 'Unknown'),
                        'price': info.get('regularMarketPrice', 'N/A')
                    }]
            except:
                pass
            
            return []
    except Exception as e:
        print(f"Error searching for {identifier}: {e}")
        return []

@st.cache_data(ttl=60*60*4)
def get_enhanced_sector(ticker, api_sector, is_etf=False, top10_holdings=None):
    """Returns list of all sectors for the asset"""
    sectors = []
    
    if is_etf and top10_holdings:
        sector_weights = defaultdict(float)
        
        for holding_ticker, weight in top10_holdings[:10]:
            try:
                holding_info = yf.Ticker(holding_ticker).info
                holding_sector = holding_info.get('sector', holding_info.get('industry', 'Unknown'))
                
                if holding_sector and holding_sector.lower() not in ['unknown', 'n/a', 'none', '']:
                    if holding_sector not in sectors:
                        sectors.append(holding_sector)
                    weight_value = weight if isinstance(weight, (int, float)) else (weight * 100 if weight < 1 else weight)
                    sector_weights[holding_sector] += weight_value
            except:
                continue
        
        if sectors:
            # Sort sectors by weight
            sectors = sorted(sectors, key=lambda x: sector_weights.get(x, 0), reverse=True)
            return sectors
    
    if api_sector and api_sector != 'Unknown Sector' and api_sector.lower() not in ['unknown', 'n/a', 'none']:
        return [api_sector]
    
    try:
        ticker_info = yf.Ticker(ticker).info
        category = ticker_info.get('category', '')
        quote_type = ticker_info.get('quoteType', '')
        industry = ticker_info.get('industry', '')
        
        if quote_type == 'ETF':
            if 'bond' in category.lower():
                return ['Fixed Income']
            elif 'tech' in category.lower() or 'technology' in category.lower():
                return ['Technology']
            elif 'real estate' in category.lower() or 'reit' in category.lower():
                return ['Real Estate']
            elif 'health' in category.lower():
                return ['Healthcare']
            elif 'energy' in category.lower():
                return ['Energy']
            elif 'financ' in category.lower():
                return ['Financial Services']
            elif 'consumer' in category.lower():
                return ['Consumer']
            elif 'industr' in category.lower():
                return ['Industrials']
            elif 'defens' in category.lower() or 'aerospace' in category.lower():
                return ['Defense & Aerospace']
            else:
                return ['Mixed Sectors']
        
        if industry and industry.lower() not in ['unknown', 'n/a', 'none']:
            return [industry]
        
    except:
        pass
    
    return ['Other']

@st.cache_data(ttl=60*60*4)
def get_enhanced_region(ticker, exchange, api_region, is_etf=False, top10_holdings=None):
    """Returns list of all countries for the asset"""
    countries = []
    
    if is_etf and top10_holdings:
        country_weights = defaultdict(float)
        
        for holding_ticker, weight in top10_holdings[:10]:
            try:
                holding_info = yf.Ticker(holding_ticker).info
                holding_country = holding_info.get('country', '')
                holding_exchange = holding_info.get('exchange', '')
                
                # Get country from API or infer from exchange
                country = holding_country if holding_country else _infer_country_from_exchange(holding_exchange, holding_ticker)
                
                if country and country.lower() not in ['unknown', 'n/a', 'none', '']:
                    if country not in countries:
                        countries.append(country)
                    weight_value = weight if isinstance(weight, (int, float)) else (weight * 100 if weight < 1 else weight)
                    country_weights[country] += weight_value
            except:
                continue
        
        if countries:
            # Sort countries by weight
            countries = sorted(countries, key=lambda x: country_weights.get(x, 0), reverse=True)
            return countries
    
    # Fallback: get country from ticker info or infer from exchange
    try:
        ticker_info = yf.Ticker(ticker).info
        country = ticker_info.get('country', '')
        
        if country and country.lower() not in ['unknown', 'n/a', 'none', '']:
            return [country]
    except:
        pass
    
    # Infer from exchange
    country = _infer_country_from_exchange(exchange, ticker)
    if country:
        return [country]
    
    if api_region and api_region != 'Unknown Region' and api_region.lower() not in ['unknown', 'n/a', 'none']:
        return [api_region]
    
    return ['Global']

@st.cache_data(ttl=60*60*2)
def get_country(ticker, exchange, api_country='', is_etf=False, top10_holdings=None):
    if is_etf and top10_holdings:
        country_weights = defaultdict(float)
        total_weight = 0
        
        for holding_ticker, weight in top10_holdings[:10]:
            try:
                holding_info = yf.Ticker(holding_ticker).info
                holding_country = holding_info.get('country', '')
                
                if holding_country and holding_country.lower() not in ['unknown', 'n/a', 'none', '']:
                    weight_value = weight if isinstance(weight, (int, float)) else (weight * 100 if weight < 1 else weight)
                    country_weights[holding_country] += weight_value
                    total_weight += weight_value
            except:
                continue
        
        if country_weights and total_weight > 0:
            sorted_countries = sorted(country_weights.items(), key=lambda x: x[1], reverse=True)
            
            if len(sorted_countries) == 1:
                return sorted_countries[0][0]
            elif len(sorted_countries) >= 2:
                top_country = sorted_countries[0]
                second_country = sorted_countries[1]
                
                top_pct = top_country[1] / total_weight
                
                if top_pct > 0.7:
                    return top_country[0]
                elif top_pct > 0.5:
                    return f"{top_country[0]} & {second_country[0]}"
                else:
                    top_3 = sorted_countries[:3]
                    countries_str = ", ".join([c[0] for c in top_3])
                    return f"Multi-Country ({countries_str})"
    
    try:
        ticker_info = yf.Ticker(ticker).info
        country = ticker_info.get('country', '')
        
        if country and country.lower() not in ['unknown', 'n/a', 'none', '']:
            return country
    except:
        pass
    
    return _infer_country_from_exchange(exchange, ticker)

def _infer_country_from_exchange(exchange, ticker):
    exchange_to_country = {
        'NYQ': 'United States',
        'NMS': 'United States',
        'NGM': 'United States',
        'NCM': 'United States',
        'PCX': 'United States',
        'ASE': 'United States',
        'BATS': 'United States',
        'LSE': 'United Kingdom',
        'LON': 'United Kingdom',
        'FRA': 'Germany',
        'ETR': 'Germany',
        'GER': 'Germany',
        'PAR': 'France',
        'EPA': 'France',
        'AMS': 'Netherlands',
        'BRU': 'Belgium',
        'SWX': 'Switzerland',
        'VIE': 'Austria',
        'HKG': 'Hong Kong',
        'SHA': 'China',
        'SHZ': 'China',
        'JPX': 'Japan',
        'TYO': 'Japan',
        'KRX': 'South Korea',
        'ASX': 'Australia',
        'TSX': 'Canada',
        'TSE': 'Canada',
    }
    
    if exchange:
        exchange_upper = exchange.upper()
        for ex_code, country in exchange_to_country.items():
            if ex_code in exchange_upper:
                return country
    
    ticker_upper = ticker.upper()
    if ticker_upper.endswith('.L'):
        return 'United Kingdom'
    elif ticker_upper.endswith('.DE') or ticker_upper.endswith('.F'):
        return 'Germany'
    elif ticker_upper.endswith('.PA'):
        return 'France'
    elif ticker_upper.endswith('.AS'):
        return 'Netherlands'
    elif ticker_upper.endswith('.BR'):
        return 'Belgium'
    elif ticker_upper.endswith('.SW'):
        return 'Switzerland'
    elif ticker_upper.endswith('.HK'):
        return 'Hong Kong'
    elif ticker_upper.endswith('.T'):
        return 'Japan'
    elif ticker_upper.endswith('.AX'):
        return 'Australia'
    elif ticker_upper.endswith('.TO'):
        return 'Canada'
    
    return 'United States'

def _determine_region_from_country_or_exchange(country, exchange, ticker):
    exchange_to_region = {
        'NYQ': 'US',
        'NMS': 'US',
        'NGM': 'US',
        'NCM': 'US',
        'PCX': 'US',
        'ASE': 'US',
        'BATS': 'US',
        'LSE': 'UK',
        'LON': 'UK',
        'FRA': 'Europe',
        'ETR': 'Europe',
        'GER': 'Europe',
        'PAR': 'Europe',
        'EPA': 'Europe',
        'AMS': 'Europe',
        'BRU': 'Europe',
        'SWX': 'Europe',
        'VIE': 'Europe',
        'HKG': 'Asia',
        'SHA': 'Asia',
        'SHZ': 'Asia',
        'JPX': 'Asia',
        'TYO': 'Asia',
        'KRX': 'Asia',
        'ASX': 'Australia',
        'TSX': 'Canada',
        'TSE': 'Canada',
    }
    
    if exchange:
        exchange_upper = exchange.upper()
        for ex_code, region in exchange_to_region.items():
            if ex_code in exchange_upper:
                return region
    
    ticker_upper = ticker.upper()
    if ticker_upper.endswith('.L'):
        return 'UK'
    elif ticker_upper.endswith('.DE') or ticker_upper.endswith('.F') or ticker_upper.endswith('.PA') or ticker_upper.endswith('.AS') or ticker_upper.endswith('.BR') or ticker_upper.endswith('.SW'):
        return 'Europe'
    elif ticker_upper.endswith('.HK'):
        return 'Asia'
    elif ticker_upper.endswith('.T'):
        return 'Asia'
    elif ticker_upper.endswith('.AX'):
        return 'Australia'
    elif ticker_upper.endswith('.TO'):
        return 'Canada'
    
    if country:
        country_lower = country.lower()
        if country_lower in ['united states', 'us', 'usa']:
            return 'US'
        elif country_lower in ['united kingdom', 'uk', 'gb']:
            return 'UK'
        elif country_lower in ['germany', 'france', 'netherlands', 'belgium', 'switzerland', 'spain', 'italy', 'ireland']:
            return 'Europe'
        elif country_lower in ['china', 'japan', 'hong kong', 'singapore', 'south korea', 'taiwan', 'india']:
            return 'Asia'
        elif country_lower in ['canada']:
            return 'Canada'
        elif country_lower in ['australia']:
            return 'Australia'
    
    try:
        ticker_info = yf.Ticker(ticker).info
        info_country = ticker_info.get('country', '')
        
        if info_country:
            country_lower = info_country.lower()
            if country_lower in ['united states', 'us', 'usa']:
                return 'US'
            elif country_lower in ['united kingdom', 'uk', 'gb']:
                return 'UK'
            elif country_lower in ['germany', 'france', 'netherlands', 'belgium', 'switzerland', 'spain', 'italy', 'ireland']:
                return 'Europe'
            elif country_lower in ['china', 'japan', 'hong kong', 'singapore', 'south korea', 'taiwan', 'india']:
                return 'Asia'
            elif country_lower in ['canada']:
                return 'Canada'
            elif country_lower in ['australia']:
                return 'Australia'
    except:
        pass
    
    return 'US'

@st.cache_resource
def get_db_manager():
    return DatabaseManager("portfolio.db")

@st.cache_data(ttl=60*60)
def get_asset_current_value(ticker, quantity, asset_currency='USD', home_currency='EUR'):
    try:
        current_price = yf.Ticker(ticker).info.get('regularMarketPrice', None)
        if current_price is not None:
            value_in_asset_currency = current_price * quantity
            if asset_currency != home_currency:
                converted_value = CurrencyConverter.convert(value_in_asset_currency, asset_currency, home_currency)
                return converted_value if converted_value is not None else value_in_asset_currency
            return value_in_asset_currency
        return None
    except:
        return None

@st.cache_data(ttl=60*60*2)
def get_asset_metrics(ticker, quantity, purchase_price, asset_currency='USD', home_currency='EUR'):
    try:
        current_price = yf.Ticker(ticker).info.get('regularMarketPrice', None)
        if current_price is None:
            return None, None, None, None
        
        total_pnl = (current_price - purchase_price) * quantity
        total_pnl_pct = ((current_price - purchase_price) / purchase_price) * 100
        
        if asset_currency != home_currency:
            total_pnl_converted = CurrencyConverter.convert(total_pnl, asset_currency, home_currency)
            total_pnl = total_pnl_converted if total_pnl_converted is not None else total_pnl
        
        hist = yf.Ticker(ticker).history(period="2d")
        if hist.empty or len(hist) < 2:
            return total_pnl, total_pnl_pct, 0, 0
        
        yesterday_close = hist['Close'][-2]
        today_close = hist['Close'][-1]
        day_change = (today_close - yesterday_close) * quantity
        day_change_pct = ((today_close - yesterday_close) / yesterday_close) * 100 if yesterday_close != 0 else 0
        
        if asset_currency != home_currency:
            day_change_converted = CurrencyConverter.convert(day_change, asset_currency, home_currency)
            day_change = day_change_converted if day_change_converted is not None else day_change
        
        return total_pnl, total_pnl_pct, day_change, day_change_pct
    except Exception as e:
        print(f"Error getting metrics for {ticker}: {e}")
        return None, None, None, None

@st.cache_data(ttl=60*60)
def get_sparkline_data(ticker):
    try:
        hist = yf.Ticker(ticker).history(period="3mo", interval="4h")
        if not hist.empty:
            return hist['Close'].values.tolist()
    except:
        pass
    return None

@st.cache_data(ttl=60*60)
def get_holding_info(symbol):
    try:
        holding_ticker = yf.Ticker(symbol)
        holding_info = holding_ticker.info
        
        holding_name = holding_info.get('shortName', holding_info.get('longName', 'N/A'))
        current_price = holding_info.get('regularMarketPrice', None)
        
        day_change_pct = None
        try:
            hist = holding_ticker.history(period="2d")
            if not hist.empty and len(hist) >= 2:
                yesterday_close = hist['Close'][-2]
                today_close = hist['Close'][-1]
                day_change = today_close - yesterday_close
                day_change_pct = (day_change / yesterday_close) * 100 if yesterday_close != 0 else 0
        except:
            pass
        
        return {
            'name': holding_name,
            'price': current_price,
            'day_change_pct': day_change_pct
        }
    except Exception as e:
        print(f"Error fetching info for {symbol}: {e}")
        return None

@st.cache_data(ttl=60*60)
def get_heatmap_cached(ticker, period, interval):
    return generate_heatmap(ticker=ticker, period=period, interval=interval)

@st.cache_data(ttl=60*60)
def get_portfolio_chart_data(assets_tuple, start_date, end_date, candle_period):
    all_data = {}
    
    # Convert tuple back to list of dicts for processing
    assets_data = [{'ticker': ticker, 'quantity': quantity} for ticker, quantity in assets_tuple]
    
    for asset in assets_data:
        ticker = asset.get('ticker')
        quantity = asset.get('quantity', 0)
        if not ticker or quantity == 0:
            continue
        
        try:
            hist = yf.download(ticker, start=start_date, end=end_date, interval=candle_period, progress=False)
            if hist.empty:
                continue
            
            for idx, row in hist.iterrows():
                date_key = idx.strftime("%Y-%m-%d %H:%M:%S") if candle_period == "4h" else idx.strftime("%Y-%m-%d")
                if date_key not in all_data:
                    all_data[date_key] = {
                        'open': [], 'high': [], 'low': [], 'close': [], 'date': idx
                    }
                
                quantity_float = float(quantity)
                all_data[date_key]['open'].append(float(row['Open']) * quantity_float)
                all_data[date_key]['high'].append(float(row['High']) * quantity_float)
                all_data[date_key]['low'].append(float(row['Low']) * quantity_float)
                all_data[date_key]['close'].append(float(row['Close']) * quantity_float)
        except:
            continue
    
    return all_data

def main():
    dbManager = DatabaseManager("portfolio.db")
    
    if 'assets_data' not in st.session_state:
        st.session_state.assets_data = dbManager.get_all_assets()
    
    if 'home_currency' not in st.session_state:
        st.session_state.home_currency = 'EUR'
    
    if 'expanded_assets' not in st.session_state:
        st.session_state.expanded_assets = set()
    
    assets_data = st.session_state.assets_data

    # Home Currency Selector
    st.sidebar.markdown("### Settings")
    home_currency = st.sidebar.selectbox(
        "Home Currency",
        CurrencyConverter.get_supported_currencies(),
        index=CurrencyConverter.get_supported_currencies().index(st.session_state.home_currency)
    )
    
    if home_currency != st.session_state.home_currency:
        st.session_state.home_currency = home_currency
        get_asset_current_value.clear()
        get_asset_metrics.clear()
        st.rerun()
    
    currency_symbol = CurrencyConverter.get_currency_symbol(home_currency)

    if st.sidebar.button("Update Assets Data"):
        assets_data = dbManager.get_all_assets()
        st.session_state.assets_data = assets_data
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
        
            # Update assets but do not fetch news from remote APIs in the frontend
            update_assets_loop(assets=assets_objects, db_manager=dbManager, fetch_news=False)
        st.success("Assets updated successfully!")
        get_asset_current_value.clear()
        get_asset_metrics.clear()
        get_sparkline_data.clear()
        st.rerun()


    PERIOD = st.sidebar.selectbox("Period", ["1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max"], index=3)
    CANDLE_PERIOD = st.sidebar.selectbox("Candle Interval", ["4h","1d", "5d", "1wk", "1mo", "3mo"], index=1)
    INDICATORS = st.sidebar.multiselect("Indicators", ["SMA", "EMA", "WMA", "MACD", "RSI", "Bollinger Bands", "Time Profile", "Volume Profile", "VWAP", "Clean Closes"], default=["VWAP"])

    asset = None
    
    # Add New Asset Form - always visible in expander
    with st.sidebar.expander("Add New Asset"):
        # Search type selection
        search_type = st.radio("Search by:", ["Ticker", "ISIN"], horizontal=True, key="search_type")
        
        # Initialize session state for search results
        if 'search_results' not in st.session_state:
            st.session_state.search_results = []
        if 'selected_asset_info' not in st.session_state:
            st.session_state.selected_asset_info = None
        
        # Search input
        search_query = st.text_input(
            f"Enter {search_type}:",
            value="AAPL" if search_type == "Ticker" else "",
            key="search_input"
        )
        
        # Search button
        if st.button("Search", key="search_btn"):
            if search_query.strip():
                with st.spinner(f"Searching for {search_query}..."):
                    results = search_ticker_info(
                        search_query.strip(),
                        "ticker" if search_type == "Ticker" else "isin"
                    )
                    st.session_state.search_results = results
                    if results:
                        st.success(f"Found {len(results)} result(s)")
                    else:
                        st.warning("No results found. Try a different search term.")
        
        # Display search results as selectable options
        if st.session_state.search_results:
            st.markdown("**Select from results:**")
            
            # Create selection options
            options = []
            for idx, result in enumerate(st.session_state.search_results):
                option_text = f"{result['ticker']} - {result['name']} ({result['exchange']}) [{result['type']}]"
                options.append(option_text)
            
            selected_option = st.selectbox(
                "Available listings:",
                options,
                key="asset_selector"
            )
            
            # Get the selected asset info
            selected_idx = options.index(selected_option)
            st.session_state.selected_asset_info = st.session_state.search_results[selected_idx]
            
            # Show selected asset details
            selected = st.session_state.selected_asset_info
            asset_currency = selected.get('currency', 'USD')
            asset_price = selected.get('price', 'N/A')
            
            asset_price_display = f"{CurrencyConverter.get_currency_symbol(asset_currency)}{asset_price:,.2f}" if isinstance(asset_price, (int, float)) else str(asset_price)
            
            st.info(f"""
**Selected Asset:**
- **Ticker:** {selected['ticker']}
- **Name:** {selected['name']}
- **Exchange:** {selected['exchange']}
- **ISIN:** {selected['isin']}
- **Currency:** {asset_currency}
- **Price:** {asset_price_display}
            """)
        
        # Asset purchase form
        if st.session_state.selected_asset_info:
            st.markdown("---")
            st.markdown("**Purchase Details:**")
            
            with st.form("Add Asset Form", clear_on_submit=False):
                selected = st.session_state.selected_asset_info
                asset_currency = selected.get('currency', 'USD')
                default_price = selected.get('price', 100.00) if isinstance(selected.get('price'), (int, float)) else 100.00
                
                # Display read-only info
                st.text_input("Ticker", value=selected['ticker'], disabled=True, key="form_ticker")
                st.text_input("ISIN", value=selected['isin'], disabled=True, key="form_isin")
                st.text_input("Exchange", value=selected['exchange'], disabled=True, key="form_exchange")
                st.text_input("Asset Currency", value=asset_currency, disabled=True, key="form_currency")
                
                # User input fields
                st.markdown(f"**Enter purchase price in {asset_currency} ({CurrencyConverter.get_currency_symbol(asset_currency)})**")
                purchase_price = st.number_input(
                    f"Purchase Price ({asset_currency})", 
                    min_value=0.0, 
                    format="%.2f", 
                    value=float(default_price), 
                    key="form_price"
                )
                quantity = st.number_input("Quantity", min_value=1, step=1, value=1, key="form_quantity")
                date = st.date_input("Purchase Date", key="form_date")
                
                submitted = st.form_submit_button("Add to Portfolio")
                
                if submitted:
                    try:
                        date_str = date.strftime("%Y-%m-%d")
                        asset_currency = selected.get('currency', 'USD')
                        
                        with st.spinner(f"Loading {selected['ticker']} data..."):
                            new_asset = Asset(
                                ticker=selected['ticker'],
                                isin=selected['isin'] if selected['isin'] != 'N/A' else '',
                                purchase_price=purchase_price,
                                quantity=quantity,
                                date=date_str,
                                exchange=selected['exchange'],
                                currency=asset_currency
                            )
                        
                        print("Adding new asset:", new_asset)
                        
                        with st.spinner("Saving asset to database..."):
                            asset_id = dbManager.save_asset(new_asset)
                        
                        st.success(f"Asset {selected['ticker']} added successfully!")
                        
                        st.session_state.search_results = []
                        st.session_state.selected_asset_info = None
                        st.session_state.assets_data = dbManager.get_all_assets()
                        get_asset_current_value.clear()
                        get_asset_metrics.clear()
                        get_sparkline_data.clear()
                        
                        import time
                        time.sleep(1)
                        st.rerun()
                        
                    except Exception as e:
                        st.error(f"Error adding asset: {str(e)}")
                        print(f"Error details: {e}")
                        import traceback
                        traceback.print_exc()

    overview, news_col = st.columns([3, 1])
    with overview:
        st.subheader("Portfolio Overview")
        
        # Chart options
        chart_options = {
            "layout": {
                "textColor": '#d1d5db',
                "background": {
                    "type": 'solid',
                    "color": '#111827'
                }
            },
            "grid": {
                "vertLines": {
                    "visible": False
                },
                "horzLines": {
                    "visible": False
                }
            },
            "timeScale": {
                "timeVisible": True,
                "secondsVisible": False,
            }
        }
        
        with st.spinner("Loading portfolio chart..."):
            end_date = datetime.now()
            if PERIOD == "1mo":
                start_date = end_date - timedelta(days=30)
            elif PERIOD == "3mo":
                start_date = end_date - timedelta(days=90)
            elif PERIOD == "6mo":
                start_date = end_date - timedelta(days=180)
            elif PERIOD == "1y":
                start_date = end_date - timedelta(days=365)
            elif PERIOD == "2y":
                start_date = end_date - timedelta(days=730)
            elif PERIOD == "5y":
                start_date = end_date - timedelta(days=1825)
            elif PERIOD == "10y":
                start_date = end_date - timedelta(days=3650)
            elif PERIOD == "ytd":
                start_date = datetime(end_date.year, 1, 1)
            else:
                start_date = end_date - timedelta(days=10000)
            
            # Use cached function instead of session state
            # Convert assets to tuple for caching (lists aren't hashable)
            assets_tuple = tuple((a.get('ticker'), a.get('quantity', 0)) for a in assets_data)
            all_data = get_portfolio_chart_data(
                assets_tuple,
                start_date,
                end_date,
                CANDLE_PERIOD
            )
            
            # Build candlestick data for indicators
            portfolio_candlestick_data = []
            sorted_dates = sorted(all_data.keys())
            for date_key in sorted_dates:
                date_obj = all_data[date_key]['date']
                closes = all_data[date_key]['close']
                if not closes:
                    continue
                
                portfolio_candlestick_data.append({
                    "time": int(date_obj.timestamp()),
                    "open": float(sum(all_data[date_key]['open'])),
                    "high": float(sum(all_data[date_key]['high'])),
                    "low": float(sum(all_data[date_key]['low'])),
                    "close": float(sum(closes)),
                })
            
            # Calculate indicators on portfolio data
            additional_series = []
            if INDICATORS and portfolio_candlestick_data:
                indicator_series = get_indicators(portfolio_candlestick_data, INDICATORS)
                if indicator_series:
                    additional_series.extend(indicator_series)
            
            # Get the final chart with indicators
            series_data = get_portfolio_value_candlestick(assets_data, PERIOD, CANDLE_PERIOD, additional_series=additional_series)
        
        if series_data:
            try:
                chart_config = [
                    {
                        "chart": chart_options,
                        "series": series_data
                    }
                ]
                renderLightweightCharts(chart_config, 'portfolio_main_chart')
            except Exception as e:
                st.error(f"Error rendering portfolio chart: {e}")
                st.info("Make sure streamlit-lightweight-charts is installed")
        else:
            st.info("No data available for the selected period and interval")

        st.markdown("---")
        sector, region, asset_dist = st.columns(3)
        
        with sector:
            st.subheader("Sector Distribution")
            sector_data = defaultdict(float)
            for asset in assets_data:
                asset_currency = asset.get('currency', 'USD')
                current_value = get_asset_current_value(
                    asset.get('ticker'), 
                    asset.get('quantity', 0), 
                    asset_currency, 
                    home_currency
                )
                if current_value:
                    api_sector = asset.get('sector', 'Unknown Sector')
                    is_etf = asset.get('etf', False)
                    top10_holdings = asset.get('top10_holdings', None)
                    asset_sectors = get_enhanced_sector(
                        asset.get('ticker'), 
                        api_sector, 
                        is_etf=is_etf,
                        top10_holdings=top10_holdings
                    )
                    # Distribute value across all sectors
                    if isinstance(asset_sectors, list) and len(asset_sectors) > 0:
                        value_per_sector = current_value / len(asset_sectors)
                        for sector_name in asset_sectors:
                            sector_data[sector_name] += value_per_sector
                    else:
                        sector_data[asset_sectors] += current_value
            
            if sector_data:
                fig_sector = go.Figure(data=[go.Pie(
                    labels=list(sector_data.keys()),
                    values=list(sector_data.values()),
                    hole=.3,
                    marker_colors=['#26a69a', '#ef5350', '#4CAF50', '#2196F3', '#FF9800', '#9C27B0', 
                                 '#00BCD4', '#FFEB3B', '#E91E63', '#795548', '#607D8B', '#FFC107',
                                 '#673AB7', '#3F51B5', '#009688', '#8BC34A']
                )])
                fig_sector.update_layout(
                    showlegend=True,
                    height=400,
                    margin=dict(l=20, r=20, t=30, b=20),
                    legend=dict(
                        orientation="v",
                        yanchor="middle",
                        y=0.5,
                        xanchor="left",
                        x=1.02
                    )
                )
                st.plotly_chart(fig_sector, use_container_width=True)
            else:
                st.info("No sector data available")
        
        with region:
            st.subheader("Country Distribution")
            country_data = defaultdict(float)
            for asset in assets_data:
                asset_currency = asset.get('currency', 'USD')
                current_value = get_asset_current_value(
                    asset.get('ticker'), 
                    asset.get('quantity', 0), 
                    asset_currency, 
                    home_currency
                )
                if current_value:
                    api_region = asset.get('region', 'Unknown Region')
                    is_etf = asset.get('etf', False)
                    top10_holdings = asset.get('top10_holdings', None)
                    asset_countries = get_enhanced_region(
                        asset.get('ticker'), 
                        asset.get('exchange', ''),
                        api_region,
                        is_etf=is_etf,
                        top10_holdings=top10_holdings
                    )
                    # Distribute value across all countries
                    if isinstance(asset_countries, list) and len(asset_countries) > 0:
                        value_per_country = current_value / len(asset_countries)
                        for country_name in asset_countries:
                            country_data[country_name] += value_per_country
                    else:
                        country_data[asset_countries] += current_value
            
            if country_data:
                fig_country = go.Figure(data=[go.Pie(
                    labels=list(country_data.keys()),
                    values=list(country_data.values()),
                    hole=.3,
                    marker_colors=['#2196F3', '#4CAF50', '#FF9800', '#9C27B0', '#00BCD4', '#E91E63', 
                                 '#FFC107', '#795548', '#673AB7', '#3F51B5', '#03A9F4', '#009688',
                                 '#8BC34A', '#CDDC39', '#FFEB3B', '#F44336']
                )])
                fig_country.update_layout(
                    showlegend=True,
                    height=400,
                    margin=dict(l=20, r=20, t=30, b=20),
                    legend=dict(
                        orientation="v",
                        yanchor="middle",
                        y=0.5,
                        xanchor="left",
                        x=1.02
                    )
                )
                st.plotly_chart(fig_country, use_container_width=True)
            else:
                st.info("No country data available")
        
        with asset_dist:
            st.subheader("Asset Distribution")
            asset_percentages = {}
            
            for asset in assets_data:
                asset_currency = asset.get('currency', 'USD')
                current_value = get_asset_current_value(
                    asset.get('ticker'), 
                    asset.get('quantity', 0), 
                    asset_currency, 
                    home_currency
                )
                if current_value:
                    asset_name = f"{asset.get('ticker', 'Unknown')} - {asset.get('name', 'Unknown')}"
                    asset_percentages[asset_name] = current_value
            
            if asset_percentages:
                fig_assets = go.Figure(data=[go.Pie(
                    labels=list(asset_percentages.keys()),
                    values=list(asset_percentages.values()),
                    hole=.3,
                    textposition='inside',
                    textinfo='percent',
                    marker_colors=['#26a69a', '#ef5350', '#4CAF50', '#2196F3', '#FF9800', '#9C27B0', 
                                 '#00BCD4', '#FFEB3B', '#E91E63', '#795548', '#607D8B', '#FFC107',
                                 '#673AB7', '#3F51B5', '#009688', '#8BC34A']
                )])
                fig_assets.update_layout(
                    showlegend=True,
                    height=400,
                    margin=dict(l=20, r=20, t=30, b=20),
                    legend=dict(
                        orientation="v",
                        yanchor="middle",
                        y=0.5,
                        xanchor="left",
                        x=1.02
                    )
                )
                st.plotly_chart(fig_assets, use_container_width=True)
            else:
                st.info("No asset data available")

        st.markdown("---")
        st.subheader("Portfolio Assets")
        
        # Search and filter section
        search_col, sort_col, clear_col = st.columns([3, 2, 1])
        
        with search_col:
            search_query = st.text_input(
                "Search assets (Ticker or ISIN)",
                placeholder="Enter ticker or ISIN...",
                key="asset_search"
            )
        
        with sort_col:
            sort_by = st.selectbox(
                "Sort by",
                ["Default", "Total Value ↓", "Total Value ↑", "Total P/L ↓", "Total P/L ↑", 
                 "Total P/L % ↓", "Total P/L % ↑", "Day Change ↓", "Day Change ↑", "Ticker A-Z", "Ticker Z-A"],
                key="asset_sort"
            )
        
        with clear_col:
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("Clear", key="clear_search", use_container_width=True):
                st.session_state.asset_search = ""
                st.rerun()
        
        # Filter assets based on search
        filtered_assets = []
        for asset in assets_data:
            if search_query:
                ticker = asset.get('ticker', '').lower()
                isin = asset.get('isin', '').lower()
                name = asset.get('name', '').lower()
                query = search_query.lower()
                
                if query in ticker or query in isin or query in name:
                    filtered_assets.append(asset)
            else:
                filtered_assets.append(asset)
        
        # Calculate metrics for sorting
        assets_with_metrics = []
        for asset in filtered_assets:
            asset_currency = asset.get('currency', 'USD')
            current_value = get_asset_current_value(
                asset.get('ticker'), 
                asset.get('quantity', 0), 
                asset_currency, 
                home_currency
            )
            total_pnl, total_pnl_pct, day_change, day_change_pct = get_asset_metrics(
                asset.get('ticker'), 
                asset.get('quantity', 0), 
                asset.get('purchase_price', 0),
                asset_currency,
                home_currency
            )
            
            assets_with_metrics.append({
                'asset': asset,
                'current_value': current_value or 0,
                'total_pnl': total_pnl or 0,
                'total_pnl_pct': total_pnl_pct or 0,
                'day_change': day_change or 0,
                'ticker': asset.get('ticker', '')
            })
        
        # Sort assets
        if sort_by == "Total Value ↓":
            assets_with_metrics.sort(key=lambda x: x['current_value'], reverse=True)
        elif sort_by == "Total Value ↑":
            assets_with_metrics.sort(key=lambda x: x['current_value'])
        elif sort_by == "Total P/L ↓":
            assets_with_metrics.sort(key=lambda x: x['total_pnl'], reverse=True)
        elif sort_by == "Total P/L ↑":
            assets_with_metrics.sort(key=lambda x: x['total_pnl'])
        elif sort_by == "Total P/L % ↓":
            assets_with_metrics.sort(key=lambda x: x['total_pnl_pct'], reverse=True)
        elif sort_by == "Total P/L % ↑":
            assets_with_metrics.sort(key=lambda x: x['total_pnl_pct'])
        elif sort_by == "Day Change ↓":
            assets_with_metrics.sort(key=lambda x: x['day_change'], reverse=True)
        elif sort_by == "Day Change ↑":
            assets_with_metrics.sort(key=lambda x: x['day_change'])
        elif sort_by == "Ticker A-Z":
            assets_with_metrics.sort(key=lambda x: x['ticker'])
        elif sort_by == "Ticker Z-A":
            assets_with_metrics.sort(key=lambda x: x['ticker'], reverse=True)
        
        # Show results count
        if search_query:
            st.caption(f"Found {len(filtered_assets)} asset(s)")
        
        if not filtered_assets:
            st.info("No assets found matching your search criteria.")
            return
        
        # Summary statistics for filtered assets
        total_value = sum(x['current_value'] for x in assets_with_metrics)
        total_pnl_sum = sum(x['total_pnl'] for x in assets_with_metrics)
        total_day_change = sum(x['day_change'] for x in assets_with_metrics)
        
        summary_col1, summary_col2, summary_col3, summary_col4 = st.columns(4)
        with summary_col1:
            st.metric("Assets", len(filtered_assets))
        with summary_col2:
            st.metric("Total Value", f"{currency_symbol}{total_value:,.2f}")
        with summary_col3:
            st.metric(
                "Total P/L", 
                f"{currency_symbol}{total_pnl_sum:,.2f}",
                delta=f"{total_pnl_sum:+,.2f}",
                delta_color="normal" if total_pnl_sum >= 0 else "inverse"
            )
        with summary_col4:
            st.metric(
                "Day Change", 
                f"{currency_symbol}{total_day_change:,.2f}",
                delta=f"{total_day_change:+,.2f}",
                delta_color="normal" if total_pnl_sum >= 0 else "inverse"
            )
        
        # Header row
        st.markdown("---")
        with st.container():
            small_chart, ticker_col, value_col, total_pnl_col, total_pnl_pct_col, current_day_change_value_col, current_day_change_pct_col = st.columns([1, 1, 1, 1, 1, 1, 1])
            
            with small_chart:
                st.markdown("**Chart**")
            with ticker_col:
                st.markdown("**Ticker**" + (" ▼" if "Ticker" in sort_by and "↓" in sort_by else " ▲" if "Ticker" in sort_by else ""))
            with value_col:
                st.markdown("**Value**" + (" ▼" if "Total Value ↓" == sort_by else " ▲" if "Total Value ↑" == sort_by else ""))
            with total_pnl_col:
                st.markdown("**Total P/L**" + (" ▼" if "Total P/L ↓" == sort_by else " ▲" if "Total P/L ↑" == sort_by else ""))
            with total_pnl_pct_col:
                st.markdown("**Total P/L %**" + (" ▼" if "Total P/L % ↓" == sort_by else " ▲" if "Total P/L % ↑" == sort_by else ""))
            with current_day_change_value_col:
                st.markdown("**Day Change**" + (" ▼" if "Day Change ↓" == sort_by else " ▲" if "Day Change ↑" == sort_by else ""))
            with current_day_change_pct_col:
                st.markdown("**Day Change %**")
        
        st.divider()
        
        # Asset rows - use sorted and filtered list
        for asset_data in assets_with_metrics:
            asset = asset_data['asset']
            asset_obj = Asset(
                ticker=asset['ticker'],
                isin=asset['isin'],
                purchase_price=asset['purchase_price'],
                quantity=asset['quantity'],
                date=asset['date'],
                exchange=asset['exchange'],
                currency=asset.get('currency', 'USD')
            )
            
            asset_currency = asset.get('currency', 'USD')
            
            with st.container():
                small_chart, ticker_col, value_col, total_pnl_col, total_pnl_pct_col, current_day_change_value_col, current_day_change_pct_col = st.columns([1, 1, 1, 1, 1, 1, 1])
                
                with small_chart:
                    chart_data = get_sparkline_data(asset['ticker'])
                    if chart_data:
                        spark_color = '#4CAF50' if chart_data[-1] >= chart_data[0] else '#F44336'
                        
                        min_price = min(chart_data)
                        max_price = max(chart_data)
                        
                        fig_spark = go.Figure()
                        fig_spark.add_trace(go.Scatter(
                            y=chart_data,
                            mode='lines',
                            line=dict(color=spark_color, width=1.5),
                            fill='tozeroy',
                            fillcolor=f'rgba({int(spark_color[1:3], 16)}, {int(spark_color[3:5], 16)}, {int(spark_color[5:7], 16)}, 0.2)'
                        ))
                        fig_spark.update_layout(
                            showlegend=False,
                            height=32,
                            margin=dict(l=0, r=0, t=0, b=0),
                            xaxis=dict(visible=False),
                            yaxis=dict(
                                visible=False,
                                range=[min_price, max_price]
                            ),
                            paper_bgcolor='rgba(0,0,0,0)',
                            plot_bgcolor='rgba(0,0,0,0)'
                        )
                        st.plotly_chart(fig_spark, use_container_width=True, key=f"spark_{asset['ticker']}")
                    else:
                        st.write("—")
                
                with ticker_col:
                    st.markdown(f"**{asset.get('ticker', 'N/A')}**")
                
                current_value = get_asset_current_value(
                    asset.get('ticker'), 
                    asset.get('quantity', 0), 
                    asset_currency, 
                    home_currency
                )
                with value_col:
                    if current_value:
                        st.markdown(f"{currency_symbol}{current_value:,.2f}")
                    else:
                        st.markdown("N/A")
                
                total_pnl, total_pnl_pct, day_change, day_change_pct = get_asset_metrics(
                    asset.get('ticker'), 
                    asset.get('quantity', 0), 
                    asset.get('purchase_price', 0),
                    asset_currency,
                    home_currency
                )
                
                with total_pnl_col:
                    if total_pnl is not None:
                        if total_pnl >= 0:
                            st.markdown(f"<span style='color: #4CAF50;'>+{currency_symbol}{total_pnl:,.2f}</span>", unsafe_allow_html=True)
                        else:
                            st.markdown(f"<span style='color: #F44336;'>-{currency_symbol}{-total_pnl:,.2f}</span>", unsafe_allow_html=True)
                    else:
                        st.markdown("N/A")
                
                with total_pnl_pct_col:
                    if total_pnl_pct is not None:
                        if total_pnl_pct >= 0:
                            st.markdown(f"<span style='color: #4CAF50;'>+{total_pnl_pct:.2f}%</span>", unsafe_allow_html=True)
                        else:
                            st.markdown(f"<span style='color: #F44336;'>{total_pnl_pct:.2f}%</span>", unsafe_allow_html=True)
                    else:
                        st.markdown("N/A")
                
                with current_day_change_value_col:
                    if day_change is not None:
                        if day_change >= 0:
                            st.markdown(f"<span style='color: #4CAF50;'>+{currency_symbol}{day_change:,.2f}</span>", unsafe_allow_html=True)
                        else:
                            st.markdown(f"<span style='color: #F44336;'>-{currency_symbol}{-day_change:,.2f}</span>", unsafe_allow_html=True)
                    else:
                        st.markdown("N/A")
                
                with current_day_change_pct_col:
                    if day_change_pct is not None:
                        if day_change_pct >= 0:
                            st.markdown(f"<span style='color: #4CAF50;'>+{day_change_pct:.2f}%</span>", unsafe_allow_html=True)
                        else:
                            st.markdown(f"<span style='color: #F44336;'>{day_change_pct:.2f}%</span>", unsafe_allow_html=True)
                    else:
                        st.markdown("N/A")
            
            with st.expander(f"View details for {asset.get('ticker', 'N/A')}", expanded=False):
                # Candlestick chart for individual asset
                st.subheader(f"{asset.get('name', 'N/A')} Price Chart")
                
                chart_type = st.selectbox(
                    "Chart Type",
                    ["Candlestick", "Volume Profile"],
                    key=f"chart_type_{asset.get('id', 0)}"
                )

                series_asset = None
                with st.spinner("Loading chart data..."):
                    # Get candlestick data once (cached)
                    if chart_type == "Volume Profile":
                        fig = get_heatmap_cached(ticker=asset.get('ticker'), period=PERIOD, interval=CANDLE_PERIOD)
                        if fig:
                            st.plotly_chart(fig, use_container_width=True)
                        else:
                            st.warning("No data available for Volume Profile")
                    else:
                        candlestick_data = get_candlestick_data(asset.get('ticker'), PERIOD, CANDLE_PERIOD)
                        
                        # Get indicators
                        additional_series = []
                        if INDICATORS and candlestick_data:
                            indicator_series = get_indicators(candlestick_data, INDICATORS)
                            if indicator_series:
                                additional_series.extend(indicator_series)
                        
                        series_asset = get_individual_asset_candlestick(
                            asset, PERIOD, CANDLE_PERIOD, 
                            additional_series=additional_series,
                            candlestick_data=candlestick_data  # Pass pre-fetched data
                        )
                
                if series_asset and len(series_asset) > 0:
                    # Create a container with explicit space for the chart
                    chart_container = st.container()
                    with chart_container:
                        chart_options = {
                            "layout": {
                                "textColor": '#d1d5db',
                                "background": {
                                    "type": 'solid',
                                    "color": '#111827'
                                }
                            },
                            "grid": {
                                "vertLines": {
                                    "visible": False
                                },
                                "horzLines": {
                                    "visible": False
                                }
                            },
                            "timeScale": {
                                "timeVisible": True,
                                "secondsVisible": False,
                            },
                            "height": 500
                        }
                        
                        try:
                            asset_chart_key = f"asset_detail_{asset.get('ticker', 'unknown')}_{asset.get('id', 0)}"
                            chart_config = [
                                {
                                    "chart": chart_options,
                                    "series": series_asset
                                }
                            ]
                            renderLightweightCharts(chart_config, asset_chart_key)
                        except Exception as e:
                            st.error(f"Error rendering chart: {e}")
                            import traceback
                            st.code(traceback.format_exc())
                else:
                    st.warning(f"No chart data available")
                
                st.markdown("---")

                # Collect news for this specific asset
                all_news = []
                current_ticker = asset.get('ticker')
                for news_item in asset.get('news', []):
                    all_news.append(news_item)
                
                # Sort by date_published (newest first)
                all_news.sort(key=lambda x: x.get('date_published', ''), reverse=True)
                
                # Display news in 3-column grid
                if all_news:
                    st.subheader("Recent News")
                    
                    # Show only first 6 news items by default
                    show_all_news = st.checkbox("Show all news", key=f"show_all_news_{asset.get('id')}")
                    news_to_show = all_news if show_all_news else all_news[:6]
                    
                    # Process news in groups of 3
                    for i in range(0, len(news_to_show), 3):
                        cols = st.columns(3)
                        for col_idx, col in enumerate(cols):
                            news_idx = i + col_idx
                            if news_idx < len(news_to_show):
                                news_item = news_to_show[news_idx]
                                with col:
                                    with st.container(border=True):
                                        # Title
                                        st.markdown(f"**{news_item.get('title', 'N/A')[:80]}...**" if len(news_item.get('title', '')) > 80 else f"**{news_item.get('title', 'N/A')}**")
                                        
                                        # Sentiment indicator
                                        sentiment = news_item.get('sentiment', 0)
                                        if sentiment > 0.3:
                                            st.markdown(f"<span style='color: #4CAF50; font-weight: bold;'>Positive ({sentiment:.2f})</span>", unsafe_allow_html=True)
                                        elif sentiment < -0.3:
                                            st.markdown(f"<span style='color: #F44336; font-weight: bold;'>Negative ({sentiment:.2f})</span>", unsafe_allow_html=True)
                                        else:
                                            st.markdown(f"<span style='color: #9E9E9E; font-weight: bold;'>Neutral ({sentiment:.2f})</span>", unsafe_allow_html=True)
                                        
                                        # Metadata
                                        author = news_item.get('author', 'Unknown')
                                        date = news_item.get('date_published', 'N/A')
                                        st.caption(f"📰 {author}")
                                        st.caption(f"{date}")
                                        
                                        # Summary
                                        summary = news_item.get('summary', '')
                                        if summary:
                                            st.caption(summary[:150] + "..." if len(summary) > 150 else summary)
                                        
                                        # Show content in expandable section
                                        if news_item.get('content', ''):
                                            with st.expander("Read more"):
                                                st.write(news_item.get('content', 'No content available'))
                    
                st.markdown("---")
                st.header(f"Details for {asset.get('ticker', 'N/A')}")
                detail_col1, detail_col2, detail_col3 = st.columns(3)
                
                asset_curr_symbol = CurrencyConverter.get_currency_symbol(asset_currency)
                purchase_price_home = CurrencyConverter.convert(
                    asset.get('purchase_price', 0), 
                    asset_currency, 
                    home_currency
                )
                
                with detail_col1:
                    st.write(f"**Name:** {asset.get('name', 'N/A')}")
                    st.write(f"**Purchase Price:** {asset_curr_symbol}{asset.get('purchase_price', 0):.2f}")
                    if purchase_price_home and asset_currency != home_currency:
                        st.caption(f"≈ {currency_symbol}{purchase_price_home:.2f}")
                    st.write(f"**Quantity:** {asset.get('quantity', 0)}")
                with detail_col2:
                    st.write(f"**Sector:** {asset.get('sector', 'N/A')}")
                    st.write(f"**Region:** {asset.get('region', 'N/A')}")
                    st.write(f"**ISIN:** {asset.get('isin', 'N/A')}")
                with detail_col3:
                    st.write(f"**Exchange:** {asset.get('exchange', 'N/A')}")
                    st.write(f"**Purchase Date:** {asset.get('date', 'N/A')}")
                    st.write(f"**Currency:** {asset_currency}")
                
                if asset.get('etf'):
                    st.markdown("---")
                    st.subheader("ETF Information")
                    etf_col1, etf_col2 = st.columns(2)
                    with etf_col1:
                        ter = asset_obj.get_ter()
                        st.write(f"**TER (Total Expense Ratio):** {ter}")
                    with etf_col2:
                        dist_policy = asset_obj.get_distribution_policy()
                        st.write(f"**Distribution Policy:** {dist_policy}")
                    st.markdown(f"[More info on ETFs](https://www.justetf.com/en/etf-profile.html?isin={asset.get('isin', 'N/A')})")
                    
                    if asset.get('top10_holdings'):
                        st.markdown("---")
                        st.subheader("Top 10 Holdings")
                        
                        holdings_data = asset.get('top10_holdings')
                        if holdings_data:
                            # First show the pie chart for overall distribution
                            holding_symbols = [h[0] for h in holdings_data[:10]]
                            holding_percentages = [h[1] * 100 if isinstance(h[1], float) and h[1] <= 1 else h[1] for h in holdings_data[:10]]
                            
                            fig_holdings = go.Figure(data=[go.Pie(
                                labels=holding_symbols,
                                values=holding_percentages,
                                hole=.3,
                                textposition='inside',
                                textinfo='percent+label',
                                marker_colors=['#26a69a', '#ef5350', '#4CAF50', '#2196F3', '#FF9800', 
                                               '#9C27B0', '#00BCD4', '#FFEB3B', '#E91E63', '#795548']
                            )])
                            fig_holdings.update_layout(
                                showlegend=False,
                                height=350,
                                margin=dict(l=10, r=10, t=10, b=10)
                            )
                            st.plotly_chart(fig_holdings, use_container_width=True, key=f"holdings_pie_{asset.get('id', 0)}_{asset.get('ticker', 'unknown')}")
                            
                            # Only show detailed holdings if user wants to see them
                            if st.checkbox("Show detailed holdings information", key=f"show_holdings_{asset.get('id')}"):
                                st.markdown("---")
                                
                                # Detailed holdings table with charts and metrics
                                st.markdown("**Detailed Holdings Information:**")
                            
                            # Header row
                            with st.container():
                                h_chart, h_ticker, h_name, h_weight, h_price, h_change = st.columns([1, 1, 2, 1, 1, 1])
                                with h_chart:
                                    st.markdown("**Chart**")
                                with h_ticker:
                                    st.markdown("**Ticker**")
                                with h_name:
                                    st.markdown("**Name**")
                                with h_weight:
                                    st.markdown("**Weight**")
                                with h_price:
                                    st.markdown("**Price**")
                                with h_change:
                                    st.markdown("**Day Change**")
                            
                            st.markdown("---")
                            
                            # Display each holding with detailed info
                            for idx, (symbol, percentage) in enumerate(holdings_data[:10], 1):
                                try:
                                    # Get holding info using cached function
                                    holding_data = get_holding_info(symbol)
                                    
                                    if holding_data:
                                        holding_name = holding_data['name']
                                        current_price = holding_data['price']
                                        day_change_pct = holding_data['day_change_pct']
                                    else:
                                        holding_name = 'N/A'
                                        current_price = None
                                        day_change_pct = None
                                    
                                    # Get sparkline data
                                    sparkline_data = get_sparkline_data(symbol)
                                    
                                    pct_display = f"{percentage * 100:.2f}%" if isinstance(percentage, float) and percentage <= 1 else f"{percentage:.2f}%"
                                    
                                    with st.container():
                                        h_chart, h_ticker, h_name, h_weight, h_price, h_change = st.columns([1, 1, 2, 1, 1, 1])
                                        
                                        with h_chart:
                                            if sparkline_data:
                                                spark_color = '#4CAF50' if sparkline_data[-1] >= sparkline_data[0] else '#F44336'
                                                
                                                min_price = min(sparkline_data)
                                                max_price = max(sparkline_data)
                                                
                                                fig_spark = go.Figure()
                                                fig_spark.add_trace(go.Scatter(
                                                    y=sparkline_data,
                                                    mode='lines',
                                                    line=dict(color=spark_color, width=1.5),
                                                    fill='tozeroy',
                                                    fillcolor=f'rgba({int(spark_color[1:3], 16)}, {int(spark_color[3:5], 16)}, {int(spark_color[5:7], 16)}, 0.2)'
                                                ))
                                                fig_spark.update_layout(
                                                    showlegend=False,
                                                    height=32,
                                                    margin=dict(l=0, r=0, t=0, b=0),
                                                    xaxis=dict(visible=False),
                                                    yaxis=dict(
                                                        visible=False,
                                                        range=[min_price, max_price]
                                                    ),
                                                    paper_bgcolor='rgba(0,0,0,0)',
                                                    plot_bgcolor='rgba(0,0,0,0)'
                                                )
                                                st.plotly_chart(fig_spark, use_container_width=True, key=f"holding_spark_{asset.get('id')}_{symbol}_{idx}")
                                            else:
                                                st.write("—")
                                        
                                        with h_ticker:
                                            st.markdown(f"**{symbol}**")
                                        
                                        with h_name:
                                            st.write(holding_name[:30] + "..." if len(holding_name) > 30 else holding_name)
                                        
                                        with h_weight:
                                            st.write(pct_display)
                                        
                                        with h_price:
                                            if current_price:
                                                st.write(f"${current_price:,.2f}")
                                            else:
                                                st.write("N/A")
                                        
                                        with h_change:
                                            if day_change_pct is not None:
                                                if day_change_pct >= 0:
                                                    st.markdown(f"<span style='color: #4CAF50;'>+{day_change_pct:.2f}%</span>", unsafe_allow_html=True)
                                                else:
                                                    st.markdown(f"<span style='color: #F44336;'>{day_change_pct:.2f}%</span>", unsafe_allow_html=True)
                                            else:
                                                st.write("N/A")
                                    
                                    if idx < len(holdings_data):
                                        st.divider()
                                        
                                except Exception as e:
                                    # Fallback display if we can't fetch data
                                    with st.container():
                                        h_chart, h_ticker, h_name, h_weight, h_price, h_change = st.columns([1, 1, 2, 1, 1, 1])
                                        
                                        with h_chart:
                                            st.write("—")
                                        with h_ticker:
                                            st.markdown(f"**{symbol}**")
                                        with h_name:
                                            st.write("N/A")
                                        with h_weight:
                                            pct_display = f"{percentage * 100:.2f}%" if isinstance(percentage, float) and percentage <= 1 else f"{percentage:.2f}%"
                                            st.write(pct_display)
                                        with h_price:
                                            st.write("N/A")
                                        with h_change:
                                            st.write("N/A")
                                    
                                    if idx < len(holdings_data):
                                        st.divider()
                                    
                                    print(f"Error fetching data for holding {symbol}: {e}")
                        else:
                            st.info("Holdings data not available")
                    else:
                        st.info("Holdings information not available for this ETF")
                
                st.markdown("---")
                st.subheader("Asset Actions")
                action_col1, action_col2 = st.columns(2)
                
                with action_col1:
                    if st.button("Modify Asset", key=f"modify_{asset.get('id')}"):
                        st.session_state[f"modify_asset_{asset.get('id')}"] = True
                
                with action_col2:
                    if st.button("Remove Asset", key=f"remove_{asset.get('id')}", type="secondary"):
                        if st.button("Confirm Remove", key=f"confirm_remove_{asset.get('id')}", type="secondary"):
                            try:
                                dbManager.delete_asset(asset.get('id'))
                                st.success(f"Asset {asset.get('ticker')} removed successfully!")
                                st.session_state.assets_data = dbManager.get_all_assets()
                                get_asset_current_value.clear()
                                get_asset_metrics.clear()
                                get_sparkline_data.clear()
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error removing asset: {str(e)}")
                
                if st.session_state.get(f"modify_asset_{asset.get('id')}", False):
                    st.markdown("---")
                    st.subheader("Modify Asset")
                    
                    with st.form(f"modify_form_{asset.get('id')}"):
                        new_quantity = st.number_input(
                            "Quantity",
                            min_value=0.0,
                            value=float(asset.get('quantity', 0)),
                            key=f"mod_quantity_{asset.get('id')}"
                        )
                        new_purchase_price = st.number_input(
                            "Purchase Price",
                            min_value=0.0,
                            format="%.2f",
                            value=float(asset.get('purchase_price', 0)),
                            key=f"mod_price_{asset.get('id')}"
                        )
                        new_date = st.date_input(
                            "Purchase Date",
                            value=datetime.strptime(asset.get('date', datetime.now().strftime("%Y-%m-%d")), "%Y-%m-%d").date(),
                            key=f"mod_date_{asset.get('id')}"
                        )
                        
                        submit_modify = st.form_submit_button("Save Changes")
                        
                        if submit_modify:
                            try:
                                new_date_str = new_date.strftime("%Y-%m-%d")
                                dbManager.update_asset(
                                    asset.get('id'),
                                    quantity=new_quantity,
                                    purchase_price=new_purchase_price,
                                    date=new_date_str
                                )
                                st.success("Asset updated successfully!")
                                st.session_state[f"modify_asset_{asset.get('id')}"] = False
                                st.session_state.assets_data = dbManager.get_all_assets()
                                get_asset_current_value.clear()
                                get_asset_metrics.clear()
                                get_sparkline_data.clear()
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error updating asset: {str(e)}")
            
            st.divider()
    
    # Collect all news once (before using in sidebar and tabs)
    if 'all_news_cache' not in st.session_state or st.session_state.get('news_cache_version') != len(assets_data):
        all_news_detailed = []
        for asset in assets_data:
            asset_id = asset.get('id')
            asset_ticker = asset.get('ticker')
            asset_name = asset.get('name')
            for news_item in asset.get('news', []):
                news_item['asset_id'] = asset_id
                news_item['asset_ticker'] = asset_ticker
                news_item['asset_name'] = asset_name
                all_news_detailed.append(news_item)
        
        all_news_detailed.sort(key=lambda x: x.get('date_published', ''), reverse=True)
        st.session_state.all_news_cache = all_news_detailed
        st.session_state.news_cache_version = len(assets_data)
    else:
        all_news_detailed = st.session_state.all_news_cache
    
    with news_col:
        st.subheader("Latest News")
        
        if all_news_detailed:
            for news_item in all_news_detailed[:5]:
                with st.container(border=True):
                    col1, col2 = st.columns([3, 1])
                    
                    with col1:
                        st.markdown(f"**{news_item.get('title', 'N/A')}**")
                        
                        author = news_item.get('author', 'Unknown')
                        date = news_item.get('date_published', 'N/A')
                        ticker = news_item.get('asset_ticker', 'N/A')
                        st.caption(f"📰 {author} | {ticker} | {date}")
                        
                        summary = news_item.get('summary', '')
                        if summary:
                            st.write(summary)
                    
                    with col2:
                        sentiment = news_item.get('sentiment', 0)
                        if sentiment > 0.3:
                            st.markdown(f"<span style='color: #4CAF50; font-weight: bold;'>Positive ({sentiment:.2f})</span>", unsafe_allow_html=True)
                        elif sentiment < -0.3:
                            st.markdown(f"<span style='color: #F44336; font-weight: bold;'>Negative ({sentiment:.2f})</span>", unsafe_allow_html=True)
                        else:
                            st.markdown(f"<span style='color: #9E9E9E; font-weight: bold;'>Neutral ({sentiment:.2f})</span>", unsafe_allow_html=True)
                    
                    if news_item.get('content', ''):
                        with st.expander("Read full article"):
                            st.write(news_item.get('content', 'No content available'))
        else:
            st.info("No news available yet")
    
    st.divider()
    
    # Use tabs to avoid rendering everything at once
    news_tab1, news_tab2 = st.tabs(["Latest News", "News Feed"])
    
    with news_tab1:
        st.subheader("Latest News")
        
        if all_news_detailed:
            with st.container():
                for idx, news_item in enumerate(all_news_detailed[:10]):
                    with st.container(border=True):
                        col1, col2, col3 = st.columns([2, 2, 1])
                        
                        with col1:
                            st.markdown(f"**{news_item.get('title', 'N/A')}**")
                        
                        with col2:
                            ticker = news_item.get('asset_ticker', 'N/A')
                            name = news_item.get('asset_name', 'N/A')
                            st.caption(f"{ticker} - {name}")
                        
                        with col3:
                            sentiment = news_item.get('sentiment', 0)
                            if sentiment > 0.3:
                                st.markdown(f"<span style='color: #4CAF50; font-weight: bold;'>Positive ({sentiment:.2f})</span>", unsafe_allow_html=True)
                            elif sentiment < -0.3:
                                st.markdown(f"<span style='color: #F44336; font-weight: bold;'>Negative ({sentiment:.2f})</span>", unsafe_allow_html=True)
                            else:
                                st.markdown(f"<span style='color: #9E9E9E; font-weight: bold;'>Neutral ({sentiment:.2f})</span>", unsafe_allow_html=True)
                        
                        author = news_item.get('author', 'Unknown')
                        date = news_item.get('date_published', 'N/A')
                        st.caption(f"📰 {author} | Published: {date}")
                        
                        summary = news_item.get('summary', '')
                        if summary:
                            st.info(f"**Summary:** {summary}")
                        
                        if news_item.get('content', ''):
                            with st.expander("Read full article"):
                                st.write(news_item.get('content', 'No content available'))
        else:
            st.info("No news available for your portfolio yet.")
    
    with news_tab2:
        if all_news_detailed:
            # Initialize filter session state
            if 'news_sentiment_filter' not in st.session_state:
                st.session_state.news_sentiment_filter = ["Positive", "Neutral", "Negative"]
            if 'news_ticker_filter' not in st.session_state:
                st.session_state.news_ticker_filter = list(set([n.get('asset_ticker') for n in all_news_detailed]))
            if 'news_page' not in st.session_state:
                st.session_state.news_page = 0
            
            with st.container():
                col1, col2, col3 = st.columns(3)
                with col1:
                    selected_sentiment = st.multiselect("Filter by Sentiment", 
                                                       ["Positive", "Neutral", "Negative"], 
                                                       default=st.session_state.news_sentiment_filter,
                                                       key="news_feed_sentiment")
                    if selected_sentiment != st.session_state.news_sentiment_filter:
                        st.session_state.news_sentiment_filter = selected_sentiment
                        st.session_state.news_page = 0
                with col2:
                    available_tickers = list(set([n.get('asset_ticker') for n in all_news_detailed]))
                    selected_ticker = st.multiselect("Filter by Asset", 
                                                    available_tickers,
                                                    default=[t for t in st.session_state.news_ticker_filter if t in available_tickers],
                                                    key="news_feed_ticker")
                    if selected_ticker != st.session_state.news_ticker_filter:
                        st.session_state.news_ticker_filter = selected_ticker
                        st.session_state.news_page = 0
            
            # Filter news based on selections
            with st.container():
                filtered_news = []
                for news_item in all_news_detailed:
                    sentiment = news_item.get('sentiment', 0)
                    if sentiment > 0.3:
                        sentiment_label = "Positive"
                    elif sentiment < -0.3:
                        sentiment_label = "Negative"
                    else:
                        sentiment_label = "Neutral"
                    
                    if sentiment_label in st.session_state.news_sentiment_filter and news_item.get('asset_ticker') in st.session_state.news_ticker_filter:
                        filtered_news.append(news_item)
                
                items_per_page = 10
                total_pages = (len(filtered_news) - 1) // items_per_page + 1 if filtered_news else 1
                
                col1, col2, col3 = st.columns([1, 2, 1])
                with col1:
                    if st.button("◀ Previous", disabled=st.session_state.news_page == 0, key="news_prev"):
                        st.session_state.news_page -= 1
                with col2:
                    st.markdown(f"<center>Page {st.session_state.news_page + 1} of {total_pages}</center>", unsafe_allow_html=True)
                with col3:
                    if st.button("Next ▶", disabled=st.session_state.news_page >= total_pages - 1, key="news_next"):
                        st.session_state.news_page += 1
                
                start_idx = st.session_state.news_page * items_per_page
                end_idx = start_idx + items_per_page
                page_news = filtered_news[start_idx:end_idx]
                
                for idx, news_item in enumerate(page_news):
                    with st.container(border=True):
                        col1, col2, col3 = st.columns([2, 2, 1])
                        
                        with col1:
                            st.markdown(f"**{news_item.get('title', 'N/A')}**")
                        
                        with col2:
                            ticker = news_item.get('asset_ticker', 'N/A')
                            name = news_item.get('asset_name', 'N/A')
                            st.caption(f"{ticker} - {name}")
                        
                        with col3:
                            sentiment = news_item.get('sentiment', 0)
                            if sentiment > 0.3:
                                st.markdown(f"<span style='color: #4CAF50; font-weight: bold;'>Positive ({sentiment:.2f})</span>", unsafe_allow_html=True)
                            elif sentiment < -0.3:
                                st.markdown(f"<span style='color: #F44336; font-weight: bold;'>Negative ({sentiment:.2f})</span>", unsafe_allow_html=True)
                            else:
                                st.markdown(f"<span style='color: #9E9E9E; font-weight: bold;'>Neutral ({sentiment:.2f})</span>", unsafe_allow_html=True)
                        
                        author = news_item.get('author', 'Unknown')
                        date = news_item.get('date_published', 'N/A')
                        st.caption(f"📰 {author} | Published: {date}")
                        
                        summary = news_item.get('summary', '')
                        if summary:
                            st.info(f"**Summary:** {summary}")
                        
                        if news_item.get('content', ''):
                            with st.expander("Read full article"):
                                st.write(news_item.get('content', 'No content available'))
        else:
            st.info("No news available for your portfolio yet.")


if __name__ == "__main__":
    main()
