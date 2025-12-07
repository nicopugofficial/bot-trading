import ccxt
import pandas as pd
import pandas_ta as ta
import numpy as np
import requests
import time
import csv
import os
from datetime import datetime
from collections import deque
import sys
import warnings

# ML Filter (opzionale)
try:
    from ml_filter import MLFilter
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False

# Sentiment Filter (opzionale)
try:
    from sentiment_integration import SentimentSignal
    SENTIMENT_AVAILABLE = True
except ImportError:
    SENTIMENT_AVAILABLE = False

# Fix encoding per Windows console
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except:
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# Disabilita warning non critici di pandas
warnings.filterwarnings("ignore")

# --- CONFIGURAZIONE BASE ---
TIMEFRAME = '15m'    # Timeframe per analisi
CAPITAL = 10000.0    # Capitale simulato
RISK_PCT = 0.01      # 1% rischio (concetto #3)
WIN_RATE = 0.55      # Win rate stimato per Kelly (concetto #2)
RR_RATIO = 1.5       # Risk/Reward medio per Kelly
MAX_DRAWDOWN_LIMIT = 0.20  # Stop trading se drawdown > 20% (concetto #4)

# File per Trade Journal (concetto #7)
TRADE_JOURNAL_FILE = "trade_journal.csv"

# --- CONFIGURAZIONE PER SIMBOLO (OTTIMIZZAZIONE) ---
SYMBOL_CONFIG = {
    'BTC': {'sl': 1.5, 'tp': 4.0, 'thresh_long': 3.0, 'thresh_short': -3.0},
    'SOL': {'sl': 1.5, 'tp': 4.0, 'thresh_long': 3.0, 'thresh_short': -3.0},
    'DEFAULT': {'sl': 2.0, 'tp': 3.0, 'thresh_long': 3.0, 'thresh_short': -3.0}
}

