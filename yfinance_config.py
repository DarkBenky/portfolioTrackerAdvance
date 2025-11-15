import yfinance as yf
from curl_cffi import requests as curl_requests

def configure_yfinance():
    session = curl_requests.Session(impersonate="chrome110")
    return session

yfinance_session = configure_yfinance()
