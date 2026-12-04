import os
import time
import csv
import json
import base64
import threading
import http.server
import requests
from collections import deque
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
    if len(DERNIERS_LOGS) > 65:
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
        payload = {
            "version_calibrage": "vm_10k_v6_3actifs",
            "etat": ETAT_WEB,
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
            "algos_ct": {
                k: {
                    "gain": v["gain"], "wins": v["wins"], "losses": v["losses"],
                    "annules": v["annules"], "max_dd": v["max_dd"]
                } for k, v in ALGOS_CT.items()
            },
            "logs": DERNIERS_LOGS[:45]
        }
        b64 = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("utf-8")
        body = {"message": "Sauvegarde auto 6 strategies", "content": b64}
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
    "gain": 0.0, "trades": 0, "rebal": 0, "annules": 0, "rpc_lag": 0,
    "dex_usdc": 2500.0, "okx_usdc": 2500.0,
    "sp_a": 0.0, "sp_v": 0.0,
    "max_a": 0.0, "max_v": 0.0,
    "sum_pos_a": 0.0, "cnt_pos_a": 0,
    "sum_pos_v": 0.0, "cnt_pos_v": 0,
    "jour_courant": datetime.now().strftime("%Y-%m-%d"),
    "statut": "Démarrage..."
}

BOTS = {}
ALGOS_CT = {
    "1. OBI Carnet Pro (SOL)": {
        "desc": "Mur réel ≥6.0x (0.6s) + Vol>150k$ • TP +0.35% / SL -0.14%",
        "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0,
        "pos": None, "cooldown": 0.0, "signal_live": "Scan L2 Pro..."
    },
    "2. Spike Reversal (ETH/SOL)": {
        "desc": "Choc ≥1.10%/60s + rebond • TP +0.40% / SL -0.22%",
        "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0,
        "pos": None, "cooldown": 0.0, "signal_live": "Scan chocs ≥1.1%..."
    },
    "3. Pairs Trading (SOL/ETH)": {
        "desc": "Écart ≥1.10%/30m • TP +0.45% / SL -0.25%",
        "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0,
        "pos": None, "cooldown": 0.0, "signal_live": "Scan spread 30m..."
    }
}



class DashboardHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()

        lignes_comp = ""
        for nom, b in BOTS.items():
            moy_b = (b["sum_pos"] / b["cnt_pos"]) if b["cnt_pos"] > 0 else 0.0
            c_gain = "#3fb950" if b["gain_arbitrage_pur"] >= 0 else "#f85149"
            pic_val = max(b["max_a"], b["max_v"])
            lignes_comp += f"""<tr style='border-bottom:1px solid #30363d'>
              <td style='padding:8px 4px;font-weight:bold'>{nom}<br><span style='color:#8b949e;font-size:11px;font-weight:normal'>{b['reseau']} • lat {b['cfg']['latence']}s</span></td>
              <td style='padding:8px 4px;color:{c_gain};font-weight:bold'>{b['gain_arbitrage_pur']:+.2f} €</td>
              <td style='padding:8px 4px;font-size:12px'>{b['trades_ok']}W • {b['nb_rebalances']}R • {b['annules_quoter']}A</td>
              <td style='padding:8px 4px;color:#58a6ff;font-size:12px'>{pic_val:+.3f}%<br><span style='color:#d2a8ff'>moy +{moy_b:.3f}%</span></td>
            </tr>"""

        lignes_ct = ""
        for nom, a in ALGOS_CT.items():
            c_g = "#3fb950" if a["gain"] >= 0 else "#f85149"
            statut_pos = f"<span style='color:#f0883e'>EN COURS ({a['pos']['sens']})</span>" if a["pos"] else a["signal_live"]
            lignes_ct += f"""<tr style='border-bottom:1px solid #30363d'>
              <td style='padding:8px 4px;font-weight:bold'>{nom}<br><span style='color:#8b949e;font-size:11px;font-weight:normal'>{a['desc']}</span></td>
              <td style='padding:8px 4px;color:{c_g};font-weight:bold'>{a['gain']:+.2f} €<br><span style='color:#f85149;font-size:11px'>DD {a['max_dd']:.2f}€</span></td>
              <td style='padding:8px 4px;font-size:12px'>{a['wins']}W • {a['losses']}L • {a['annules']}A</td>
              <td style='padding:8px 4px;color:#58a6ff;font-size:11px'>{statut_pos}</td>
            </tr>"""

        total_arb = sum(b["gain_arbitrage_pur"] for b in BOTS.values())
        total_ct = sum(a["gain"] for a in ALGOS_CT.values())
        total_global = total_arb + total_ct
        lignes_html = "".join(f"<div style='padding:6px 0;border-bottom:1px solid #222;font-family:monospace;font-size:13px'>{l}</div>" for l in DERNIERS_LOGS)
        html = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
        <meta http-equiv='refresh' content='10'><title>Labo 6 Stratégies VM 10k€</title></head>
        <body style='background:#0d1117;color:#e6edf3;font-family:sans-serif;padding:15px;max-width:740px;margin:auto'>
        <h2 style='color:#3fb950;margin-bottom:5px'>🤖 Labo 6 Stratégies (Arbitrage + Algos Court Terme)</h2>
        <div style='color:#8b949e;font-size:12px;margin-bottom:15px'>Capital 10k€/stratégie • Mises 1200€ • Carnet réel Bid/Ask • RPC Lag ignorés: {ETAT_WEB['rpc_lag']}</div>

        <div style='display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:15px'>
          <div style='background:#161b22;padding:10px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:11px'>GAIN GLOBAL (6 STRAT.)</div>
            <div style='color:#3fb950;font-size:20px;font-weight:bold'>{total_global:+.2f} €</div>
          </div>
          <div style='background:#161b22;padding:10px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:11px'>ARBITRAGE (3 ACTIFS)</div>
            <div style='color:#58a6ff;font-size:18px;font-weight:bold'>{total_arb:+.2f} €</div>
          </div>
          <div style='background:#161b22;padding:10px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:11px'>ALGOS COURT TERME (3)</div>
            <div style='color:#d2a8ff;font-size:18px;font-weight:bold'>{total_ct:+.2f} €</div>
          </div>
        </div>

        <h3 style='font-size:15px;border-bottom:1px solid #30363d;padding-bottom:6px'>⚡ Nouveaux Algos Court Terme (Carnet Hyperliquid • Mises 1200€)</h3>
        <table style='width:100%;border-collapse:collapse;background:#161b22;border-radius:8px;margin-bottom:15px;text-align:left'>
          <thead><tr style='color:#8b949e;font-size:11px;border-bottom:1px solid #30363d'>
            <th style='padding:8px 4px'>ALGORITHME</th><th style='padding:8px 4px'>GAIN / DD</th><th style='padding:8px 4px'>RÉSULTATS</th><th style='padding:8px 4px'>SIGNAL LIVE</th>
          </tr></thead>
          <tbody>{lignes_ct}</tbody>
        </table>

        <h3 style='font-size:15px;border-bottom:1px solid #30363d;padding-bottom:6px'>📊 Arbitrage Existant (4×2500€ par actif | Mises 1200€)</h3>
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
POCHE_INIT = 2500.0
MISE_FIXE_TRADE = 1200.0
FRAIS_OKX_TAKER = 0.0010
FRAIS_HL_MAKER = 0.00010
FRAIS_HL_TAKER = 0.00035
COOLDOWN_SECONDES = 12.0