# --- CLASSE 1: GESTORE DATI (ROBUSTO) ---
class DataFeed:
    def __init__(self):
        # Inizializza Binance Futures (USDT-M)
        self.exchange = ccxt.binanceusdm({
            'enableRateLimit': True,
            'options': {'defaultType': 'future'} 
        })
        self.symbol = None
        self.btc_symbol = 'BTC/USDT:USDT'  # Per calcolo Beta/Correlazione

    def find_symbol(self, user_input):
        """
        Cerca il simbolo corretto su Binance Futures partendo dall'input utente.
        """
        print(f"[INFO] Scaricamento mercati Binance Futures...")
        try:
            self.exchange.load_markets()
        except Exception as e:
            print(f"[ERROR] Errore connessione API: {e}")
            return False

        target_base = user_input.upper().replace('/', '').replace('USDT', '')
        
        candidates = []
        for market_id in self.exchange.markets:
            market = self.exchange.markets[market_id]
            if market.get('swap') and market.get('linear') and market.get('base') == target_base and market.get('quote') == 'USDT':
                candidates.append(market['symbol'])
        
        if not candidates:
            print(f"[ERROR] Nessun contratto Perpetual USDT trovato per '{target_base}'.")
            return False
            
        self.symbol = candidates[0]
        print(f"[OK] Mercato Trovato: {self.symbol}")
        return True

    def fetch_ohlcv_advanced(self, limit=200):
        """Scarica OHLCV con indicatori tecnici avanzati"""
        try:
            bars = self.exchange.fetch_ohlcv(self.symbol, timeframe=TIMEFRAME, limit=limit)
            df = pd.DataFrame(bars, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True) 
            
            # --- INDICATORI TECNICI ---
            # VWAP (concetto #43)
            df.ta.vwap(append=True)
            
            # TWAP (concetto #44) - Calcolato manualmente
            df['TWAP'] = df['close'].expanding().mean()
            
            # Bollinger Bands (concetto #45)
            bbands = df.ta.bbands(length=20, std=2, append=True)
            
            # RSI per conferma
            df['RSI'] = df.ta.rsi(length=14)
            
            # ATR per volatilità
            df['ATR'] = df.ta.atr(length=14)
            
            # CVD Logic (concetto #14)
            df['delta_vol'] = np.where(df['close'] > df['open'], df['volume'], -df['volume'])
            df['cvd'] = df['delta_vol'].cumsum()
            
            # Fibonacci Levels (concetto #37) - Golden Pocket
            high_20 = df['high'].rolling(20).max()
            low_20 = df['low'].rolling(20).min()
            range_20 = high_20 - low_20
            df['fib_0618'] = high_20 - (range_20 * 0.618)  # Golden Pocket
            df['fib_0786'] = high_20 - (range_20 * 0.786)
            df['fib_0382'] = high_20 - (range_20 * 0.382)
            
            return df
        except Exception as e:
            return None

    def identify_order_blocks(self, df):
        """Identifica Order Blocks (concetto #10)"""
        order_blocks = []
        if df is None or len(df) < 10:
            return order_blocks
            
        for i in range(3, len(df)-1):
            # Bullish Order Block: candela rossa seguita da forte movimento up
            if df['close'].iloc[i-1] < df['open'].iloc[i-1]:  # Candela rossa
                if df['close'].iloc[i] > df['high'].iloc[i-1]:  # Break sopra
                    order_blocks.append({
                        'type': 'BULLISH_OB',
                        'high': df['high'].iloc[i-1],
                        'low': df['low'].iloc[i-1],
                        'idx': i
                    })
            # Bearish Order Block
            if df['close'].iloc[i-1] > df['open'].iloc[i-1]:  # Candela verde
                if df['close'].iloc[i] < df['low'].iloc[i-1]:  # Break sotto
                    order_blocks.append({
                        'type': 'BEARISH_OB',
                        'high': df['high'].iloc[i-1],
                        'low': df['low'].iloc[i-1],
                        'idx': i
                    })
        return order_blocks[-5:] if order_blocks else []  # Ultimi 5

    def identify_fvg(self, df):
        """Identifica Fair Value Gaps / Imbalances (concetto #11)"""
        fvgs = []
        if df is None or len(df) < 5:
            return fvgs
            
        for i in range(2, len(df)):
            # Bullish FVG: gap tra high[i-2] e low[i]
            if df['low'].iloc[i] > df['high'].iloc[i-2]:
                fvgs.append({
                    'type': 'BULLISH_FVG',
                    'top': df['low'].iloc[i],
                    'bottom': df['high'].iloc[i-2],
                    'idx': i
                })
            # Bearish FVG
            if df['high'].iloc[i] < df['low'].iloc[i-2]:
                fvgs.append({
                    'type': 'BEARISH_FVG',
                    'top': df['low'].iloc[i-2],
                    'bottom': df['high'].iloc[i],
                    'idx': i
                })
        return fvgs[-5:] if fvgs else []

    def detect_liquidity_grab(self, df):
        """Rileva Liquidity Grabs / Sweeps (concetto #12, #17)"""
        if df is None or len(df) < 20:
            return None
            
        current = df.iloc[-1]
        prev_high = df['high'].iloc[-20:-1].max()
        prev_low = df['low'].iloc[-20:-1].min()
        
        # Sweep high poi chiusura sotto
        if current['high'] > prev_high and current['close'] < prev_high:
            return 'BEARISH_SWEEP'
        # Sweep low poi chiusura sopra
        if current['low'] < prev_low and current['close'] > prev_low:
            return 'BULLISH_SWEEP'
        return None

    def detect_mss(self, df):
        """Rileva Market Structure Shift (concetto #19)"""
        if df is None or len(df) < 10:
            return None
            
        # Trova swing high/low recenti
        highs = df['high'].iloc[-10:]
        lows = df['low'].iloc[-10:]
        
        recent_high = highs.max()
        recent_low = lows.min()
        current_close = df['close'].iloc[-1]
        prev_close = df['close'].iloc[-2]
        
        # Break of structure
        if prev_close < recent_high and current_close > recent_high:
            return 'BULLISH_MSS'
        if prev_close > recent_low and current_close < recent_low:
            return 'BEARISH_MSS'
        return None

    def fetch_derivatives_data(self):
        """Dati derivati: OI, Funding, Basis (concetti #28, #29, #31)"""
        try:
            ticker = self.exchange.fetch_ticker(self.symbol)
            funding = ticker.get('info', {}).get('lastFundingRate', 0)
            
            # Open Interest (concetto #28)
            open_interest = 0.0
            try:
                oi_data = self.exchange.fetch_open_interest(self.symbol)
                open_interest = float(oi_data['openInterestAmount'])
            except:
                pass 
            
            # Basis Spot-Futures (concetto #31)
            basis = 0.0
            try:
                spot_ticker = self.exchange.fetch_ticker(self.symbol.replace(':USDT', ''))
                if spot_ticker:
                    basis = ((ticker['last'] - spot_ticker['last']) / spot_ticker['last']) * 100
            except:
                pass
                
            return {
                'price': ticker['last'],
                'funding_rate': float(funding),
                'open_interest': open_interest,
                'basis_pct': basis
            }
        except Exception as e:
            return None

    def fetch_long_short_ratio(self):
        """Long/Short Ratio da Binance (concetto #32) - API GRATUITA"""
        try:
            # Binance API pubblica per Long/Short Ratio
            symbol_clean = self.symbol.replace('/', '').replace(':USDT', '')
            url = f"https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol={symbol_clean}&period=15m&limit=1"
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                data = response.json()
                if data:
                    return {
                        'long_short_ratio': float(data[0]['longShortRatio']),
                        'long_account': float(data[0]['longAccount']),
                        'short_account': float(data[0]['shortAccount'])
                    }
        except:
            pass
        return {'long_short_ratio': 1.0, 'long_account': 0.5, 'short_account': 0.5}

    def fetch_exchange_flows(self):
        """Exchange Flows - Inflows/Outflows (concetto #22) - API GRATUITA Binance"""
        # Usa volume come proxy per flows (API gratuita)
        try:
            ticker = self.exchange.fetch_ticker(self.symbol)
            volume_24h = ticker.get('quoteVolume', 0)
            return {'volume_24h': volume_24h}
        except:
            return {'volume_24h': 0}

    def fetch_order_book_depth(self):
        """Depth of Market / DOM (concetto #40)"""
        try:
            book = self.exchange.fetch_order_book(self.symbol, limit=20)
            bids = book['bids']; asks = book['asks']
            bid_vol = sum([b[1] for b in bids])
            ask_vol = sum([a[1] for a in asks])
            
            # Calcola livelli chiave di liquidità (concetto #18)
            key_bid_levels = sorted(bids, key=lambda x: x[1], reverse=True)[:3]
            key_ask_levels = sorted(asks, key=lambda x: x[1], reverse=True)[:3]
            
            return {
                'imbalance': bid_vol - ask_vol,
                'bid_vol': bid_vol,
                'ask_vol': ask_vol,
                'key_bids': [b[0] for b in key_bid_levels],
                'key_asks': [a[0] for a in key_ask_levels]
            }
        except:
            return {'imbalance': 0, 'bid_vol': 0, 'ask_vol': 0, 'key_bids': [], 'key_asks': []}



