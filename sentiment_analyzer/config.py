"""
CONFIGURAZIONE SENTIMENT ANALYZER
"""

# === CRYPTO DA MONITORARE ===
CRYPTO_KEYWORDS = {
    'BTC': ['bitcoin', 'btc', '$btc', 'btcusdt'],
    'ETH': ['ethereum', 'eth', '$eth', 'ether'],
    'SOL': ['solana', 'sol', '$sol'],
    'XRP': ['ripple', 'xrp', '$xrp'],
    'DOGE': ['dogecoin', 'doge', '$doge'],
    'BNB': ['binance', 'bnb', '$bnb'],
    'ADA': ['cardano', 'ada', '$ada'],
    'ZEC': ['zcash', 'zec', '$zec'],
    'LTC': ['litecoin', 'ltc', '$ltc'],
    'XLM': ['stellar', 'xlm', '$xlm']
}

# === REDDIT CONFIG ===
# Crea app su: https://www.reddit.com/prefs/apps
REDDIT_CLIENT_ID = "YOUR_CLIENT_ID"
REDDIT_CLIENT_SECRET = "YOUR_SECRET"
REDDIT_USER_AGENT = "CryptoSentimentBot/1.0"

REDDIT_SUBREDDITS = [
    'cryptocurrency',
    'bitcoin',
    'ethereum',
    'altcoin',
    'CryptoMarkets'
]

# === NEWS API CONFIG ===
# Gratuito: https://newsapi.org/register
NEWS_API_KEY = "3220bf8ee96143969c6f816a3766893f"

# Alternative gratuite (senza API key)
FREE_NEWS_SOURCES = [
    'https://cryptonews.com/news/feed/',
    'https://cointelegraph.com/rss',
    'https://decrypt.co/feed'
]

# === SENTIMENT THRESHOLDS ===
BULLISH_THRESHOLD = 0.6   # Score > 0.6 = bullish
BEARISH_THRESHOLD = 0.4   # Score < 0.4 = bearish

# === UPDATE FREQUENCY ===
UPDATE_INTERVAL_SECONDS = 300  # 5 minuti

# === OUTPUT ===
CACHE_FILE = "sentiment_cache.json"
