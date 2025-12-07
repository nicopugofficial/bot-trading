"""
NEWS SCRAPER
Estrae news crypto da fonti gratuite (RSS feeds, API gratuite)
"""

import sys
from datetime import datetime

# Import parsing libraries
try:
    import feedparser
    FEEDPARSER_AVAILABLE = True
except ImportError:
    FEEDPARSER_AVAILABLE = False
    print("[WARNING] feedparser non installato. Esegui: pip install feedparser")

try:
    import requests
    from bs4 import BeautifulSoup
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False
    print("[WARNING] requests/bs4 non installato. Esegui: pip install requests beautifulsoup4")

sys.path.append('..')
from config import FREE_NEWS_SOURCES, NEWS_API_KEY, CRYPTO_KEYWORDS


class NewsScraper:
    """Scraper per news crypto da RSS e API gratuite"""
    
    def __init__(self):
        self.session = None
        if REQUESTS_AVAILABLE:
            self.session = requests.Session()
            self.session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })
        self.initialized = FEEDPARSER_AVAILABLE or REQUESTS_AVAILABLE
        if self.initialized:
            print("[OK] News scraper inizializzato")
    
    def get_rss_news(self):
        """Scarica news da RSS feeds (gratuito, no API key)"""
        if not FEEDPARSER_AVAILABLE:
            return []
        
        all_news = []
        
        for feed_url in FREE_NEWS_SOURCES:
            try:
                feed = feedparser.parse(feed_url)
                for entry in feed.entries[:10]:  # Max 10 per feed
                    # Parse date
                    published = entry.get('published_parsed') or entry.get('updated_parsed')
                    if published:
                        pub_date = datetime(*published[:6])
                    else:
                        pub_date = datetime.now()
                    
                    all_news.append({
                        'source': 'news_rss',
                        'feed': feed_url.split('/')[2],  # es. cryptonews.com
                        'title': entry.get('title', ''),
                        'text': entry.get('summary', '')[:500],
                        'url': entry.get('link', ''),
                        'created': pub_date
                    })
            except Exception as e:
                print(f"[WARNING] RSS error ({feed_url}): {e}")
        
        return all_news
    
    def get_newsapi_news(self, crypto_symbol, limit=20):
        """Usa NewsAPI (gratuito con limiti) per news specifiche"""
        if not REQUESTS_AVAILABLE or NEWS_API_KEY == "YOUR_NEWS_API_KEY":
            return []
        
        keywords = CRYPTO_KEYWORDS.get(crypto_symbol, [crypto_symbol.lower()])
        query = ' OR '.join(keywords[:2])
        
        try:
            url = f"https://newsapi.org/v2/everything?q={query}&language=en&sortBy=publishedAt&pageSize={limit}&apiKey={NEWS_API_KEY}"
            resp = self.session.get(url, timeout=10)
            
            if resp.status_code == 200:
                data = resp.json()
                news = []
                for article in data.get('articles', []):
                    news.append({
                        'source': 'newsapi',
                        'feed': article.get('source', {}).get('name', 'Unknown'),
                        'title': article.get('title', ''),
                        'text': article.get('description', '')[:500],
                        'url': article.get('url', ''),
                        'created': datetime.fromisoformat(article['publishedAt'].replace('Z', '+00:00')) if article.get('publishedAt') else datetime.now()
                    })
                return news
        except Exception as e:
            print(f"[WARNING] NewsAPI error: {e}")
        
        return []
    
    def get_all_news(self, crypto_symbol=None, limit=30):
        """Combina tutte le fonti di news"""
        news = []
        
        # RSS feeds (sempre disponibili)
        news.extend(self.get_rss_news())
        
        # NewsAPI se configurato
        if crypto_symbol:
            news.extend(self.get_newsapi_news(crypto_symbol, limit=limit//2))
        
        # Filtra per crypto se specificato
        if crypto_symbol:
            keywords = CRYPTO_KEYWORDS.get(crypto_symbol, [crypto_symbol.lower()])
            filtered = []
            for n in news:
                text = (n['title'] + ' ' + n['text']).lower()
                if any(kw.lower() in text for kw in keywords):
                    n['crypto'] = crypto_symbol
                    filtered.append(n)
            news = filtered
        
        # Ordina per data (normalizza timezone)
        def get_timestamp(x):
            dt = x['created']
            # Rimuovi timezone se presente
            if hasattr(dt, 'tzinfo') and dt.tzinfo is not None:
                return dt.replace(tzinfo=None)
            return dt
        
        news.sort(key=get_timestamp, reverse=True)
        
        return news[:limit]


# === CRYPTO FEAR & GREED INDEX ===
class FearGreedIndex:
    """Scarica Fear & Greed Index da alternative.me (gratuito)"""
    
    def __init__(self):
        self.api_url = "https://api.alternative.me/fng/"
        self.session = requests.Session() if REQUESTS_AVAILABLE else None
    
    def get_current(self):
        """Ritorna Fear & Greed attuale (0-100)"""
        if not self.session:
            return None
        
        try:
            resp = self.session.get(self.api_url, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                fng = data['data'][0]
                return {
                    'value': int(fng['value']),
                    'label': fng['value_classification'],  # es. "Fear", "Greed"
                    'timestamp': datetime.fromtimestamp(int(fng['timestamp']))
                }
        except Exception as e:
            print(f"[WARNING] Fear&Greed error: {e}")
        
        return None
    
    def get_history(self, days=7):
        """Ritorna storico Fear & Greed"""
        if not self.session:
            return []
        
        try:
            resp = self.session.get(f"{self.api_url}?limit={days}", timeout=5)
            if resp.status_code == 200:
                return resp.json().get('data', [])
        except:
            pass
        
        return []


# === TEST ===
if __name__ == "__main__":
    scraper = NewsScraper()
    
    print("\n[TEST] Scaricando news crypto...")
    news = scraper.get_all_news('BTC', limit=5)
    
    for i, n in enumerate(news, 1):
        print(f"\n{i}. [{n.get('feed', 'N/A')}] {n['title'][:60]}...")
    
    print("\n[TEST] Fear & Greed Index...")
    fng = FearGreedIndex()
    current = fng.get_current()
    if current:
        print(f"Value: {current['value']} - {current['label']}")