# --- CLASSE: GESTIONE RISCHIO AVANZATA ---
class RiskManager:
    def __init__(self, initial_capital=CAPITAL):
        self.initial_capital = initial_capital
        self.peak_capital = initial_capital
        self.current_capital = initial_capital
        self.trade_history = []  # Lista di PnL per calcoli
        self.returns = deque(maxlen=100)  # Ultimi 100 returns per Sharpe
        
    def calculate_kelly(self, win_rate=WIN_RATE, rr_ratio=RR_RATIO):
        """Kelly Criterion per position sizing ottimale (concetto #2)"""
        # Kelly = W - [(1-W) / R]
        # Dove W = win rate, R = reward/risk ratio
        kelly = win_rate - ((1 - win_rate) / rr_ratio)
        # Half-Kelly per essere conservativi
        half_kelly = kelly / 2
        return max(0, min(half_kelly, 0.25))  # Cap al 25%
    
    def calculate_expected_value(self, win_rate=WIN_RATE, avg_win=100, avg_loss=66):
        """Expected Value del sistema (concetto #1)"""
        # EV = (Win% * Avg Win) - (Loss% * Avg Loss)
        ev = (win_rate * avg_win) - ((1 - win_rate) * avg_loss)
        return ev
    
    def update_drawdown(self, current_capital):
        """Tracking Max Drawdown (concetto #4)"""
        self.current_capital = current_capital
        if current_capital > self.peak_capital:
            self.peak_capital = current_capital
        
        drawdown = (self.peak_capital - current_capital) / self.peak_capital
        return drawdown
    
    def check_risk_of_ruin(self, win_rate=WIN_RATE, risk_per_trade=RISK_PCT):
        """Calcola Risk of Ruin (concetto #5)"""
        # Formula semplificata: RoR = ((1-edge)/(1+edge))^units
        edge = (win_rate * 2) - 1  # Edge del sistema
        if edge <= 0:
            return 1.0  # 100% probabilità di rovina
        units = 1 / risk_per_trade  # Numero di "unità" di rischio
        ror = ((1 - edge) / (1 + edge)) ** units
        return min(ror, 1.0)
    
    def calculate_sharpe_ratio(self, risk_free_rate=0.02):
        """Sharpe Ratio (concetto #9)"""
        if len(self.returns) < 10:
            return 0.0
        returns_arr = np.array(self.returns)
        mean_return = np.mean(returns_arr)
        std_return = np.std(returns_arr)
        if std_return == 0:
            return 0.0
        # Annualizzato (assumendo 96 periodi da 15min al giorno)
        sharpe = (mean_return - risk_free_rate/365/96) / std_return * np.sqrt(96*365)
        return sharpe
    
    def calculate_sortino_ratio(self, risk_free_rate=0.02):
        """Sortino Ratio - considera solo downside volatility (concetto #9)"""
        if len(self.returns) < 10:
            return 0.0
        returns_arr = np.array(self.returns)
        mean_return = np.mean(returns_arr)
        downside_returns = returns_arr[returns_arr < 0]
        if len(downside_returns) == 0:
            return float('inf')
        downside_std = np.std(downside_returns)
        if downside_std == 0:
            return 0.0
        sortino = (mean_return - risk_free_rate/365/96) / downside_std * np.sqrt(96*365)
        return sortino
    
    def add_return(self, pnl_pct):
        """Aggiunge return per calcoli statistici"""
        self.returns.append(pnl_pct)
        self.trade_history.append(pnl_pct)


