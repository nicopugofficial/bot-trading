# Sentiment Analyzer per Crypto Trading

Sistema di analisi del sentiment da social media e news per generare segnali di trading.

## 🎯 Obiettivo
Estrarre sentiment da Reddit, News e (opzionalmente) Twitter per ogni crypto monitorata e integrarlo nel trading bot come segnale aggiuntivo.

## 📁 Struttura
```
sentiment_analyzer/
├── config.py          # Configurazione API keys e parametri
├── scrapers/
│   ├── reddit.py      # Reddit scraper (PRAW)
│   ├── news.py        # News API scraper
│   └── crypto_twitter.py  # Twitter alternativo
├── analysis/
│   ├── preprocessor.py    # Pulizia testo
│   └── sentiment.py       # Modello sentiment
├── aggregator.py      # Combina tutti i sentiment
├── api.py             # Endpoint per il trading bot
└── main.py            # Entry point
```

## 🔧 Dipendenze
```
pip install praw textblob vaderSentiment requests beautifulsoup4 feedparser
```

## 📊 Output
```python
{
    'BTC': {'score': 0.72, 'volume': 1500, 'trend': 'bullish'},
    'ETH': {'score': 0.45, 'volume': 800, 'trend': 'neutral'},
    ...
}
```

## 🔗 Integrazione con Trading Bot
Il sentiment score viene aggiunto a `AlphaEngine.analyze()` come segnale aggiuntivo:
- Score > 0.6 → +1 punto LONG
- Score < 0.4 → +1 punto SHORT
