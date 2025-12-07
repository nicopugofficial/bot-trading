"""
REDDIT SCRAPER
Estrae post e commenti da subreddit crypto usando PRAW (gratuito!)
"""

import sys
from datetime import datetime, timedelta

# Prova import PRAW
try:
    import praw
    PRAW_AVAILABLE = True
except ImportError:
    PRAW_AVAILABLE = False
    print("[WARNING] PRAW non installato. Esegui: pip install praw")

# Import config
sys.path.append('..')
from config import REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, REDDIT_USER_AGENT, REDDIT_SUBREDDITS, CRYPTO_KEYWORDS


class RedditScraper:
    """Scraper per Reddit usando PRAW API"""
    
    def __init__(self):
        self.reddit = None
        self.initialized = False
        
        if not PRAW_AVAILABLE:
            return
            
        # Check if credentials are configured
        if REDDIT_CLIENT_ID == "YOUR_CLIENT_ID":
            print("[WARNING] Reddit API non configurata. Modifica config.py")
            return
        
        try:
            self.reddit = praw.Reddit(
                client_id=REDDIT_CLIENT_ID,
                client_secret=REDDIT_CLIENT_SECRET,
                user_agent=REDDIT_USER_AGENT
            )
            self.initialized = True
            print("[OK] Reddit scraper inizializzato")
        except Exception as e:
            print(f"[ERROR] Reddit init failed: {e}")
    
    def get_posts(self, crypto_symbol, limit=50, time_filter='day'):
        """
        Cerca post relativi a una crypto negli ultimi X ore
        
        Args:
            crypto_symbol: es. 'BTC', 'ETH'
            limit: numero massimo di post
            time_filter: 'hour', 'day', 'week'
            
        Returns:
            list of dicts con title, text, score, comments, created
        """
        if not self.initialized:
            return []
        
        keywords = CRYPTO_KEYWORDS.get(crypto_symbol, [crypto_symbol.lower()])
        posts = []
        
        for subreddit_name in REDDIT_SUBREDDITS:
            try:
                subreddit = self.reddit.subreddit(subreddit_name)
                
                # Cerca per ogni keyword
                for keyword in keywords[:2]:  # Limita a 2 keyword per velocità
                    for post in subreddit.search(keyword, time_filter=time_filter, limit=limit//len(keywords)):
                        posts.append({
                            'source': 'reddit',
                            'subreddit': subreddit_name,
                            'title': post.title,
                            'text': post.selftext[:500] if post.selftext else '',
                            'score': post.score,
                            'comments': post.num_comments,
                            'created': datetime.fromtimestamp(post.created_utc),
                            'url': post.url
                        })
            except Exception as e:
                print(f"[WARNING] Reddit scrape error ({subreddit_name}): {e}")
        
        # Rimuovi duplicati per URL
        seen = set()
        unique_posts = []
        for p in posts:
            if p['url'] not in seen:
                seen.add(p['url'])
                unique_posts.append(p)
        
        return unique_posts[:limit]
    
    def get_hot_posts(self, subreddit_name='cryptocurrency', limit=25):
        """Prende i post più hot da un subreddit"""
        if not self.initialized:
            return []
        
        posts = []
        try:
            subreddit = self.reddit.subreddit(subreddit_name)
            for post in subreddit.hot(limit=limit):
                posts.append({
                    'source': 'reddit',
                    'subreddit': subreddit_name,
                    'title': post.title,
                    'text': post.selftext[:500] if post.selftext else '',
                    'score': post.score,
                    'comments': post.num_comments,
                    'created': datetime.fromtimestamp(post.created_utc)
                })
        except Exception as e:
            print(f"[ERROR] Hot posts error: {e}")
        
        return posts


# === FALLBACK SENZA API ===
class RedditScraperNoAPI:
    """
    Scraper Reddit senza API key usando pushshift/web scraping
    Più lento ma non richiede autenticazione
    """
    
    def __init__(self):
        try:
            import requests
            self.session = requests.Session()
            self.session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })
            self.initialized = True
            print("[OK] Reddit scraper (no API) inizializzato")
        except:
            self.initialized = False
    
    def get_posts(self, crypto_symbol, limit=25):
        """Scrape Reddit via JSON endpoint (pubblico)"""
        if not self.initialized:
            return []
        
        posts = []
        keywords = CRYPTO_KEYWORDS.get(crypto_symbol, [crypto_symbol.lower()])
        
        for subreddit in REDDIT_SUBREDDITS[:3]:  # Limita per velocità
            try:
                url = f"https://www.reddit.com/r/{subreddit}/search.json?q={keywords[0]}&restrict_sr=1&sort=new&limit={limit}"
                resp = self.session.get(url, timeout=10)
                
                if resp.status_code == 200:
                    data = resp.json()
                    for child in data.get('data', {}).get('children', []):
                        post = child.get('data', {})
                        posts.append({
                            'source': 'reddit',
                            'subreddit': subreddit,
                            'title': post.get('title', ''),
                            'text': post.get('selftext', '')[:500],
                            'score': post.get('score', 0),
                            'comments': post.get('num_comments', 0),
                            'created': datetime.fromtimestamp(post.get('created_utc', 0))
                        })
            except Exception as e:
                print(f"[WARNING] Reddit no-API error: {e}")
        
        return posts[:limit]


def get_reddit_scraper():
    """Factory function: ritorna lo scraper disponibile"""
    if PRAW_AVAILABLE and REDDIT_CLIENT_ID != "YOUR_CLIENT_ID":
        return RedditScraper()
    else:
        return RedditScraperNoAPI()


# === TEST ===
if __name__ == "__main__":
    scraper = get_reddit_scraper()
    
    print("\n[TEST] Cercando post su Bitcoin...")
    posts = scraper.get_posts('BTC', limit=5)
    
    for i, post in enumerate(posts, 1):
        print(f"\n{i}. [{post.get('subreddit', 'N/A')}] {post['title'][:60]}...")
        print(f"   Score: {post['score']} | Comments: {post['comments']}")