# --- CLASSE: PERFORMANCE TRACKER & TRADE JOURNAL ---
class PerformanceTracker:
    def __init__(self, journal_file=TRADE_JOURNAL_FILE):
        self.journal_file = journal_file
        self.trades = []
        self._init_journal()
    
    def _init_journal(self):
        """Inizializza il Trade Journal CSV (concetto #7)"""
        if not os.path.exists(self.journal_file):
            with open(self.journal_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'timestamp', 'symbol', 'side', 'entry_price', 'exit_price',
                    'size', 'pnl', 'pnl_pct', 'score', 'signals', 'notes'
                ])
    
    def log_trade(self, symbol, side, entry, exit_price, size, pnl, score, signals):
        """Registra trade nel journal (concetto #7)"""
        pnl_pct = (pnl / (entry * size)) * 100 if entry * size > 0 else 0
        with open(self.journal_file, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                datetime.now().isoformat(), symbol, side, entry, exit_price,
                size, pnl, f"{pnl_pct:.2f}%", score, str(signals), ""
            ])
        self.trades.append({'pnl': pnl, 'pnl_pct': pnl_pct})
    
    def calculate_alpha(self, portfolio_return, benchmark_return):
        """Alpha - rendimento superiore al benchmark (concetto #50)"""
        return portfolio_return - benchmark_return
    
    def calculate_beta(self, asset_returns, benchmark_returns):
        """Beta - correlazione/volatilità rispetto al mercato (concetto #51)"""
        if asset_returns is None or benchmark_returns is None:
            return 1.0
        if len(asset_returns) < 10 or len(benchmark_returns) < 10:
            return 1.0
        # Allinea le serie
        min_len = min(len(asset_returns), len(benchmark_returns))
        asset_arr = np.array(asset_returns[-min_len:])
        bench_arr = np.array(benchmark_returns[-min_len:])
        
        covariance = np.cov(asset_arr, bench_arr)[0, 1]
        variance = np.var(bench_arr)
        if variance == 0:
            return 1.0
        return covariance / variance
    
    def calculate_treynor_ratio(self, portfolio_return, beta, risk_free=0.02):
        """Treynor Ratio - performance aggiustata al rischio sistematico (concetto #52)"""
        if beta == 0:
            return 0.0
        return (portfolio_return - risk_free) / beta
    
    def calculate_jensens_alpha(self, portfolio_return, benchmark_return, beta, risk_free=0.02):
        """Jensen's Alpha - abilità gestionale (concetto #53)"""
        # α = Rp - [Rf + β(Rm - Rf)]
        expected_return = risk_free + beta * (benchmark_return - risk_free)
        return portfolio_return - expected_return


