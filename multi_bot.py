"""
MULTI-ASSET TRADING BOT LAUNCHER
Lancia il bot su più crypto simultaneamente in processi separati.

Usage:
    python multi_bot.py
    python multi_bot.py BTC ETH SOL
"""

import subprocess
import sys
import time
import os
from datetime import datetime

# Crypto di default da monitorare
DEFAULT_CRYPTOS = ['BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'BNB', 'ADA', 'ZEC', 'LTC', 'XLM']

def launch_bot(crypto):
    """Lancia un'istanza del bot per una singola crypto"""
    # Crea un file batch temporaneo per passare l'input
    script = f'''
import sys
sys.path.insert(0, r'{os.getcwd()}')

# Simula input utente
import builtins
original_input = builtins.input
def mock_input(prompt=""):
    if "Crypto" in prompt:
        return "{crypto}"
    return original_input(prompt)
builtins.input = mock_input

# Importa e avvia il bot
exec(open("live_bot.py", encoding="utf-8").read())
'''
    
    # Salva script temporaneo
    script_file = f"_temp_bot_{crypto}.py"
    with open(script_file, 'w', encoding='utf-8') as f:
        f.write(script)
    
    # Lancia in un nuovo processo con finestra separata
    if sys.platform == 'win32':
        # Su Windows, usa 'start' con titolo tra virgolette
        cmd = f'start "Bot-{crypto}" python "{script_file}"'
        process = subprocess.Popen(cmd, shell=True)
    else:
        process = subprocess.Popen(['python', script_file])
    
    return process

def main():
    print("=" * 60)
    print("MULTI-ASSET TRADING BOT LAUNCHER")
    print("=" * 60)
    
    # Prendi crypto da CLI o usa default
    if len(sys.argv) > 1:
        cryptos = [c.upper() for c in sys.argv[1:]]
    else:
        print(f"\nCrypto di default: {', '.join(DEFAULT_CRYPTOS)}")
        custom = input("Premi INVIO per usare default, o inserisci crypto separate da spazio: ").strip()
        if custom:
            cryptos = [c.upper() for c in custom.split()]
        else:
            cryptos = DEFAULT_CRYPTOS
    
    print(f"\n[INFO] Avvio bot per: {', '.join(cryptos)}")
    print("-" * 60)
    
    processes = []
    for crypto in cryptos:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Lancio bot per {crypto}...")
        proc = launch_bot(crypto)
        processes.append((crypto, proc))
        time.sleep(2)  # Delay tra avvii per non sovraccaricare API
    
    print("-" * 60)
    print(f"\n[OK] {len(cryptos)} bot avviati in finestre separate!")
    print("[INFO] Ogni bot scrive su un trade_journal separato (es: trade_journal_BTCUSDT.csv)")
    print("\n[CTRL+C per terminare questo launcher - i bot continueranno a girare]")
    
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        print("\n[INFO] Launcher terminato. I bot continuano a girare nelle loro finestre.")
        # Pulisci file temporanei
        for crypto in cryptos:
            try:
                os.remove(f"_temp_bot_{crypto}.py")
            except:
                pass

if __name__ == "__main__":
    main()
