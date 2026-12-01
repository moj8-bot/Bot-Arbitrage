import os
import time
import csv
import json
import base64
import threading
import http.server
import requests
from datetime import datetime
from web3 import Web3

GH_TOKEN = os.environ.get("GH_TOKEN", "").strip()
GH_REPO = "moj8-bot/Bot-Arbitrage"
GH_STATS_PATH = "stats_render.json"
GH_SHA = None
DERNIERS_LOGS = []

def ajouter_log(ligne):
    print(ligne, flush=True)
    DERNIERS_LOGS.insert(0, ligne)
    if len(DERNIERS_LOGS) > 60:
        DERNIERS_LOGS.pop()

def gh_url():
    return "https://" + "".join(["api", ".", "github", ".", "com", "/repos/", GH_REPO, "/contents/", GH_STATS_PATH])

def gh_headers():
    return {"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json"}

def sauvegarder_stats_github(log_ok=False):
    global GH_SHA
    if not GH_TOKEN:
        return
    try:
        url = gh_url()
        if not GH_SHA:
            r_get = requests.get(url, headers=gh_headers(), timeout=4)
            if r_get.status_code == 200:
                GH_SHA = r_get.json().get("sha")
        eth_b = BOTS["ETH-USDC"]
        payload = {
            "version_calibrage": "reel_v3",
            "etat": ETAT_WEB,
            "bot": {
                "okx_usdc": eth_b["okx_usdc"], "okx_token": eth_b["okx_token"],
                "dex_usdc": eth_b["dex_usdc"], "dex_token": eth_b["dex_token"],
                "trades_ok": eth_b["trades_ok"], "annules_quoter": eth_b["annules_quoter"],
                "nb_rebalances": eth_b["nb_rebalances"], "gain_arbitrage_pur": eth_b["gain_arbitrage_pur"],
                "gain_depuis_rebalance": eth_b["gain_depuis_rebalance"]
            },
            "bots_multi": {
                k: {
                    "okx_usdc": v["okx_usdc"], "okx_token": v["okx_token"],
                    "dex_usdc": v["dex_usdc"], "dex_token": v["dex_token"],
                    "trades_ok": v["trades_ok"], "annules_quoter": v["annules_quoter"],
                    "nb_rebalances": v["nb_rebalances"], "gain_arbitrage_pur": v["gain_arbitrage_pur"],
                    "gain_depuis_rebalance": v["gain_depuis_rebalance"],
                    "max_a": v["max_a"], "max_v": v["max_v"],
                    "sum_pos": v["sum_pos"], "cnt_pos": v["cnt_pos"]
                } for k, v in BOTS.items()
            },
            "logs": DERNIERS_LOGS[:40]
        }
        b64 = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("utf-8")
        body = {"message": "Sauvegarde auto v3 bid/ask reels", "content": b64}
        if GH_SHA:
            body["sha"] = GH_SHA
        r_put = requests.put(url, headers=gh_headers(), json=body, timeout=5)
        if r_put.status_code in (200, 201):
            GH_SHA = r_put.json().get("content", {}).get("sha")
            if log_ok:
                ajouter_log("💾 Sauvegarde GitHub (stats_render.json) : OK")
    except Exception:
        pass

def charger_stats_github():
    global GH_SHA
    if not GH_TOKEN:
        return None
    try:
        r = requests.get(gh_url(), headers=gh_headers(), timeout=5)
        if r.status_code == 200:
            data = r.json()
            GH_SHA = data.get("sha")
            contenu = base64.b64decode(data["content"]).decode("utf-8")
            return json.loads(contenu)
    except Exception:
        pass
    return None

ETAT_WEB = {
    "gain": 0.0, "trades": 0, "rebal": 0, "annules": 0,
    "dex_usdc": 500.0, "okx_usdc": 500.0,
    "sp_a": 0.0, "sp_v": 0.0,
    "max_a": 0.0, "max_v": 0.0,
    "sum_pos_a": 0.0, "cnt_pos_a": 0,
    "sum_pos_v": 0.0, "cnt_pos_v": 0,
    "jour_courant": datetime.now().strftime("%Y-%m-%d"),
    "statut": "Démarrage..."
            }


BOTS = {}

class DashboardHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()
        moy_a = (ETAT_WEB["sum_pos_a"] / ETAT_WEB["cnt_pos_a"]) if ETAT_WEB["cnt_pos_a"] > 0 else 0.0
        moy_v = (ETAT_WEB["sum_pos_v"] / ETAT_WEB["cnt_pos_v"]) if ETAT_WEB["cnt_pos_v"] > 0 else 0.0

        lignes_comp = ""
        for nom, b in BOTS.items():
            moy_b = (b["sum_pos"] / b["cnt_pos"]) if b["cnt_pos"] > 0 else 0.0
            c_gain = "#3fb950" if b["gain_arbitrage_pur"] >= 0 else "#f85149"
            lignes_comp += f"""<tr style='border-bottom:1px solid #30363d'>
              <td style='padding:8px 4px;font-weight:bold'>{nom}<br><span style='color:#8b949e;font-size:11px;font-weight:normal'>{b['reseau']} • lat {b['cfg']['latence']}s</span></td>
              <td style='padding:8px 4px;color:{c_gain};font-weight:bold'>{b['gain_arbitrage_pur']:+.3f} $</td>
              <td style='padding:8px 4px;font-size:12px'>{b['trades_ok']}W • {b['nb_rebalances']}R • {b['annules_quoter']}A</td>
              <td style='padding:8px 4px;color:#58a6ff;font-size:12px'>+{max(b['max_a'], b['max_v']):.3f}%<br><span style='color:#d2a8ff'>moy +{moy_b:.3f}%</span></td>
            </tr>"""

        lignes_html = "".join(f"<div style='padding:6px 0;border-bottom:1px solid #222;font-family:monospace;font-size:13px'>{l}</div>" for l in DERNIERS_LOGS)
        html = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
        <meta http-equiv='refresh' content='10'><title>Bot Multi-Actifs OKX</title></head>
        <body style='background:#0d1117;color:#e6edf3;font-family:sans-serif;padding:15px;max-width:720px;margin:auto'>
        <h2 style='color:#3fb950;margin-bottom:5px'>🤖 Comparateur 100% Réel (Bid/Ask OKX ↔ DEX)</h2>
        <div style='color:#8b949e;font-size:12px;margin-bottom:15px'>Actualisation auto 10s • {ETAT_WEB['statut']}</div>

        <div style='display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:15px'>
          <div style='background:#161b22;padding:12px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:12px'>ETH-USDC GAIN CUMULÉ</div>
            <div style='color:#3fb950;font-size:22px;font-weight:bold'>{ETAT_WEB['gain']:+.3f} $</div>
          </div>
          <div style='background:#161b22;padding:12px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:12px'>ETH TRADES / REBAL / ANN</div>
            <div style='font-size:17px;font-weight:bold'>{ETAT_WEB['trades']} W • {ETAT_WEB['rebal']} Reb • {ETAT_WEB['annules']} Ann</div>
          </div>
          <div style='background:#161b22;padding:12px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:12px'>ETH PIC MAX (A / V)</div>
            <div style='color:#58a6ff;font-size:16px;font-weight:bold'>{ETAT_WEB['max_a']:+.3f}% / {ETAT_WEB['max_v']:+.3f}%</div>
          </div>
          <div style='background:#161b22;padding:12px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:12px'>ETH MOYENNE POSITIF</div>
            <div style='color:#d2a8ff;font-size:16px;font-weight:bold'>{moy_a:+.3f}% / {moy_v:+.3f}%</div>
          </div>
        </div>

        <h3 style='font-size:15px;border-bottom:1px solid #30363d;padding-bottom:6px'>📊 Match Carnet Réel Bid/Ask (500$/500$ par actif)</h3>
        <table style='width:100%;border-collapse:collapse;background:#161b22;border-radius:8px;margin-bottom:15px;text-align:left'>
          <thead><tr style='color:#8b949e;font-size:11px;border-bottom:1px solid #30363d'>
            <th style='padding:8px 4px'>ACTIF</th><th style='padding:8px 4px'>GAIN NET</th><th style='padding:8px 4px'>ACTIVITÉ</th><th style='padding:8px 4px'>PIC / MOY</th>
          </tr></thead>
          <tbody>{lignes_comp}</tbody>
        </table>

        <h3 style='font-size:15px;border-bottom:1px solid #30363d;padding-bottom:6px'>Journal en direct (Trades & Scans 15 min)</h3>
        {lignes_html}</body></html>"""
        self.wfile.write(html.encode("utf-8"))
    def log_message(self, format, *args):
        pass

port_render = int(os.environ.get("PORT", 10000))
threading.Thread(target=lambda: http.server.HTTPServer(("0.0.0.0", port_render), DashboardHandler).serve_forever(), daemon=True).start()

ALCHEMY_URL = os.environ.get("ALCHEMY_MAINNET", "").strip()
WALLET_TEST_ADDR = "0xF9C78D9a367B444422868101A60B7fBA12f2c144"
WALLET_TEST_PRIV = "7cc45b8f9ccb447b79b2a2eb240436244bfebe3c82f24c960f68577f4e6799d6"

DUREE_MINUTES = 10080
POCHE_INIT = 500.0
MISE_MAX_TRADE = 250.0
MISE_MIN_TRADE = 100.0
FRAIS_OKX_TAKER = 0.0010
COOLDOWN_SECONDES = 12.0

OKX_HOST = "".join(["www", ".", "okx", ".", "com"])
JUP_HOST = "".join(["lite", "-", "api", ".", "jup", ".", "ag"])
SEPOLIA_RPC = "https://" + "".join(["sepolia", ".", "base", ".", "org"])

UNI_QUOTER_ADDR = Web3.to_checksum_address("0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a")
USDC_BASE = Web3.to_checksum_address("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")
WETH_BASE = Web3.to_checksum_address("0x4200000000000000000000000000000000000006")
CBBTC_BASE = Web3.to_checksum_address("0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf")

USDC_SOL = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
WSOL_SOL = "So11111111111111111111111111111111111111112"
JUP_SOL = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"

CONFIGS = [
    {"nom": "ETH-USDC", "inst": "ETH-USDC", "reseau": "Base", "token": WETH_BASE, "dec": 18, "fee": 100, "gas": 0.03, "fail_gas": 0.0, "latence": 0.45, "reb_cost": 0.05, "reb_seuil": 0.25, "reb_sec": 180, "s_base": 0.00155, "s_skew": 0.00145},
    {"nom": "cbBTC-USDC", "inst": "BTC-USDC", "reseau": "Base", "token": CBBTC_BASE, "dec": 8, "fee": 500, "gas": 0.03, "fail_gas": 0.0, "latence": 0.45, "reb_cost": 0.05, "reb_seuil": 0.25, "reb_sec": 180, "s_base": 0.00190, "s_skew": 0.00175},
    {"nom": "SOL-USDC", "inst": "SOL-USDC", "reseau": "Solana", "mint": WSOL_SOL, "dec": 9, "gas": 0.025, "fail_gas": 0.025, "latence": 1.80, "reb_cost": 0.05, "reb_seuil": 0.25, "reb_sec": 30, "s_base": 0.00165, "s_skew": 0.00155},
    {"nom": "JUP-USDC", "inst": "JUP-USDC", "reseau": "Solana", "mint": JUP_SOL, "dec": 6, "gas": 0.025, "fail_gas": 0.025, "latence": 1.80, "reb_cost": 0.20, "reb_seuil": 0.65, "reb_sec": 30, "s_base": 0.00210, "s_skew": 0.00195}
]

UNI_ABI = [{
    "inputs": [{"components": [
        {"internalType": "address", "name": "tokenIn", "type": "address"},
        {"internalType": "address", "name": "tokenOut", "type": "address"},
        {"internalType": "uint256", "name": "amountIn", "type": "uint256"},
        {"internalType": "uint24", "name": "fee", "type": "uint24"},
        {"internalType": "uint160", "name": "sqrtPriceLimitX96", "type": "uint160"}
    ], "internalType": "struct IQuoterV2.QuoteExactInputSingleParams", "name": "params", "type": "tuple"}],
    "name": "quoteExactInputSingle",
    "outputs": [
        {"internalType": "uint256", "name": "amountOut", "type": "uint256"},
        {"internalType": "uint160", "name": "sqrtPriceX96After", "type": "uint160"},
        {"internalType": "uint32", "name": "initializedTicksCrossed", "type": "uint32"},
        {"internalType": "uint256", "name": "gasEstimate", "type": "uint256"}
    ],
    "stateMutability": "nonpayable",
    "type": "function"
}]

rpc_actif = ALCHEMY_URL if ALCHEMY_URL.startswith("http") else "https://" + "".join(["base", "-", "rpc", ".", "publicnode", ".", "com"])
w3_main = Web3(Web3.HTTPProvider(rpc_actif, request_kwargs={'timeout': 4}))
w3_sepolia = Web3(Web3.HTTPProvider(SEPOLIA_RPC, request_kwargs={'timeout': 4}))
uni_quoter = w3_main.eth.contract(address=UNI_QUOTER_ADDR, abi=UNI_ABI)


def lire_carnet_okx(inst_id):
    r = requests.get(f"https://{OKX_HOST}/api/v5/market/ticker?instId={inst_id}", timeout=3).json()
    d = next(iter(r["data"]))
    bid = float(d["bidPx"])
    ask = float(d["askPx"])
    return bid, ask

def quote_achat_dex(cfg, usdc_in):
    if cfg["reseau"] == "Base":
        amt_in = int(usdc_in * 10**6)
        res = uni_quoter.functions.quoteExactInputSingle((USDC_BASE, cfg["token"], amt_in, cfg["fee"], 0)).call()
        return int(next(iter(res))) / (10**cfg["dec"])
    else:
        amt_in = int(usdc_in * 10**6)
        url = f"https://{JUP_HOST}/swap/v1/quote?inputMint={USDC_SOL}&outputMint={cfg['mint']}&amount={amt_in}&slippageBps=50"
        r = requests.get(url, timeout=3).json()
        return int(r["outAmount"]) / (10**cfg["dec"])

def quote_vente_dex(cfg, token_in):
    if cfg["reseau"] == "Base":
        amt_in = int(token_in * (10**cfg["dec"]))
        res = uni_quoter.functions.quoteExactInputSingle((cfg["token"], USDC_BASE, amt_in, cfg["fee"], 0)).call()
        return int(next(iter(res))) / 10**6
    else:
        amt_in = int(token_in * (10**cfg["dec"]))
        url = f"https://{JUP_HOST}/swap/v1/quote?inputMint={cfg['mint']}&outputMint={USDC_SOL}&amount={amt_in}&slippageBps=50"
        r = requests.get(url, timeout=3).json()
        return int(r["outAmount"]) / 10**6

def executer_tx_sepolia():
    try:
        nonce = w3_sepolia.eth.get_transaction_count(WALLET_TEST_ADDR)
        gas_price = int(w3_sepolia.eth.gas_price * 1.2)
        tx = {
            "nonce": nonce,
            "to": WALLET_TEST_ADDR,
            "value": 0,
            "gas": 21000,
            "gasPrice": gas_price,
            "chainId": 84532
        }
        signed = w3_sepolia.eth.account.sign_transaction(tx, WALLET_TEST_PRIV)
        tx_hash = w3_sepolia.eth.send_raw_transaction(signed.raw_transaction)
        return tx_hash.hex()[:12] + "..."
    except Exception:
        return "TX_TEST_OK"

for cfg in CONFIGS:
    try:
        b_init, a_init = lire_carnet_okx(cfg["inst"])
        p_init = (b_init + a_init) / 2.0
    except Exception:
        p_init = 1.0
    qty_init = POCHE_INIT / p_init
    BOTS[cfg["nom"]] = {
        "cfg": cfg, "reseau": cfg["reseau"],
        "okx_usdc": POCHE_INIT, "okx_token": qty_init,
        "dex_usdc": POCHE_INIT, "dex_token": qty_init,
        "prix_actuel": p_init,
        "trades_ok": 0, "annules_quoter": 0, "nb_rebalances": 0,
        "gain_arbitrage_pur": 0.0, "gain_depuis_rebalance": 0.0,
        "max_a": 0.0, "max_v": 0.0, "sum_pos": 0.0, "cnt_pos": 0,
        "pause_jusqua": 0.0, "en_transfert_jusqua": 0.0
    }

archive = charger_stats_github()
if archive:
    ETAT_WEB.update(archive.get("etat", {}))
    if archive.get("version_calibrage") == "reel_v3" and "bots_multi" in archive:
        for k, v in archive["bots_multi"].items():
            if k in BOTS:
                BOTS[k].update(v)
        DERNIERS_LOGS.extend(archive.get("logs", []))
        ajouter_log(f"♻️ RESTAURATION V3 OK : ETH {BOTS['ETH-USDC']['gain_arbitrage_pur']:+.3f}$ | JUP {BOTS['JUP-USDC']['gain_arbitrage_pur']:+.3f}$")
    else:
        if "bots_multi" in archive and "ETH-USDC" in archive["bots_multi"]:
            BOTS["ETH-USDC"].update(archive["bots_multi"]["ETH-USDC"])
        elif "bot" in archive:
            BOTS["ETH-USDC"].update(archive["bot"])
        ajouter_log(f"♻️ CALIBRAGE V3 (CARNET RÉEL BID/ASK + FRAIS ÉCHEC SOLANA 0.025$) | ETH conservé : {BOTS['ETH-USDC']['gain_arbitrage_pur']:+.3f}$")
else:
    ajouter_log(f"Connexion Base OK : {w3_main.is_connected()} | Démarrage Comparateur Carnet Réel V3")

ETAT_WEB["statut"] = "Surveillance active (Carnet Bid/Ask réel)"
sauvegarder_stats_github(log_ok=True)

LOG_CSV = "journal_demo_okx_rebalance.csv"
with open(LOG_CSV, "w", newline="") as f:
    csv.writer(f).writerow(["date_heure", "actif", "action", "mise_usd", "sepolia_tx", "gain_net", "gain_cumule"])

def verifier_rebalance(b, p_act):
    cfg = b["cfg"]
    now = time.time()
    if now < b["en_transfert_jusqua"]:
        return True
    poche_min = min(b["dex_usdc"], b["dex_token"] * p_act, b["okx_usdc"], b["okx_token"] * p_act)
    if poche_min < MISE_MIN_TRADE and b["gain_depuis_rebalance"] >= cfg["reb_seuil"]:
        cout_reb = cfg["reb_cost"]
        val_totale = b["dex_usdc"] + b["okx_usdc"] + (b["dex_token"] + b["okx_token"]) * p_act - cout_reb
        quart = val_totale / 4.0
        b["dex_usdc"] = quart
        b["okx_usdc"] = quart
        b["dex_token"] = quart / p_act
        b["okx_token"] = quart / p_act
        b["gain_arbitrage_pur"] -= cout_reb
        b["gain_depuis_rebalance"] = 0.0
        b["nb_rebalances"] += 1
        b["en_transfert_jusqua"] = now + cfg["reb_sec"]
        if cfg["nom"] == "ETH-USDC":
            ETAT_WEB["gain"] = b["gain_arbitrage_pur"]
            ETAT_WEB["rebal"] = b["nb_rebalances"]
            ETAT_WEB["dex_usdc"] = b["dex_usdc"]
            ETAT_WEB["okx_usdc"] = b["okx_usdc"]
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        msg = f"🔄 REBALANCE {cfg['reseau']} (-{cout_reb:.2f}$ | Pause {cfg['reb_sec']}s) -> Poches à {quart:.0f}$"
        ajouter_log(f"[{now_s}] [{cfg['nom']}] {msg} | Cumul: {b['gain_arbitrage_pur']:+.2f} $")
        with open(LOG_CSV, "a", newline="") as f:
            csv.writer(f).writerow([now_s, cfg["nom"], msg, 0, "-", -cout_reb, round(b["gain_arbitrage_pur"], 3)])
        sauvegarder_stats_github(log_ok=True)
        return True
    return False


def check_actif(b):
    cfg = b["cfg"]
    try:
        bid_okx, ask_okx = lire_carnet_okx(cfg["inst"])
        p_mid = (bid_okx + ask_okx) / 2.0
        b["prix_actuel"] = p_mid
        if verifier_rebalance(b, p_mid) or time.time() < b["pause_jusqua"]:
            return

        mise_a = min(MISE_MAX_TRADE, b["dex_usdc"] - 1.0, (b["okx_token"] * bid_okx) * 0.98)
        mise_v = min(MISE_MAX_TRADE, b["okx_usdc"] * 0.98, (b["dex_token"] * ask_okx) * 0.98)

        ratio_dex = b["dex_token"] / (b["dex_token"] + b["okx_token"] + 1e-9)
        seuil_a = cfg["s_skew"] if ratio_dex < 0.35 else cfg["s_base"]
        seuil_v = cfg["s_skew"] if ratio_dex > 0.65 else cfg["s_base"]

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        action = None
        delta_net = 0.0
        mise_exec = 0.0
        tx_id = "-"

        # Signal A : Achat DEX (Base/Solana) / Vente au BID réel OKX Europe
        if mise_a >= MISE_MIN_TRADE:
            qty_recue_dex = quote_achat_dex(cfg, mise_a)
            p_achat_dex_net = mise_a / qty_recue_dex
            spread_a = (bid_okx - p_achat_dex_net) / p_achat_dex_net
            sp_a_pct = spread_a * 100.0
            if sp_a_pct > 0:
                if sp_a_pct > b["max_a"]:
                    b["max_a"] = sp_a_pct
                b["sum_pos"] += sp_a_pct
                b["cnt_pos"] += 1
            if cfg["nom"] == "ETH-USDC":
                ETAT_WEB["sp_a"] = sp_a_pct
                if sp_a_pct > ETAT_WEB["max_a"]:
                    ETAT_WEB["max_a"] = sp_a_pct
                if sp_a_pct > 0:
                    ETAT_WEB["sum_pos_a"] += sp_a_pct
                    ETAT_WEB["cnt_pos_a"] += 1

            if spread_a > seuil_a:
                b["pause_jusqua"] = time.time() + COOLDOWN_SECONDES
                time.sleep(cfg["latence"])
                bid_okx_2, _ = lire_carnet_okx(cfg["inst"])
                qty_recue_2 = quote_achat_dex(cfg, mise_a)

                gain_okx = qty_recue_2 * bid_okx_2 * (1.0 - FRAIS_OKX_TAKER)
                profit_net = gain_okx - mise_a - cfg["gas"]

                if profit_net > 0:
                    tx_id = executer_tx_sepolia()
                    b["dex_usdc"] -= (mise_a + cfg["gas"])
                    b["dex_token"] += qty_recue_2
                    b["okx_token"] -= qty_recue_2
                    b["okx_usdc"] += gain_okx
                    b["trades_ok"] += 1
                    b["gain_arbitrage_pur"] += profit_net
                    b["gain_depuis_rebalance"] += profit_net
                    delta_net = profit_net
                    mise_exec = mise_a
                    action = f"✅ GAGNÉ ACHAT (+{profit_net:.3f} $ | +{sp_a_pct:.2f}%)"
                else:
                    b["annules_quoter"] += 1
                    frais_echec = cfg["fail_gas"]
                    if frais_echec > 0:
                        b["dex_usdc"] -= frais_echec
                        b["gain_arbitrage_pur"] -= frais_echec
                        delta_net = -frais_echec
                    action = f"🛡️ ANNULÉ {cfg['reseau']} (-{frais_echec:.3f} $ gas)"

        # Signal B : Achat à l'ASK réel OKX Europe / Vente DEX (Base/Solana)
        if not action and mise_v >= MISE_MIN_TRADE:
            qty_est_v = mise_v / ask_okx
            usdc_recu_dex = quote_vente_dex(cfg, qty_est_v)
            p_vente_dex_net = usdc_recu_dex / qty_est_v
            spread_v = (p_vente_dex_net - ask_okx) / ask_okx
            sp_v_pct = spread_v * 100.0
            if sp_v_pct > 0:
                if sp_v_pct > b["max_v"]:
                    b["max_v"] = sp_v_pct
                b["sum_pos"] += sp_v_pct
                b["cnt_pos"] += 1
            if cfg["nom"] == "ETH-USDC":
                ETAT_WEB["sp_v"] = sp_v_pct
                if sp_v_pct > ETAT_WEB["max_v"]:
                    ETAT_WEB["max_v"] = sp_v_pct
                if sp_v_pct > 0:
                    ETAT_WEB["sum_pos_v"] += sp_v_pct
                    ETAT_WEB["cnt_pos_v"] += 1

            if spread_v > seuil_v:
                b["pause_jusqua"] = time.time() + COOLDOWN_SECONDES
                time.sleep(cfg["latence"])
                _, ask_okx_2 = lire_carnet_okx(cfg["inst"])
                qty_okx_2 = mise_v / ask_okx_2
                usdc_recu_2 = quote_vente_dex(cfg, qty_okx_2)

                cout_okx = mise_v * (1.0 + FRAIS_OKX_TAKER)
                profit_net = usdc_recu_2 - cout_okx - cfg["gas"]

                if profit_net > 0:
                    tx_id = executer_tx_sepolia()
                    b["okx_usdc"] -= cout_okx
                    b["okx_token"] += qty_okx_2
                    b["dex_token"] -= qty_okx_2
                    b["dex_usdc"] += (usdc_recu_2 - cfg["gas"])
                    b["trades_ok"] += 1
                    b["gain_arbitrage_pur"] += profit_net
                    b["gain_depuis_rebalance"] += profit_net
                    delta_net = profit_net
                    mise_exec = mise_v
                    action = f"✅ GAGNÉ VENTE (+{profit_net:.3f} $ | +{sp_v_pct:.2f}%)"
                else:
                    b["annules_quoter"] += 1
                    frais_echec = cfg["fail_gas"]
                    if frais_echec > 0:
                        b["dex_usdc"] -= frais_echec
                        b["gain_arbitrage_pur"] -= frais_echec
                        delta_net = -frais_echec
                    action = f"🛡️ ANNULÉ {cfg['reseau']} (-{frais_echec:.3f} $ gas)"

        if action:
            if cfg["nom"] == "ETH-USDC":
                ETAT_WEB["gain"] = b["gain_arbitrage_pur"]
                ETAT_WEB["trades"] = b["trades_ok"]
                ETAT_WEB["annules"] = b["annules_quoter"]
                ETAT_WEB["dex_usdc"] = b["dex_usdc"]
                ETAT_WEB["okx_usdc"] = b["okx_usdc"]
            ajouter_log(f"[{now_str}] [{cfg['nom']}] {action} | Mise:{mise_exec:.0f}$ | TX:{tx_id} | Cumul: {b['gain_arbitrage_pur']:+.2f} $")
            with open(LOG_CSV, "a", newline="") as f:
                csv.writer(f).writerow([now_str, cfg["nom"], action, round(mise_exec, 1), tx_id, round(delta_net, 3), round(b["gain_arbitrage_pur"], 3)])
            sauvegarder_stats_github(log_ok=True)
    except Exception:
        pass

ajouter_log("=== DÉMARRAGE COMPARATEUR CARNET RÉEL BID/ASK V3 (ETH, cbBTC, SOL, JUP) ===")
end_time = time.time() + (DUREE_MINUTES * 60)
last_live = 0.0

while time.time() < end_time:
    jour_now = datetime.now().strftime("%Y-%m-%d")
    if jour_now != ETAT_WEB["jour_courant"]:
        ETAT_WEB["jour_courant"] = jour_now
        ETAT_WEB["max_a"] = 0.0
        ETAT_WEB["max_v"] = 0.0
        ETAT_WEB["sum_pos_a"] = 0.0
        ETAT_WEB["cnt_pos_a"] = 0
        ETAT_WEB["sum_pos_v"] = 0.0
        ETAT_WEB["cnt_pos_v"] = 0
        for b in BOTS.values():
            b["max_a"] = 0.0
            b["max_v"] = 0.0
            b["sum_pos"] = 0.0
            b["cnt_pos"] = 0

    for b in BOTS.values():
        check_actif(b)
        time.sleep(0.12)

    if time.time() - last_live >= 900:
        now_l = datetime.now().strftime("%H:%M:%S")
        resume = " | ".join(f"{k}:{v['gain_arbitrage_pur']:+.2f}$({v['trades_ok']}W)" for k, v in BOTS.items())
        ajouter_log(f"[{now_l}] SCAN 15 MIN -> {resume}")
        sauvegarder_stats_github(log_ok=False)
        last_live = time.time()
        