# --- CLASSE: ANALISI ALPHA ENGINE ---
class AlphaEngine:
    def __init__(self):
        self.last_ob = None
        self.last_fvg = None
        
    def analyze(self, df, deriv, dom, ls_ratio, feed, onchain=None):
        score = 0
        signals = []
        
        if df is None or len(df) < 20:
            return 0, []

        current = df.iloc[-1]
        
        # === VWAP Check (concetto #43) ===
        vwap_col = [c for c in df.columns if 'VWAP' in c]
        if vwap_col:
            vwap_val = current[vwap_col[0]]
            if pd.notna(vwap_val):
                if current['close'] > vwap_val: 
                    score += 1
                    signals.append("ABOVE_VWAP")
                else: 
                    score -= 1
                    signals.append("BELOW_VWAP")
        
        # === TWAP Check (concetto #44) ===
        if pd.notna(current.get('TWAP', np.nan)):
            if current['close'] > current['TWAP']:
                score += 0.5
        
        # === Bollinger Bands (concetto #45) ===
        bbu_col = [c for c in df.columns if 'BBU' in c]
        bbl_col = [c for c in df.columns if 'BBL' in c]
        if bbu_col and bbl_col:
            bbu = current[bbu_col[0]]
            bbl = current[bbl_col[0]]
            if pd.notna(bbu) and pd.notna(bbl):
                if current['close'] > bbu:
                    score -= 1.5
                    signals.append("BB_OVERBOUGHT")
                elif current['close'] < bbl:
                    score += 1.5
                    signals.append("BB_OVERSOLD")
        
        # === Fibonacci Golden Pocket (concetto #37) ===
        if pd.notna(current.get('fib_0618', np.nan)):
            if current['close'] > current['fib_0618'] and current['close'] < current['fib_0382']:
                score += 1
                signals.append("IN_GOLDEN_POCKET")
        
        # === CVD Divergence (concetto #14) ===
        if len(df) > 5:
            price_trend = current['close'] - df['close'].iloc[-5]
            cvd_trend = current['cvd'] - df['cvd'].iloc[-5]
            if price_trend > 0 and cvd_trend < 0:
                score -= 1
                signals.append("CVD_BEARISH_DIV")
            elif price_trend < 0 and cvd_trend > 0:
                score += 1
                signals.append("CVD_BULLISH_DIV")
        
        # === Funding Rate (concetto #29) ===
        if deriv:
            fr = deriv['funding_rate']
            if fr < -0.0001: 
                score += 2
                signals.append("NEG_FUNDING") 
            elif fr > 0.001: 
                score -= 2
                signals.append("HIGH_FUNDING")
            
            # === Basis (concetto #31) ===
            basis = deriv.get('basis_pct', 0)
            if basis > 0.5:
                score -= 0.5
                signals.append("FUTURES_PREMIUM")
            elif basis < -0.5:
                score += 0.5
                signals.append("FUTURES_DISCOUNT")
        
        # === Long/Short Ratio (concetto #32) ===
        if ls_ratio:
            ratio = ls_ratio.get('long_short_ratio', 1.0)
            if ratio > 2.0:
                score -= 1.5
                signals.append("CROWD_LONG")
            elif ratio < 0.5:
                score += 1.5
                signals.append("CROWD_SHORT")
        
        # === DOM Imbalance (concetto #40) ===
        if dom:
            if dom['imbalance'] > 0: 
                score += 0.5
            else: 
                score -= 0.5
        
        # === Order Blocks (concetto #10) ===
        obs = feed.identify_order_blocks(df)
        if obs:
            last_ob = obs[-1]
            if last_ob['type'] == 'BULLISH_OB' and current['close'] > last_ob['low']:
                score += 1
                signals.append("BULLISH_OB")
            elif last_ob['type'] == 'BEARISH_OB' and current['close'] < last_ob['high']:
                score -= 1
                signals.append("BEARISH_OB")
        
        # === Fair Value Gaps (concetto #11) ===
        fvgs = feed.identify_fvg(df)
        if fvgs:
            last_fvg = fvgs[-1]
            if last_fvg['type'] == 'BULLISH_FVG':
                score += 0.5
                signals.append("BULLISH_FVG")
            elif last_fvg['type'] == 'BEARISH_FVG':
                score -= 0.5
                signals.append("BEARISH_FVG")
        
        # === Liquidity Grab/Sweep (concetti #12, #17) ===
        sweep = feed.detect_liquidity_grab(df)
        if sweep:
            if sweep == 'BULLISH_SWEEP':
                score += 2
                signals.append("BULLISH_SWEEP")
            elif sweep == 'BEARISH_SWEEP':
                score -= 2
                signals.append("BEARISH_SWEEP")
        
        # === Market Structure Shift (concetto #19) ===
        mss = feed.detect_mss(df)
        if mss:
            if mss == 'BULLISH_MSS':
                score += 1.5
                signals.append("BULLISH_MSS")
            elif mss == 'BEARISH_MSS':
                score -= 1.5
                signals.append("BEARISH_MSS")
        
        # === RSI Extremes ===
        if pd.notna(current.get('RSI', np.nan)):
            if current['RSI'] < 30:
                score += 1
                signals.append("RSI_OVERSOLD")
            elif current['RSI'] > 70:
                score -= 1
                signals.append("RSI_OVERBOUGHT")
        
        # === On-Chain Signals (concetti #20-27) ===
        if onchain:
            sopr = onchain.get('sopr', 1.0)
            nupl = onchain.get('nupl', 0.0)
            mvrv = onchain.get('mvrv', 1.0)
            profit_pct = onchain.get('profit_pct', 0.5)
            
            # SOPR > 1 = profitti realizzati (potenziale sell pressure)
            if sopr > 1.05:
                score -= 0.5
                signals.append("HIGH_SOPR")
            elif sopr < 0.95:
                score += 0.5
                signals.append("LOW_SOPR")
            
            # NUPL extreme values
            if nupl > 0.3:
                score -= 0.5
                signals.append("NUPL_GREED")
            elif nupl < -0.3:
                score += 0.5
                signals.append("NUPL_FEAR")
            
            # MVRV overvalued/undervalued
            if mvrv > 1.5:
                score -= 0.5
                signals.append("MVRV_HIGH")
            elif mvrv < 0.8:
                score += 0.5
                signals.append("MVRV_LOW")
        
        return score, signals


