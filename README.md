# Trading Bot Avanzato

Questo repository contiene un bot di trading per criptovalute che utilizza un approccio multi-livello per generare segnali di trading. Il bot combina analisi tecnica avanzata, dati on-chain (simulati), analisi dei derivati e, opzionalmente, un filtro basato su Machine Learning e sentiment analysis.

## 🚀 Features

- **Analisi Multi-Fattore**: Utilizza oltre 15 indicatori e concetti, tra cui VWAP, Bollinger Bands, Order Blocks, Fair Value Gaps (FVG), e divergenze CVD.
- **Gestione del Rischio Avanzata**: Implementa il Criterio di Kelly per il position sizing, calcolo del Maximum Drawdown, e Sharpe/Sortino Ratio.
- **Filtro Machine Learning**: Un modello LightGBM (opzionale) pre-allenato per filtrare i trade con bassa probabilità di successo.
- **Integrazione Sentiment Analysis**: Un modulo (opzionale) per integrare il sentiment da news e social media, bloccando o confermando i trade.
- **Backtesting e Ottimizzazione**: Script per testare la strategia su dati storici e per allenare il modello ML.
- **Trade Journaling**: Registra automaticamente ogni trade in un file CSV per analisi successive.
- **Supporto Multi-Asset**: Progettato per funzionare con diverse criptovalute (BTC, ETH, SOL, etc.).

## 🔧 Come Funziona

L'architettura del bot è divisa in diversi componenti principali:

1.  **DataFeed**: Si connette all'exchange (Binance Futures) per scaricare dati OHLCV e calcolare una vasta gamma di indicatori tecnici e di microstruttura del mercato.
2.  **AlphaEngine**: Il "cervello" della strategia. Analizza i dati forniti dal `DataFeed` e genera uno **score numerico**. Uno score positivo indica un sentiment rialzista, mentre uno negativo indica un sentiment ribassista.
3.  **MLFilter (Opzionale)**: Se un segnale di trading viene generato (score sopra/sotto una certa soglia), questo filtro utilizza un modello pre-allenato per decidere se approvare o scartare il trade, basandosi su una probabilità di successo calcolata.
4.  **SentimentSignal (Opzionale)**: Aggiunge un ulteriore livello di conferma, analizzando il sentiment del mercato per la crypto specifica. Può bloccare un trade se il sentiment è fortemente contrario alla direzione del segnale.
5.  **RiskManager & Execution**: Gestisce il capitale, calcola la dimensione della posizione (position sizing) in base al rischio e al Criterio di Kelly, e apre/chiude i trade.

## ⚙️ Installazione

1.  **Clona il repository**:
    ```bash
    git clone https://github.com/nicopugofficial/bot-trading.git
    cd bot-trading
    ```

2.  **Crea un ambiente virtuale** (consigliato):
    ```bash
    python -m venv venv
    source venv/bin/activate  # Su Windows: venv\Scripts\activate
    ```

3.  **Installa le dipendenze**:
    ```bash
    pip install ccxt pandas pandas-ta numpy requests lightgbm scikit-learn
    ```

## ▶️ Utilizzo

### 1. Allenare il Modello di Machine Learning (Consigliato)

Prima di usare il bot, è una buona idea allenare il modello ML con dati freschi.

-   **Per una singola crypto (es. BTC):**
    ```bash
    python ml_trainer.py BTC
    ```

-   **Per tutte le crypto principali (richiede tempo):**
    ```bash
    python ml_trainer.py ALL
    ```
    Questo script genera un file `trade_filter_all.pkl` (o specifico per crypto) nella cartella `ml_models`.

### 2. Eseguire il Backtest con il Filtro ML

Per confrontare la performance della strategia con e senza il filtro ML.

-   **Per una singola crypto:**
    ```bash
    python backtest_ml.py BTC
    ```

-   **Per tutte le crypto principali:**
    ```bash
    python backtest_ml.py ALL
    ```
    I risultati verranno mostrati a schermo e salvati in `backtest_ml_comparison.txt`.

### 3. Avviare il Bot in Live (Modalità Simulazione)

Il bot opera in modalità "paper trading" (non usa soldi reali).

```bash
python live_bot.py
```

Ti verrà chiesto di inserire il simbolo della criptovaluta che vuoi tradare (es. `BTC`, `ETH`, `SOL`). Il bot inizierà a monitorare il mercato e ad aprire/chiudere posizioni simulate. I risultati verranno stampati a schermo e registrati nel file `trade_journal_[SYMBOL].csv`.

## 🛠️ Configurazione

Le principali configurazioni si trovano all'inizio del file `live_bot.py`:

-   `TIMEFRAME`: Il timeframe delle candele da analizzare (es. '15m', '1h').
-   `CAPITAL`: Il capitale iniziale per la simulazione.
-   `RISK_PCT`: La percentuale massima di capitale da rischiare per singolo trade.
-   `SYMBOL_CONFIG`: Qui puoi impostare soglie di score e moltiplicatori di Stop Loss / Take Profit specifici per ogni criptovaluta.

## 🧠 Concetti di Trading Implementati

Questo bot non si basa su semplici incroci di medie mobili. I suoi segnali derivano da concetti avanzati di trading, tra cui:

-   **Microstruttura del Mercato**: Order Blocks, Fair Value Gaps, Liquidity Grabs.
-   **Analisi del Volume**: VWAP, TWAP, Cumulative Volume Delta (CVD).
-   **Dati sui Derivati**: Funding Rate, Long/Short Ratio, Basis Spot-Futures.
-   **Gestione del Rischio Istituzionale**: Criterio di Kelly, Maximum Drawdown, Sharpe/Sortino Ratio.

Per un elenco completo, fare riferimento al file `concetti_trading.txt`.

## ⚠️ Disclaimer

Questo progetto è fornito solo a scopo educativo e di ricerca. Il trading di criptovalute è estremamente rischioso e può portare a perdite significative. Non utilizzare questo bot con denaro reale senza una profonda comprensione dei rischi e senza averlo testato approfonditamente. Gli autori non sono responsabili per eventuali perdite finanziarie.