OKX_HOST = "".join(["www", ".", "okx", ".", "com"])
JUP_HOST = "".join(["lite", "-", "api", ".", "jup", ".", "ag"])
HL_HOST = "".join(["api", ".", "hyperliquid", ".", "xyz"])
SEPOLIA_RPC = "https://" + "".join(["sepolia", ".", "base", ".", "org"])

UNI_QUOTER_ADDR = Web3.to_checksum_address("0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a")
AERO_QUOTER_ADDR = Web3.to_checksum_address("0x254cF9E1E6e233aa1AC962CB9B05b2cfeAaE15b0")
USDC_BASE = Web3.to_checksum_address("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")
WETH_BASE = Web3.to_checksum_address("0x4200000000000000000000000000000000000006")
WSTETH_BASE = Web3.to_checksum_address("0xc1CBa3fCea344f92D9239c08C0568f6F2F0ee452")

USDC_SOL = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
WSOL_SOL = "So11111111111111111111111111111111111111112"

CONFIGS = [
    {"nom": "ETH-USDC", "mode": "CEX_DEX", "inst": "ETH-USDC", "reseau": "Base", "token": WETH_BASE, "dec": 18, "fee": 100, "gas": 0.03, "fail_gas": 0.0, "latence": 0.25, "reb_cost": 0.05, "reb_sec": 180, "s_base": 0.00150, "s_skew": 0.00145},
    {"nom": "SOL-USDC", "mode": "CEX_DEX", "inst": "SOL-USDC", "reseau": "Solana", "mint": WSOL_SOL, "dec": 9, "gas": 0.025, "fail_gas": 0.025, "latence": 0.65, "reb_cost": 0.05, "reb_sec": 30, "s_base": 0.00160, "s_skew": 0.00155},
    {"nom": "wstETH-WETH", "mode": "DEX_DEX", "inst": "ETH-USDC", "reseau": "Base Uni↔Aero", "uni_fee": 100, "aero_ts": 50, "gas": 0.035, "fail_gas": 0.02, "latence": 0.25, "reb_cost": 0.03, "reb_sec": 15, "s_base": 0.00055, "s_skew": 0.00050}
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

AERO_ABI = [{
    "inputs": [{"components": [
        {"internalType": "address", "name": "tokenIn", "type": "address"},
        {"internalType": "address", "name": "tokenOut", "type": "address"},
        {"internalType": "uint256", "name": "amountIn", "type": "uint256"},
        {"internalType": "int24", "name": "tickSpacing", "type": "int24"},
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

RPC_MODE = "ALCHEMY PRIVÉ" if ALCHEMY_URL.startswith("http") else "MAINNET.BASE.ORG"
rpc_actif = ALCHEMY_URL if ALCHEMY_URL.startswith("http") else "https://" + "".join(["mainnet", ".", "base", ".", "org"])
w3_main = Web3(Web3.HTTPProvider(rpc_actif, request_kwargs={'timeout': 4}))
w3_sepolia = Web3(Web3.HTTPProvider(SEPOLIA_RPC, request_kwargs={'timeout': 4}))
uni_quoter = w3_main.eth.contract(address=UNI_QUOTER_ADDR, abi=UNI_ABI)
aero_quoter = w3_main.eth.contract(address=AERO_QUOTER_ADDR, abi=AERO_ABI)


def verifier_bloc_frais():
    bloc = w3_main.eth.get_block("latest")
    retard = time.time() - int(bloc["timestamp"])
    if retard > 6.0:
        ETAT_WEB["rpc_lag"] += 1
        raise ValueError("Bloc Base perime")

def lire_carnet_okx(inst_id):
    r = requests.get(f"https://{OKX_HOST}/api/v5/market/ticker?instId={inst_id}", timeout=3).json()
    d = next(iter(r["data"]))
    return float(d["bidPx"]), float(d["askPx"])

def lire_l2_hyperliquid(coin):
    r = requests.post(f"https://{HL_HOST}/info", json={"type": "l2Book", "coin": coin}, timeout=3).json()
    bids = r["levels"][0][:5]
    asks = r["levels"][1][:5]
    best_bid = float(bids[0]["px"])
    best_ask = float(asks[0]["px"])
    vol_bid = sum(float(x["sz"]) * float(x["px"]) for x in bids)
    vol_ask = sum(float(x["sz"]) * float(x["px"]) for x in asks)
    return best_bid, best_ask, vol_bid, vol_ask

def quote_uni_base(token_in, token_out, amt_in_wei, fee=100):
    verifier_bloc_frais()
    res = uni_quoter.functions.quoteExactInputSingle((token_in, token_out, int(amt_in_wei), fee, 0)).call()
    return int(next(iter(res)))

def quote_aero_base(token_in, token_out, amt_in_wei, ts=50):
    verifier_bloc_frais()
    for t in (10, 50, 100, 1):
        try:
            res = aero_quoter.functions.quoteExactInputSingle((token_in, token_out, int(amt_in_wei), t, 0)).call()
            return int(next(iter(res)))
        except Exception:
            continue
    raise ValueError("Pool Aero introuvable")

def quote_achat_dex(cfg, usdc_in):
    if cfg["reseau"] == "Base":
        amt_in = int(usdc_in * 10**6)
        return quote_uni_base(USDC_BASE, cfg["token"], amt_in, cfg["fee"]) / (10**cfg["dec"])
    amt_in = int(usdc_in * 10**6)
    url = f"https://{JUP_HOST}/swap/v1/quote?inputMint={USDC_SOL}&outputMint={cfg['mint']}&amount={amt_in}&slippageBps=50"
    return int(requests.get(url, timeout=3).json()["outAmount"]) / (10**cfg["dec"])

def quote_vente_dex(cfg, token_in):
    if cfg["reseau"] == "Base":
        amt_in = int(token_in * (10**cfg["dec"]))
        return quote_uni_base(cfg["token"], USDC_BASE, amt_in, cfg["fee"]) / 10**6
    amt_in = int(token_in * (10**cfg["dec"]))
    url = f"https://{JUP_HOST}/swap/v1/quote?inputMint={cfg['mint']}&outputMint={USDC_SOL}&amount={amt_in}&slippageBps=50"
    return int(requests.get(url, timeout=3).json()["outAmount"]) / 10**6

def executer_tx_sepolia():
    try:
        nonce = w3_sepolia.eth.get_transaction_count(WALLET_TEST_ADDR)
        gas_price = int(w3_sepolia.eth.gas_price * 1.2)
        tx = {"nonce": nonce, "to": WALLET_TEST_ADDR, "value": 0, "gas": 21000, "gasPrice": gas_price, "chainId": 84532}
        signed = w3_sepolia.eth.account.sign_transaction(tx, WALLET_TEST_PRIV)
        return w3_sepolia.eth.send_raw_transaction(signed.raw_transaction).hex()[:12] + "..."
    except Exception:
        return "TX_TEST_OK"


for cfg in CONFIGS:
    try:
        b_init, a_init = lire_carnet_okx(cfg["inst"])
        p_init = (b_init + a_init) / 2.0
    except Exception:
        p_init = 1500.0
    if cfg["mode"] == "DEX_DEX":
        try:
            ratio_wst = quote_uni_base(WSTETH_BASE, WETH_BASE, 10**18, 100) / 1e18
        except Exception:
            ratio_wst = 1.185
        p_wsteth = p_init * ratio_wst
        BOTS[cfg["nom"]] = {
            "cfg": cfg, "reseau": cfg["reseau"],
            "okx_usdc": POCHE_INIT, "okx_token": POCHE_INIT / p_wsteth,
            "dex_usdc": POCHE_INIT, "dex_token": POCHE_INIT / p_wsteth,
            "prix_actuel": p_init, "ratio_wst": ratio_wst,
            "trades_ok": 0, "annules_quoter": 0, "nb_rebalances": 0,
            "gain_arbitrage_pur": 0.0, "gain_depuis_rebalance": 0.0,
            "max_a": -9.9, "max_v": -9.9, "sum_pos": 0.0, "cnt_pos": 0,
            "pause_jusqua": 0.0, "en_transfert_jusqua": 0.0
        }
    else:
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
if archive and archive.get("version_calibrage") == "vm_10k_v6_3actifs" and "bots_multi" in archive:
    ETAT_WEB.update(archive.get("etat", {}))
    for k, v in archive["bots_multi"].items():
        if k in BOTS:
            BOTS[k].update(v)
        if "algos_ct" in archive:
            for k, v in archive["algos_ct"].items():
                if k in ALGOS_CT:
                    ALGOS_CT[k].update(v)
    DERNIERS_LOGS.extend(archive.get("logs", []))
    ajouter_log(f"♻️ RESTAURATION 6 STRATÉGIES OK : ETH {BOTS['ETH-USDC']['gain_arbitrage_pur']:+.2f}€")
else:
    ajouter_log(f"🚀 DÉMARRAGE LABO 6 STRATÉGIES ({RPC_MODE} : {w3_main.is_connected()})")

ETAT_WEB["statut"] = f"Surveillance active 6 stratégies ({RPC_MODE})"
sauvegarder_stats_github(log_ok=True)

LOG_CSV = "journal_demo_okx_rebalance.csv"
with open(LOG_CSV, "w", newline="") as f:
    csv.writer(f).writerow(["date_heure", "actif", "action", "mise_eur", "sepolia_tx", "gain_net", "gain_cumule"])

def verifier_rebalance(b, p_act):
    cfg = b["cfg"]
    now = time.time()
    if now < b["en_transfert_jusqua"]:
        return True
    if cfg["mode"] == "DEX_DEX":
        p_wst = p_act * b.get("ratio_wst", 1.185)
        poche_min = min(b["dex_usdc"], b["dex_token"] * p_wst, b["okx_usdc"], b["okx_token"] * p_wst)
        if poche_min < MISE_FIXE_TRADE and b["gain_depuis_rebalance"] >= 0.30:
            cout_reb = cfg["reb_cost"]
            val_totale = b["dex_usdc"] + b["okx_usdc"] + (b["dex_token"] + b["okx_token"]) * p_wst - cout_reb
            quart = val_totale / 4.0
            b["dex_usdc"] = b["okx_usdc"] = quart
            b["dex_token"] = b["okx_token"] = quart / p_wst
            b["gain_arbitrage_pur"] -= cout_reb
            b["gain_depuis_rebalance"] = 0.0
            b["nb_rebalances"] += 1
            b["en_transfert_jusqua"] = now + cfg["reb_sec"]
            sauvegarder_stats_github(log_ok=True)
            return True
        return False

    poche_min = min(b["dex_usdc"], b["dex_token"] * p_act, b["okx_usdc"], b["okx_token"] * p_act)
    if poche_min < MISE_FIXE_TRADE and b["gain_depuis_rebalance"] >= 0.50:
        cout_reb = cfg["reb_cost"]
        val_totale = b["dex_usdc"] + b["okx_usdc"] + (b["dex_token"] + b["okx_token"]) * p_act - cout_reb
        quart = val_totale / 4.0
        b["dex_usdc"] = b["okx_usdc"] = quart
        b["dex_token"] = b["okx_token"] = quart / p_act
        b["gain_arbitrage_pur"] -= cout_reb
        b["gain_depuis_rebalance"] = 0.0
        b["nb_rebalances"] += 1
        b["en_transfert_jusqua"] = now + cfg["reb_sec"]
        if cfg["nom"] == "ETH-USDC":
            ETAT_WEB["gain"] = b["gain_arbitrage_pur"]
            ETAT_WEB["rebal"] = b["nb_rebalances"]
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ajouter_log(f"[{now_s}] [{cfg['nom']}] 🔄 REBALANCE (-{cout_reb:.2f}€) -> Poches à {quart:.0f}€")
        sauvegarder_stats_github(log_ok=True)
        return True
    return False


HIST_ETH = deque(maxlen=1800)
HIST_SOL = deque(maxlen=1800)

def maj_dd(algo):
    if algo["gain"] < algo["max_dd"]:
        algo["max_dd"] = algo["gain"]

def check_algos_court_terme():
    try:
        now = time.time()
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        bid_sol, ask_sol, vbid_sol, vask_sol = lire_l2_hyperliquid("SOL")
        bid_eth, ask_eth, _, _ = lire_l2_hyperliquid("ETH")
        mid_sol = (bid_sol + ask_sol) / 2.0
        mid_eth = (bid_eth + ask_eth) / 2.0
        HIST_SOL.append((now, mid_sol))
        HIST_ETH.append((now, mid_eth))

        # --- ALGO 1 : OBI CARNET PRO (Sens normal filtré >= 6.0x + anti-spoof 0.6s) ---
        a1 = ALGOS_CT["1. OBI Carnet Pro (SOL)"]
        ratio_obi = vbid_sol / max(vask_sol, 1.0)
        inv_obi = vask_sol / max(vbid_sol, 1.0)
        a1["signal_live"] = f"Ratio B/A: {ratio_obi:.2f}x"

        if a1["pos"]:
            p = a1["pos"]
            pnl_pct = ((bid_sol - p["entree"]) / p["entree"]) if p["sens"] == "LONG" else ((p["entree"] - ask_sol) / p["entree"])
            if pnl_pct >= 0.0035 or pnl_pct <= -0.0014 or (now - p["t"]) >= 300:
                pnl_net = MISE_FIXE_TRADE * (pnl_pct - 2 * FRAIS_HL_TAKER)
                a1["gain"] += pnl_net
                maj_dd(a1)
                a1["wins" if pnl_net > 0 else "losses"] += 1
                a1["pos"] = None
                a1["cooldown"] = now + 45
                ajouter_log(f"[{now_s}] [1. OBI Pro] {'✅ TP' if pnl_net>0 else '🛑 SL'} ({pnl_net:+.2f}€) | Cumul: {a1['gain']:+.2f}€")
                sauvegarder_stats_github(log_ok=True)
        elif now >= a1["cooldown"] and (vbid_sol + vask_sol) >= 150000 and (ratio_obi >= 6.0 or inv_obi >= 6.0):
            sens = "LONG" if ratio_obi >= 6.0 else "SHORT"
            px_init = ask_sol if sens == "LONG" else bid_sol
            time.sleep(0.60)
            b2, a2, vb2, va2 = lire_l2_hyperliquid("SOL")
            px_exec = a2 if sens == "LONG" else b2
            gliss = abs(px_exec - px_init) / px_init
            mur_tient = (vb2 / max(va2, 1.0)) >= 4.5 if sens == "LONG" else (va2 / max(vb2, 1.0)) >= 4.5
            if gliss <= 0.0003 and mur_tient:
                a1["pos"] = {"sens": sens, "entree": px_exec, "t": time.time()}
                ajouter_log(f"[{now_s}] [1. OBI Pro] ⚡ ENTRÉE {sens} @ {px_exec:.2f}$ (Mur {max(ratio_obi, inv_obi):.1f}x)")
            else:
                a1["annules"] += 1
                a1["cooldown"] = now + 20


        # --- ALGO 2 : SPIKE REVERSAL (Choc >= 1.10% en 60s + début de rebond) ---
        a2_algo = ALGOS_CT["2. Spike Reversal (ETH/SOL)"]
        px_60_sol = [px for ts, px in HIST_SOL if now - ts <= 62]
        px_60_eth = [px for ts, px in HIST_ETH if now - ts <= 62]
        var_sol = (mid_sol - px_60_sol[0]) / px_60_sol[0] if px_60_sol else 0.0
        var_eth = (mid_eth - px_60_eth[0]) / px_60_eth[0] if px_60_eth else 0.0
        a2_algo["signal_live"] = f"60s: ETH {var_eth*100:+.2f}% | SOL {var_sol*100:+.2f}%"

        if a2_algo["pos"]:
            p = a2_algo["pos"]
            b_cur, a_cur = (bid_sol, ask_sol) if p["coin"] == "SOL" else (bid_eth, ask_eth)
            pnl_pct = ((b_cur - p["entree"]) / p["entree"]) if p["sens"] == "LONG" else ((p["entree"] - a_cur) / p["entree"])
            if pnl_pct >= 0.0040 or pnl_pct <= -0.0022 or (now - p["t"]) >= 600:
                pnl_net = MISE_FIXE_TRADE * (pnl_pct - 2 * FRAIS_HL_TAKER)
                a2_algo["gain"] += pnl_net
                maj_dd(a2_algo)
                if pnl_net > 0:
                    a2_algo["wins"] += 1
                else:
                    a2_algo["losses"] += 1
                a2_algo["pos"] = None
                a2_algo["cooldown"] = now + 45
                ajouter_log(f"[{now_s}] [2. Spike {p['coin']}] {'✅ TP' if pnl_net>0 else '🛑 SL'} ({pnl_net:+.2f}€) | Cumul: {a2_algo['gain']:+.2f}€")
                sauvegarder_stats_github(log_ok=True)
        elif now >= a2_algo["cooldown"]:
            # Confirmation : chute >= 1.10% ET rebond d'au moins +0.12% depuis le creux
            min_sol = min(px_60_sol) if px_60_sol else mid_sol
            max_sol = max(px_60_sol) if px_60_sol else mid_sol
            rebond_sol = (mid_sol - min_sol) / min_sol
            recul_sol = (max_sol - mid_sol) / max_sol
            if var_sol <= -0.0110 and rebond_sol >= 0.0012:
                a2_algo["pos"] = {"coin": "SOL", "sens": "LONG", "entree": ask_sol, "t": now}
                ajouter_log(f"[{now_s}] [2. Spike SOL] ⚡ REBOND LONG confirmé @ {ask_sol:.2f}$")
            elif var_sol >= 0.0110 and recul_sol >= 0.0012:
                a2_algo["pos"] = {"coin": "SOL", "sens": "SHORT", "entree": bid_sol, "t": now}
                ajouter_log(f"[{now_s}] [2. Spike SOL] ⚡ REFLUX SHORT confirmé @ {bid_sol:.2f}$")

        # --- ALGO 3 : PAIRS TRADING SOL / ETH (Écart >= 1.10% sur 30 min) ---
        a3 = ALGOS_CT["3. Pairs Trading (SOL/ETH)"]
        ref_sol_30 = HIST_SOL[0][1]
        ref_eth_30 = HIST_ETH[0][1]
        diff_pair = ((mid_sol - ref_sol_30) / ref_sol_30) - ((mid_eth - ref_eth_30) / ref_eth_30)
        a3["signal_live"] = f"Écart 30m: {diff_pair*100:+.2f}%"

        if a3["pos"]:
            p = a3["pos"]
            if p["sens"] == "LONG_SOL":
                pnl_pct = ((bid_sol - p["e_sol"]) / p["e_sol"]) + ((p["e_eth"] - ask_eth) / p["e_eth"])
            else:
                pnl_pct = ((p["e_sol"] - ask_sol) / p["e_sol"]) + ((bid_eth - p["e_eth"]) / p["e_eth"])
            if pnl_pct >= 0.0045 or pnl_pct <= -0.0025 or (now - p["t"]) >= 3600:
                pnl_net = (MISE_FIXE_TRADE / 2.0) * (pnl_pct - 4 * FRAIS_HL_TAKER)
                a3["gain"] += pnl_net
                maj_dd(a3)
                if pnl_net > 0:
                    a3["wins"] += 1
                else:
                    a3["losses"] += 1
                a3["pos"] = None
                a3["cooldown"] = now + 60
                ajouter_log(f"[{now_s}] [3. Pairs SOL/ETH] {'✅ TP' if pnl_net>0 else '🛑 SL'} ({pnl_net:+.2f}€) | Cumul: {a3['gain']:+.2f}€")
                sauvegarder_stats_github(log_ok=True)
        elif now >= a3["cooldown"] and len(HIST_SOL) >= 240 and abs(diff_pair) >= 0.0110:
            sens = "LONG_SOL" if diff_pair < 0 else "SHORT_SOL"
            time.sleep(0.25)
            bs2, as2, _, _ = lire_l2_hyperliquid("SOL")
            be2, ae2, _, _ = lire_l2_hyperliquid("ETH")
            a3["pos"] = {
                "sens": sens,
                "e_sol": as2 if sens == "LONG_SOL" else bs2,
                "e_eth": be2 if sens == "LONG_SOL" else ae2,
                "t": time.time()
            }
            ajouter_log(f"[{now_s}] [3. Pairs SOL/ETH] ⚡ ENTRÉE {sens} (Écart {diff_pair*100:+.2f}%)")
    except Exception:
        pass

                


def check_dex_dex(b):
    cfg = b["cfg"]
    try:
        bid_eth, ask_eth = lire_carnet_okx("ETH-USDC")
        p_weth = (bid_eth + ask_eth) / 2.0
        b["prix_actuel"] = p_weth
        if verifier_rebalance(b, p_weth) or time.time() < b["pause_jusqua"]:
            return

        weth_in_wei = int((MISE_FIXE_TRADE / p_weth) * 1e18)
        wst_via_uni = quote_uni_base(WETH_BASE, WSTETH_BASE, weth_in_wei, cfg["uni_fee"])
        wst_via_aero = quote_aero_base(WETH_BASE, WSTETH_BASE, weth_in_wei, cfg["aero_ts"])
        b["ratio_wst"] = (weth_in_wei / max(wst_via_uni, 1))

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        action = None
        tx_id = "-"

        weth_ret_a = quote_uni_base(WSTETH_BASE, WETH_BASE, wst_via_aero, cfg["uni_fee"])
        spread_a = (weth_ret_a - weth_in_wei) / weth_in_wei
        sp_a_pct = spread_a * 100.0
        if sp_a_pct > b["max_a"]:
            b["max_a"] = sp_a_pct
        if sp_a_pct > 0:
            b["sum_pos"] += sp_a_pct
            b["cnt_pos"] += 1

        if spread_a > cfg["s_base"]:
            b["pause_jusqua"] = time.time() + COOLDOWN_SECONDES
            time.sleep(cfg["latence"])
            wst_2 = quote_aero_base(WETH_BASE, WSTETH_BASE, weth_in_wei, cfg["aero_ts"])
            weth_ret_2 = quote_uni_base(WSTETH_BASE, WETH_BASE, wst_2, cfg["uni_fee"])
            profit_eur = ((weth_ret_2 - weth_in_wei) / 1e18) * p_weth - cfg["gas"]
            if profit_eur > 0:
                tx_id = executer_tx_sepolia()
                b["dex_usdc"] -= (MISE_FIXE_TRADE + cfg["gas"])
                b["dex_token"] += (wst_2 / 1e18)
                b["okx_token"] -= (wst_2 / 1e18)
                b["okx_usdc"] += (weth_ret_2 / 1e18) * p_weth
                b["trades_ok"] += 1
                b["gain_arbitrage_pur"] += profit_eur
                b["gain_depuis_rebalance"] += profit_eur
                action = f"✅ GAGNÉ AERO→UNI (+{profit_eur:.2f} € | +{sp_a_pct:.3f}%)"
            else:
                b["annules_quoter"] += 1
                b["dex_usdc"] -= cfg["fail_gas"]
                b["gain_arbitrage_pur"] -= cfg["fail_gas"]
                action = f"🛡️ ANNULÉ MEV Base (-{cfg['fail_gas']:.3f} € gas)"

        weth_ret_v = quote_aero_base(WSTETH_BASE, WETH_BASE, wst_via_uni, cfg["aero_ts"])
        spread_v = (weth_ret_v - weth_in_wei) / weth_in_wei
        sp_v_pct = spread_v * 100.0
        if sp_v_pct > b["max_v"]:
            b["max_v"] = sp_v_pct
        if sp_v_pct > 0:
            b["sum_pos"] += sp_v_pct
            b["cnt_pos"] += 1

        if not action and spread_v > cfg["s_base"]:
            b["pause_jusqua"] = time.time() + COOLDOWN_SECONDES
            time.sleep(cfg["latence"])
            wst_2 = quote_uni_base(WETH_BASE, WSTETH_BASE, weth_in_wei, cfg["uni_fee"])
            weth_ret_2 = quote_aero_base(WSTETH_BASE, WETH_BASE, wst_2, cfg["aero_ts"])
            profit_eur = ((weth_ret_2 - weth_in_wei) / 1e18) * p_weth - cfg["gas"]
            if profit_eur > 0:
                tx_id = executer_tx_sepolia()
                b["okx_usdc"] -= MISE_FIXE_TRADE
                b["okx_token"] += (wst_2 / 1e18)
                b["dex_token"] -= (wst_2 / 1e18)
                b["dex_usdc"] += ((weth_ret_2 / 1e18) * p_weth - cfg["gas"])
                b["trades_ok"] += 1
                b["gain_arbitrage_pur"] += profit_eur
                b["gain_depuis_rebalance"] += profit_eur
                action = f"✅ GAGNÉ UNI→AERO (+{profit_eur:.2f} € | +{sp_v_pct:.3f}%)"
            else:
                b["annules_quoter"] += 1
                b["dex_usdc"] -= cfg["fail_gas"]
                b["gain_arbitrage_pur"] -= cfg["fail_gas"]
                action = f"🛡️ ANNULÉ MEV Base (-{cfg['fail_gas']:.3f} € gas)"

        if action:
            ajouter_log(f"[{now_str}] [{cfg['nom']}] {action} | Mise:{MISE_FIXE_TRADE:.0f}€ | TX:{tx_id} | Cumul: {b['gain_arbitrage_pur']:+.2f} €")
            sauvegarder_stats_github(log_ok=True)
    except Exception:
        pass


def check_actif(b):
    cfg = b["cfg"]
    if cfg["mode"] == "DEX_DEX":
        check_dex_dex(b)
        return
    try:
        bid_okx, ask_okx = lire_carnet_okx(cfg["inst"])
        p_mid = (bid_okx + ask_okx) / 2.0
        b["prix_actuel"] = p_mid
        if verifier_rebalance(b, p_mid) or time.time() < b["pause_jusqua"]:
            return

        can_a = (b["dex_usdc"] >= MISE_FIXE_TRADE + 1.0) and ((b["okx_token"] * bid_okx) >= MISE_FIXE_TRADE * 1.02)
        can_v = (b["okx_usdc"] >= MISE_FIXE_TRADE * 1.02) and ((b["dex_token"] * ask_okx) >= MISE_FIXE_TRADE * 1.02)

        ratio_dex = b["dex_token"] / (b["dex_token"] + b["okx_token"] + 1e-9)
        seuil_a = cfg["s_skew"] if ratio_dex < 0.35 else cfg["s_base"]
        seuil_v = cfg["s_skew"] if ratio_dex > 0.65 else cfg["s_base"]

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        action = None
        tx_id = "-"

        if can_a:
            qty_recue_dex = quote_achat_dex(cfg, MISE_FIXE_TRADE)
            p_achat_dex_net = MISE_FIXE_TRADE / qty_recue_dex
            spread_a = (bid_okx - p_achat_dex_net) / p_achat_dex_net
            sp_a_pct = spread_a * 100.0
            if sp_a_pct > 0:
                if sp_a_pct > b["max_a"]:
                    b["max_a"] = sp_a_pct
                b["sum_pos"] += sp_a_pct
                b["cnt_pos"] += 1

            if spread_a > seuil_a:
                b["pause_jusqua"] = time.time() + COOLDOWN_SECONDES
                time.sleep(cfg["latence"])
                bid_okx_2, _ = lire_carnet_okx(cfg["inst"])
                qty_recue_2 = quote_achat_dex(cfg, MISE_FIXE_TRADE)
                gain_okx = qty_recue_2 * bid_okx_2 * (1.0 - FRAIS_OKX_TAKER)
                profit_net = gain_okx - MISE_FIXE_TRADE - cfg["gas"]
                if profit_net > 0:
                    tx_id = executer_tx_sepolia()
                    b["dex_usdc"] -= (MISE_FIXE_TRADE + cfg["gas"])
                    b["dex_token"] += qty_recue_2
                    b["okx_token"] -= qty_recue_2
                    b["okx_usdc"] += gain_okx
                    b["trades_ok"] += 1
                    b["gain_arbitrage_pur"] += profit_net
                    b["gain_depuis_rebalance"] += profit_net
                    action = f"✅ GAGNÉ ACHAT (+{profit_net:.2f} € | +{sp_a_pct:.2f}%)"
                else:
                    b["annules_quoter"] += 1
                    if cfg["fail_gas"] > 0:
                        b["dex_usdc"] -= cfg["fail_gas"]
                        b["gain_arbitrage_pur"] -= cfg["fail_gas"]
                    action = f"🛡️ ANNULÉ {cfg['reseau']} (-{cfg['fail_gas']:.3f} € gas)"

        if not action and can_v:
            qty_est_v = MISE_FIXE_TRADE / ask_okx
            usdc_recu_dex = quote_vente_dex(cfg, qty_est_v)
            p_vente_dex_net = usdc_recu_dex / qty_est_v
            spread_v = (p_vente_dex_net - ask_okx) / ask_okx
            sp_v_pct = spread_v * 100.0
            if sp_v_pct > 0:
                if sp_v_pct > b["max_v"]:
                    b["max_v"] = sp_v_pct
                b["sum_pos"] += sp_v_pct
                b["cnt_pos"] += 1

            if spread_v > seuil_v:
                b["pause_jusqua"] = time.time() + COOLDOWN_SECONDES
                time.sleep(cfg["latence"])
                _, ask_okx_2 = lire_carnet_okx(cfg["inst"])
                qty_okx_2 = MISE_FIXE_TRADE / ask_okx_2
                usdc_recu_2 = quote_vente_dex(cfg, qty_okx_2)
                cout_okx = MISE_FIXE_TRADE * (1.0 + FRAIS_OKX_TAKER)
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
                    action = f"✅ GAGNÉ VENTE (+{profit_net:.2f} € | +{sp_v_pct:.2f}%)"
                else:
                    b["annules_quoter"] += 1
                    if cfg["fail_gas"] > 0:
                        b["dex_usdc"] -= cfg["fail_gas"]
                        b["gain_arbitrage_pur"] -= cfg["fail_gas"]
                    action = f"🛡️ ANNULÉ {cfg['reseau']} (-{cfg['fail_gas']:.3f} € gas)"

        if action:
            if cfg["nom"] == "ETH-USDC":
                ETAT_WEB["gain"] = b["gain_arbitrage_pur"]
                ETAT_WEB["trades"] = b["trades_ok"]
                ETAT_WEB["annules"] = b["annules_quoter"]
            ajouter_log(f"[{now_str}] [{cfg['nom']}] {action} | Mise:{MISE_FIXE_TRADE:.0f}€ | TX:{tx_id} | Cumul: {b['gain_arbitrage_pur']:+.2f} €")
            sauvegarder_stats_github(log_ok=True)
    except Exception:
        pass

ALGOS_CT["4. OI+Funding Squeeze"] = {
    "desc": "Piège levier OI + Funding HL • TP +0.85% / SL -0.40%",
    "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0,
    "pos": None, "cooldown": 0.0, "signal_live": "Scan OI/Funding..."
}
ALGOS_CT["5. CVD Absorption"] = {
    "desc": "Flux trades exécutés vs prix • TP +0.60% / SL -0.30%",
    "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0,
    "pos": None, "cooldown": 0.0, "signal_live": "Scan CVD réel..."
}

HIST_OI_SOL = deque(maxlen=120)
LAST_TID_SOL = 0

def check_algos_nextgen():
    global LAST_TID_SOL
    try:
        now = time.time()
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        bid_sol, ask_sol, _, _ = lire_l2_hyperliquid("SOL")
        mid_sol = (bid_sol + ask_sol) / 2.0

        # --- ALGO 4 : OPEN INTEREST + FUNDING SQUEEZE (Hyperliquid metaAndAssetCtxs) ---
        a4 = ALGOS_CT["4. OI+Funding Squeeze"]
        r_meta = requests.post(f"https://{HL_HOST}/info", json={"type": "metaAndAssetCtxs"}, timeout=3).json()
        universe = r_meta[0]["universe"]
        ctxs = r_meta[1]
        idx_sol = next(i for i, u in enumerate(universe) if u["name"] == "SOL")
        oi_sol = float(ctxs[idx_sol]["openInterest"])
        funding_sol = float(ctxs[idx_sol]["funding"])
        HIST_OI_SOL.append((now, oi_sol, mid_sol))

        ref_oi = HIST_OI_SOL[0][1]
        ref_px = HIST_OI_SOL[0][2]
        var_oi = (oi_sol - ref_oi) / max(ref_oi, 1.0)
        var_px = (mid_sol - ref_px) / ref_px
        a4["signal_live"] = f"OI {var_oi*100:+.2f}% | Fund {funding_sol*100:+.4f}%"

        if a4["pos"]:
            p = a4["pos"]
            pnl_pct = ((bid_sol - p["entree"]) / p["entree"]) if p["sens"] == "LONG" else ((p["entree"] - ask_sol) / p["entree"])
            if pnl_pct >= 0.0085 or pnl_pct <= -0.0040 or (now - p["t"]) >= 1800:
                pnl_net = MISE_FIXE_TRADE * (pnl_pct - 2 * FRAIS_HL_TAKER)
                a4["gain"] += pnl_net
                maj_dd(a4)
                a4["wins" if pnl_net > 0 else "losses"] += 1
                a4["pos"] = None
                a4["cooldown"] = now + 60
                ajouter_log(f"[{now_s}] [4. OI Squeeze] {'✅ TP' if pnl_net>0 else '🛑 SL'} ({pnl_net:+.2f}€) | Cumul: {a4['gain']:+.2f}€")
                sauvegarder_stats_github(log_ok=True)
        elif now >= a4["cooldown"] and len(HIST_OI_SOL) >= 30:
            # Short Squeeze : OI grimpe (> +0.35%), prix baisse (< -0.25%) et Funding négatif
            if var_oi >= 0.0035 and var_px <= -0.0025 and funding_sol < -0.00005:
                a4["pos"] = {"sens": "LONG", "entree": ask_sol, "t": now}
                ajouter_log(f"[{now_s}] [4. OI Squeeze] ⚡ SHORT SQUEEZE LONG @ {ask_sol:.2f}$ (OI {var_oi*100:+.2f}%)")
            # Long Squeeze : OI grimpe (> +0.35%), prix monte (> +0.25%) et Funding très positif
            elif var_oi >= 0.0035 and var_px >= 0.0025 and funding_sol > 0.00025:
                a4["pos"] = {"sens": "SHORT", "entree": bid_sol, "t": now}
                ajouter_log(f"[{now_s}] [4. OI Squeeze] ⚡ LONG SQUEEZE SHORT @ {bid_sol:.2f}$ (OI {var_oi*100:+.2f}%)")

        # --- ALGO 5 : CVD ABSORPTION (Ordres réellement exécutés sur Hyperliquid) ---
        a5 = ALGOS_CT["5. CVD Absorption"]
        r_tr = requests.post(f"https://{HL_HOST}/info", json={"type": "recentTrades", "coin": "SOL"}, timeout=3).json()
        delta_usd = 0.0
        for t in r_tr:
            tid = int(t.get("tid", 0))
            if tid > LAST_TID_SOL:
                vol = float(t["px"]) * float(t["sz"])
                delta_usd += vol if t["side"] == "B" else -vol
        if r_tr:
            LAST_TID_SOL = max(int(t.get("tid", 0)) for t in r_tr)
        a5["signal_live"] = f"CVD flux: {delta_usd:+,.0f} $"

        if a5["pos"]:
            p = a5["pos"]
            pnl_pct = ((bid_sol - p["entree"]) / p["entree"]) if p["sens"] == "LONG" else ((p["entree"] - ask_sol) / p["entree"])
            if pnl_pct >= 0.0060 or pnl_pct <= -0.0030 or (now - p["t"]) >= 900:
                pnl_net = MISE_FIXE_TRADE * (pnl_pct - 2 * FRAIS_HL_TAKER)
                a5["gain"] += pnl_net
                maj_dd(a5)
                a5["wins" if pnl_net > 0 else "losses"] += 1
                a5["pos"] = None
                a5["cooldown"] = now + 45
                ajouter_log(f"[{now_s}] [5. CVD Absorb] {'✅ TP' if pnl_net>0 else '🛑 SL'} ({pnl_net:+.2f}€) | Cumul: {a5['gain']:+.2f}€")
                sauvegarder_stats_github(log_ok=True)
        elif now >= a5["cooldown"] and abs(delta_usd) >= 250000:
            # Absorption : gros flux vendeur (>250k$) mais prix ne chute pas (< -0.05%) -> Achat
            if delta_usd <= -250000 and var_px >= -0.0005:
                a5["pos"] = {"sens": "LONG", "entree": ask_sol, "t": now}
                ajouter_log(f"[{now_s}] [5. CVD Absorb] ⚡ ABSORPTION ACHAT @ {ask_sol:.2f}$ (CVD {delta_usd:+,.0f}$)")
            elif delta_usd >= 250000 and var_px <= 0.0005:
                a5["pos"] = {"sens": "SHORT", "entree": bid_sol, "t": now}
                ajouter_log(f"[{now_s}] [5. CVD Absorb] ⚡ ABSORPTION VENTE @ {bid_sol:.2f}$ (CVD {delta_usd:+,.0f}$)")
    except Exception:
        pass

ALGOS_CT["6. Ichimoku 3 UT (SOL)"] = {
    "desc": "Alignement 1h/15m/5m + Chikou libre • TP +1.8% / SL Kijun",
    "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0,
    "pos": None, "cooldown": 0.0, "signal_live": "Init bougies 1h/15m/5m..."
}

LAST_ICHI_SCAN = 0.0

def calc_ichimoku(candles):
    highs = [float(c["h"]) for c in candles]
    lows = [float(c["l"]) for c in candles]
    closes = [float(c["c"]) for c in candles]
    tenkan = (max(highs[-9:]) + min(lows[-9:])) / 2.0
    kijun = (max(highs[-26:]) + min(lows[-26:])) / 2.0
    # Nuage actuel (projeté il y a 26 périodes)
    t_past = (max(highs[-35:-26]) + min(lows[-35:-26])) / 2.0
    k_past = (max(highs[-52:-26]) + min(lows[-52:-26])) / 2.0
    ssa = (t_past + k_past) / 2.0
    ssb = (max(highs[-78:-26]) + min(lows[-78:-26])) / 2.0
    kumo_top = max(ssa, ssb)
    kumo_bot = min(ssa, ssb)
    # Chikou Span (cours actuel comparé au prix et au nuage d'il y a 26 périodes)
    chikou = closes[-1]
    px_26 = closes[-26]
    high_26 = highs[-26]
    low_26 = lows[-26]
    chikou_bull = chikou > high_26 and chikou > kumo_top
    chikou_bear = chikou < low_26 and chikou < kumo_bot
    bull = closes[-1] > kumo_top and tenkan > kijun and chikou_bull
    bear = closes[-1] < kumo_bot and tenkan < kijun and chikou_bear
    return closes[-1], tenkan, kijun, kumo_top, kumo_bot, bull, bear

def fetch_candles_hl(coin, interval, nb=90):
    ms_map = {"5m": 300000, "15m": 900000, "1h": 3600000}
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - (nb * ms_map[interval])
    r = requests.post(f"https://{HL_HOST}/info", json={
        "type": "candleSnapshot",
        "req": {"coin": coin, "interval": interval, "startTime": start_ms, "endTime": end_ms}
    }, timeout=4).json()
    return r

def check_ichimoku_3ut():
    global LAST_ICHI_SCAN
    try:
        now = time.time()
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        a6 = ALGOS_CT["6. Ichimoku 3 UT (SOL)"]
        bid_sol, ask_sol, _, _ = lire_l2_hyperliquid("SOL")

        # Gestion de position ouverte en temps réel
        if a6["pos"]:
            p = a6["pos"]
            pnl_pct = ((bid_sol - p["entree"]) / p["entree"]) if p["sens"] == "LONG" else ((p["entree"] - ask_sol) / p["entree"])
            # Sortie sur TP (+1.80%), SL (-0.75% ou cassure Kijun), ou max 4h
            if pnl_pct >= 0.0180 or pnl_pct <= -0.0075 or (now - p["t"]) >= 14400:
                pnl_net = MISE_FIXE_TRADE * (pnl_pct - 2 * FRAIS_HL_TAKER)
                a6["gain"] += pnl_net
                maj_dd(a6)
                a6["wins" if pnl_net > 0 else "losses"] += 1
                a6["pos"] = None
                a6["cooldown"] = now + 300
                ajouter_log(f"[{now_s}] [6. Ichimoku 3UT] {'✅ TP' if pnl_net>0 else '🛑 SL'} ({pnl_net:+.2f}€) | Cumul: {a6['gain']:+.2f}€")
                sauvegarder_stats_github(log_ok=True)
                return

        # Scan des 3 unités de temps (1h -> 15m -> 5m) toutes les 30 secondes
        if now - LAST_ICHI_SCAN < 30:
            return
        LAST_ICHI_SCAN = now

        c_1h = fetch_candles_hl("SOL", "1h", 90)
        c_15m = fetch_candles_hl("SOL", "15m", 90)
        c_5m = fetch_candles_hl("SOL", "5m", 90)
        if len(c_1h) < 80 or len(c_15m) < 80 or len(c_5m) < 80:
            return

        _, _, _, _, _, bull_1h, bear_1h = calc_ichimoku(c_1h)
        _, _, _, _, _, bull_15m, bear_15m = calc_ichimoku(c_15m)
        px_5m, tk_5m, kj_5m, _, _, bull_5m, bear_5m = calc_ichimoku(c_5m)

        e1 = "🟢" if bull_1h else ("🔴" if bear_1h else "⚪")
        e15 = "🟢" if bull_15m else ("🔴" if bear_15m else "⚪")
        e5 = "🟢" if bull_5m else ("🔴" if bear_5m else "⚪")
        a6["signal_live"] = f"1h:{e1} 15m:{e15} 5m:{e5}"

        if not a6["pos"] and now >= a6["cooldown"]:
            # Alignement parfait 3 UT + prix proche de la Kijun 5m (pas en retard)
            if bull_1h and bull_15m and bull_5m and (px_5m - kj_5m) / kj_5m <= 0.005:
                a6["pos"] = {"sens": "LONG", "entree": ask_sol, "t": now}
                ajouter_log(f"[{now_s}] [6. Ichimoku 3UT] ⚡ ALIGNEMENT HAUSSIER 1h/15m/5m @ {ask_sol:.2f}$")
            elif bear_1h and bear_15m and bear_5m and (kj_5m - px_5m) / kj_5m <= 0.005:
                a6["pos"] = {"sens": "SHORT", "entree": bid_sol, "t": now}
                ajouter_log(f"[{now_s}] [6. Ichimoku 3UT] ⚡ ALIGNEMENT BAISSIER 1h/15m/5m @ {bid_sol:.2f}$")
    except Exception:
        pass



ajouter_log(f"=== DÉMARRAGE LABO 6 STRATÉGIES ({RPC_MODE}) ===")
end_time = time.time() + (DUREE_MINUTES * 60)
last_live = 0.0

while time.time() < end_time:
    jour_now = datetime.now().strftime("%Y-%m-%d")
    if jour_now != ETAT_WEB["jour_courant"]:
        ETAT_WEB["jour_courant"] = jour_now
        for b in BOTS.values():
            b["max_a"] = -9.9 if b["cfg"]["mode"] == "DEX_DEX" else 0.0
            b["max_v"] = -9.9 if b["cfg"]["mode"] == "DEX_DEX" else 0.0
            b["sum_pos"] = 0.0
            b["cnt_pos"] = 0

    for b in BOTS.values():
        check_actif(b)
        time.sleep(0.10)

    check_algos_court_terme()
    check_algos_nextgen()
    check_ichimoku_3ut()
    time.sleep(0.20)
    


    if time.time() - last_live >= 900:
        now_l = datetime.now().strftime("%H:%M:%S")
        r_arb = " | ".join(f"{k}:{v['gain_arbitrage_pur']:+.2f}€" for k, v in BOTS.items())
        r_ct = " | ".join(f"{k.split('.')[0]}:{v['gain']:+.2f}€" for k, v in ALGOS_CT.items())
        ajouter_log(f"[{now_l}] SCAN 15M -> {r_arb} || CT: {r_ct}")
        sauvegarder_stats_github(log_ok=False)
        last_live = time.time()