# --- CLASSE: ESECUZIONE TRADE ---
class RiskExecution:
    def __init__(self, initial_balance=CAPITAL, risk_manager=None, perf_tracker=None):
        self.balance = initial_balance
        self.positions = []
        self.risk_manager = risk_manager
        self.perf_tracker = perf_tracker
        self.last_score = 0
        self.last_signals = []
        
    def manage(self, current_price, symbol):
        """Gestisce posizioni aperte con SL/TP"""
        for pos in self.positions[:]:
            close = False
            exit_price = current_price
            
            if pos['side'] == 'LONG':
                if current_price <= pos['sl']: 
                    close = True
                    exit_price = pos['sl']
                elif current_price >= pos['tp']: 
                    close = True
                    exit_price = pos['tp']
            else:
                if current_price >= pos['sl']: 
                    close = True
                    exit_price = pos['sl']
                elif current_price <= pos['tp']: 
                    close = True
                    exit_price = pos['tp']
                
            if close:
                if pos['side'] == 'LONG':
                    pnl = (exit_price - pos['entry']) * pos['size']
                else:
                    pnl = (pos['entry'] - exit_price) * pos['size']
                
                self.balance += pnl
                pnl_pct = pnl / (pos['entry'] * pos['size']) * 100
                
                # Aggiorna metriche rischio
                if self.risk_manager:
                    self.risk_manager.add_return(pnl_pct / 100)
                    dd = self.risk_manager.update_drawdown(self.balance)
                    
                # Log nel Trade Journal
                if self.perf_tracker:
                    self.perf_tracker.log_trade(
                        symbol, pos['side'], pos['entry'], exit_price,
                        pos['size'], pnl, self.last_score, self.last_signals
                    )
                
                result = "[PROFIT]" if pnl > 0 else "[LOSS]"
                print(f"{result} Trade chiuso. Exit: {exit_price:.2f} | PnL: {pnl:.2f}$ ({pnl_pct:.2f}%) | Balance: {self.balance:.2f}$")
                self.positions.remove(pos)

    def open_trade(self, side, price, atr, score, signals, use_kelly=False):
        """Apre trade con position sizing dinamico"""
        if self.positions: 
            return
        
        self.last_score = score
        self.last_signals = signals
        
        # Position sizing
        if use_kelly and self.risk_manager:
            kelly_pct = self.risk_manager.calculate_kelly()
            risk_pct = min(kelly_pct, RISK_PCT * 2)  # Cap a 2x del rischio base
        else:
            risk_pct = RISK_PCT
        
        # Parametri dinamici da config simbolo
        sl_mult = getattr(self, "sl_mult", 2.0)
        tp_mult = getattr(self, "tp_mult", 3.0)
        
        if side == 'LONG':
            sl = price - (atr * sl_mult)
            tp = price + (atr * tp_mult)
        else:
            sl = price + (atr * sl_mult)
            tp = price - (atr * tp_mult)
            
        risk_amt = self.balance * risk_pct
        dist = abs(price - sl)
        if dist == 0: 
            return
        size = risk_amt / dist
        
        # Limite leva
        if (size * price) > self.balance * 5: 
            size = (self.balance * 5) / price

        self.positions.append({
            'side': side, 
            'entry': price, 
            'size': size, 
            'sl': sl, 
            'tp': tp
        })
        
        print(f"[TRADE] OPEN {side} @ {price:.4f} | Size: {size:.4f} | SL: {sl:.4f} | TP: {tp:.4f}")
        print(f"        Score: {score} | Signals: {signals[:5]}")


