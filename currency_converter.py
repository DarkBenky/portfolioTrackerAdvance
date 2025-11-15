import yfinance as yf
from typing import Dict, Optional
import streamlit as st

class CurrencyConverter:
    
    @staticmethod
    @st.cache_data(ttl=3600)
    def get_exchange_rate(from_currency: str, to_currency: str) -> Optional[float]:
        """
        Get exchange rate from one currency to another using yfinance.
        
        Args:
            from_currency: Source currency code (e.g., 'USD')
            to_currency: Target currency code (e.g., 'EUR')
        
        Returns:
            Exchange rate or None if unavailable
        """
        if from_currency == to_currency:
            return 1.0
        
        try:
            ticker_symbol = f"{from_currency}{to_currency}=X"
            ticker = yf.Ticker(ticker_symbol)
            
            rate = ticker.info.get('regularMarketPrice')
            if rate:
                return float(rate)
            
            hist = ticker.history(period="1d")
            if not hist.empty:
                return float(hist['Close'].iloc[-1])
            
            return None
            
        except Exception as e:
            print(f"Error getting exchange rate for {from_currency} to {to_currency}: {e}")
            return None
    
    @classmethod
    def convert(cls, amount: float, from_currency: str, to_currency: str) -> Optional[float]:
        """
        Convert an amount from one currency to another.
        
        Args:
            amount: Amount to convert
            from_currency: Source currency code
            to_currency: Target currency code
        
        Returns:
            Converted amount or None if conversion fails
        """
        if from_currency == to_currency:
            return amount
        
        rate = cls.get_exchange_rate(from_currency, to_currency)
        if rate:
            return amount * rate
        return None
    
    @staticmethod
    def get_supported_currencies() -> list:
        """
        Get list of commonly supported currencies.
        
        Returns:
            List of currency codes
        """
        return ['EUR', 'USD', 'GBP', 'JPY', 'CHF', 'CAD', 'AUD', 'CNY', 'HKD', 'SGD']
    
    @classmethod
    def get_currency_symbol(cls, currency_code: str) -> str:
        """
        Get the symbol for a currency code.
        
        Args:
            currency_code: Currency code (e.g., 'EUR')
        
        Returns:
            Currency symbol (e.g., '€')
        """
        symbols = {
            'EUR': '€',
            'USD': '$',
            'GBP': '£',
            'JPY': '¥',
            'CHF': 'CHF',
            'CAD': 'C$',
            'AUD': 'A$',
            'CNY': '¥',
            'HKD': 'HK$',
            'SGD': 'S$'
        }
        return symbols.get(currency_code, currency_code)