# --- MAIN ---
def main():
    print("=" * 60)
    print("TRADING BOT AVANZATO - 50+ CONCETTI IMPLEMENTATI")
    print("=" * 60)
    
    feed = DataFeed()
    
    while True:
        symbol_input = input("\nInserisci Crypto (es. BTC, ETH, SOL): ").strip()
        if feed.find_symbol(symbol_input):
            break
        print("Riprova.")

    # Inizializza componenti
    risk_manager = RiskManager()
    
    # Crea CSV separato per ogni crypto (es: trade_journal_BTC.csv)
    symbol_name = feed.symbol.replace('/', '').replace(':USDT', '')
    journal_file = f"trade_journal_{symbol_name}.csv"
    perf_tracker = PerformanceTracker(journal_file=journal_file)
    
    alpha = AlphaEngine()
    # OnChainAnalyzer rimosso - dati simulati non affidabili
    executor = RiskExecution(
        risk_manager=risk_manager,
        perf_tracker=perf_tracker
    )
    
    # Carica configurazione specifica per il simbolo
    # Estrae 'BTC' da 'BTC/USDT:USDT' per matchare SYMBOL_CONFIG
    symbol_base = feed.symbol.split('/')[0]
    config = SYMBOL_CONFIG.get(symbol_base, SYMBOL_CONFIG['DEFAULT'])
    executor.sl_mult = config['sl']
    executor.tp_mult = config['tp']
    
    # Inizializza ML Filter (se disponibile)
    ml_filter = None
    if ML_AVAILABLE:
        ml_filter = MLFilter(symbol_base)
    
    # Inizializza Sentiment Filter (se disponibile)
    sentiment_signal = None
    if SENTIMENT_AVAILABLE:
        sentiment_signal = SentimentSignal()
    
    # Mostra metriche iniziali
    print(f"\n[OK] Sistema Attivo su {feed.symbol}")
    print(f"[INFO] Config: SL {config['sl']}x | TP {config['tp']}x | Thresh {config['thresh_long']}/{config['thresh_short']}")
    print(f"[INFO] Capital: ${CAPITAL} | Risk: {RISK_PCT*100}% per trade")
    print(f"[INFO] Max Drawdown Limit: {MAX_DRAWDOWN_LIMIT*100}%")
    print(f"[INFO] Trade Journal: {journal_file}")
    if ml_filter and ml_filter.enabled:
        print(f"[INFO] ML Filter: ATTIVO")
    else:
        print(f"[INFO] ML Filter: disabilitato")
    if sentiment_signal and sentiment_signal.enabled:
        print(f"[INFO] Sentiment Filter: ATTIVO")
    else:
        print(f"[INFO] Sentiment Filter: disabilitato")
    print("\nMonitoraggio in corso...\n")
    print("-" * 60)
    
    cycle_count = 0
    
    try:
        while True:
            # Fetch dati
            df = feed.fetch_ohlcv_advanced()
            deriv = feed.fetch_derivatives_data()
            dom = feed.fetch_order_book_depth()
            ls_ratio = feed.fetch_long_short_ratio()
            exchange_flows = feed.fetch_exchange_flows()
            
            if df is None or deriv is None:
                time.sleep(3)
                continue
                
            price = deriv['price']
            
            # Gestisci posizioni
            executor.manage(price, feed.symbol)
            
            # Analisi Alpha
            score, sigs = alpha.analyze(df, deriv, dom, ls_ratio, feed, onchain=None)
            
            # Check drawdown (concetto #4)
            dd = risk_manager.update_drawdown(executor.balance)
            if dd > MAX_DRAWDOWN_LIMIT:
                print(f"[WARNING] DRAWDOWN LIMIT RAGGIUNTO ({dd*100:.1f}%). Trading sospeso.")
                break
            
            # Print status ogni ciclo
            t_now = datetime.now().strftime("%H:%M:%S")
            print(f"[{t_now}] {feed.symbol} ${price:.2f} | Score: {score:+.1f} | Signals: {sigs[:3]}")
            
            # Print stats periodicamente
            cycle_count += 1
            if cycle_count % 12 == 0:  # Ogni ~1 minuto
                sharpe = risk_manager.calculate_sharpe_ratio()
                sortino = risk_manager.calculate_sortino_ratio()
                ror = risk_manager.check_risk_of_ruin()
                kelly = risk_manager.calculate_kelly()
                ev = risk_manager.calculate_expected_value()
                
                print("-" * 60)
                print(f"[STATS] Balance: ${executor.balance:.2f} | DD: {dd*100:.1f}%")
                print(f"        Sharpe: {sharpe:.2f} | Sortino: {sortino:.2f} | Kelly: {kelly*100:.1f}%")
                print(f"        EV: ${ev:.2f} | Risk of Ruin: {ror*100:.2f}%")
                print(f"        Funding: {deriv['funding_rate']*100:.4f}% | L/S Ratio: {ls_ratio['long_short_ratio']:.2f}")
                if False:  # onchain_data disabled
                    print(f"        SOPR: {onchain_data['sopr']:.3f} | NUPL: {onchain_data['nupl']:+.3f} | MVRV: {onchain_data['mvrv']:.3f}")
                print("-" * 60)
            
            # Decisione trading
            if not executor.positions:
                atr_val = df['ATR'].iloc[-1] if pd.notna(df['ATR'].iloc[-1]) else 0
                if atr_val > 0:
                    if score >= config['thresh_long']:
                        # Verifica Sentiment filter
                        sentiment_ok = True
                        if sentiment_signal and sentiment_signal.enabled:
                            sentiment_ok, sent_reason = sentiment_signal.should_trade(symbol_base, 'LONG')
                            if not sentiment_ok:
                                print(f"[SENTIMENT] LONG bloccato: {sent_reason}")
                        
                        # Verifica ML filter
                        if sentiment_ok:
                            if ml_filter and ml_filter.enabled:
                                should_trade, prob = ml_filter.should_trade(df, score, 'LONG')
                                if should_trade:
                                    print(f"[ML] LONG approvato (prob: {prob:.1%})")
                                    executor.open_trade('LONG', price, atr_val, score, sigs, use_kelly=True)
                                else:
                                    print(f"[ML] LONG filtrato (prob: {prob:.1%} < 40%)")
                            else:
                                executor.open_trade('LONG', price, atr_val, score, sigs, use_kelly=True)
                    
                    elif score <= config['thresh_short']:
                        # Verifica Sentiment filter
                        sentiment_ok = True
                        if sentiment_signal and sentiment_signal.enabled:
                            sentiment_ok, sent_reason = sentiment_signal.should_trade(symbol_base, 'SHORT')
                            if not sentiment_ok:
                                print(f"[SENTIMENT] SHORT bloccato: {sent_reason}")
                        
                        # Verifica ML filter
                        if sentiment_ok:
                            if ml_filter and ml_filter.enabled:
                                should_trade, prob = ml_filter.should_trade(df, score, 'SHORT')
                                if should_trade:
                                    print(f"[ML] SHORT approvato (prob: {prob:.1%})")
                                    executor.open_trade('SHORT', price, atr_val, score, sigs, use_kelly=True)
                                else:
                                    print(f"[ML] SHORT filtrato (prob: {prob:.1%} < 40%)")
                            else:
                                executor.open_trade('SHORT', price, atr_val, score, sigs, use_kelly=True)
            
            time.sleep(5)
            
    except KeyboardInterrupt:
        print("\n" + "=" * 60)
        print("[INFO] RIEPILOGO FINALE")
        print("=" * 60)
        print(f"Balance Finale: ${executor.balance:.2f}")
        print(f"P&L Totale: ${executor.balance - CAPITAL:.2f} ({((executor.balance/CAPITAL)-1)*100:.2f}%)")
        print(f"Trade Journal salvato in: {TRADE_JOURNAL_FILE}")
        print("=" * 60)


if __name__ == "__main__":
    main()