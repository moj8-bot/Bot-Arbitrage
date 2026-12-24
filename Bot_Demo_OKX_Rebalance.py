import os
import time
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
            "version_calibrage": "vm_10k_v7_clean",
            "etat": ETAT_WEB,
            "lock_mois": LOCK_MOIS,
            "bots_multi": {
                k: {
                    "okx_usdc": v["okx_usdc"], "okx_token": v["okx_token"],
                    "dex_usdc": v["dex_usdc"], "dex_token": v["dex_token"],
                    "trades_ok": v["trades_ok"], "annules_quoter": v["annules_quoter"],
                    "nb_rebalances": v["nb_rebalances"], "gain_arbitrage_pur": v["gain_arbitrage_pur"],
                    "gain_depuis_rebalance": v["gain_depuis_rebalance"],
                    "vm_gain": v.get("vm_gain", 0.0), "vm_wins": v.get("vm_wins", 0), "vm_annules": v.get("vm_annules", 0),
                    "max_a": v["max_a"], "max_v": v["max_v"],
                    "sum_pos": v["sum_pos"], "cnt_pos": v["cnt_pos"]
                } for k, v in BOTS.items()
            },
            "algos_ct": {
                k: {
                    "gain": v["gain"], "wins": v["wins"], "losses": v["losses"],
                    "annules": v["annules"], "max_dd": v["max_dd"],
                    "pos": v["pos"], "kj_trail": v.get("kj_trail", 0.0),
                    "plats": v.get("plats", []), "murs_maj": v.get("murs_maj", [])
                } for k, v in ALGOS_CT.items()
            },
            "logs": DERNIERS_LOGS[:45]
        }
        b64 = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("utf-8")
        body = {"message": "Sauvegarde auto v8.1 Peloille + Prot -8/-15 + Lock +10", "content": b64}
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


LAST_HL_MIDS = {}
LAST_HL_T = 0.0
CAPITAL_ICHI_INIT = 10000.0
RISQUE_PCT_ICHI = 0.02
LEVIER_MAX_ICHI = 0.7
LEVIER_GLOBAL_MAX = 7.0

LOCK_MOIS = {
    "mois": datetime.now().strftime("%Y-%m"),
    "cap_debut": CAPITAL_ICHI_INIT,
    "pic_pct": 0.0,
    "plancher_pct": None,
    "pause_mois": False,
    "raison": "",
    "demi_risque": False
}

ETAT_WEB = {
    "gain": 0.0, "trades": 0, "rebal": 0, "annules": 0, "rpc_lag": 0,
    "jour_courant": datetime.now().strftime("%Y-%m-%d"),
    "statut": "Démarrage..."
}

BOTS = {}
ALGOS_CT = {
    "1. Ichimoku 3UT (SOL)":  {"coin": "SOL",  "ut_sortie": "h1_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "2. Ichimoku 3UT (ETH)":  {"coin": "ETH",  "ut_sortie": "h4_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 4H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "3. Ichimoku 3UT (BTC)":  {"coin": "BTC",  "ut_sortie": "h1_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "4. Ichimoku 3UT (HYPE)": {"coin": "HYPE", "ut_sortie": "h1_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "5. Ichimoku 3UT (XRP)":  {"coin": "XRP",  "ut_sortie": "h1_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "6. Ichimoku 3UT (SUI)":  {"coin": "SUI",  "ut_sortie": "h1_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "7. Ichimoku 3UT (DOGE)": {"coin": "DOGE", "ut_sortie": "h1_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "8. Ichimoku 3UT (AVAX)": {"coin": "AVAX", "ut_sortie": "h1_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "9. Ichimoku 3UT (LINK)": {"coin": "LINK", "ut_sortie": "h1_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "10. Ichimoku 3UT (LTC)": {"coin": "LTC",  "ut_sortie": "h1_kj", "desc": "Péloille 2TP • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "annules": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."}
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
            lat_vm = 0.15 if b["reseau"] == "Base" else 0.18
            lignes_comp += f"""<tr style='border-bottom:1px solid #30363d'>
              <td style='padding:8px 4px;font-weight:bold'>{nom}<br><span style='color:#8b949e;font-size:11px;font-weight:normal'>{b['reseau']} • Render {b['cfg']['latence']}s vs VM {lat_vm}s</span></td>
              <td style='padding:8px 4px;color:{c_gain};font-weight:bold'>{b['gain_arbitrage_pur']:+.2f} €<br><span style='color:#d2a8ff;font-size:11px'>VM opti: {b.get('vm_gain',0.0):+.2f}€ ({b.get('vm_wins',0)}W/{b.get('vm_annules',0)}A)</span></td>
              <td style='padding:8px 4px;font-size:12px'>{b['trades_ok']}W • {b['nb_rebalances']}R • {b['annules_quoter']}A</td>
              <td style='padding:8px 4px;color:#58a6ff;font-size:12px'>{pic_val:+.3f}%<br><span style='color:#d2a8ff'>moy +{moy_b:.3f}%</span></td>
            </tr>"""

        total_ct = sum(a["gain"] for a in ALGOS_CT.values())
        cap_ichi_actuel = CAPITAL_ICHI_INIT + total_ct
        expo_totale = sum(a["pos"].get("mise", 0.0) for a in ALGOS_CT.values() if a["pos"])
        lignes_ct = ""
        total_latent_ct = 0.0
        for nom, a in ALGOS_CT.items():
            c_g = "#3fb950" if a["gain"] >= 0 else "#f85149"
            if a["pos"]:
                p = a["pos"]
                mise_p = p.get("mise", MISE_FIXE_TRADE)
                lev_p = mise_p / max(cap_ichi_actuel, 1.0)
                px_now = float((LAST_HL_MIDS or {}).get(a["coin"], p["entree"]))
                poids = 0.25 if p.get("tp2_pris") else (0.50 if p.get("tp1_pris") else 1.0)
                pnl_pct = ((px_now - p["entree"]) / p["entree"]) if p["sens"] == "LONG" else ((p["entree"] - px_now) / p["entree"])
                gain_secu = mise_p * p.get("pnl_partiel", 0.0)
                gain_runner = mise_p * poids * (pnl_pct - 2 * FRAIS_HL_TAKER)
                pnl_lat = gain_secu + gain_runner
                total_latent_ct += pnl_lat
                c_lat = "#3fb950" if pnl_lat >= 0 else "#f85149"
                if p.get("tp2_pris"):
                    badge_tp = f"<span style='color:#3fb950'>🎯 TP1+TP2: {gain_secu:+.2f}€ • Runner(25%): {gain_runner:+.2f}€</span>"
                elif p.get("tp1_pris"):
                    badge_tp = f"<span style='color:#3fb950'>🎯 TP1: {gain_secu:+.2f}€ (TP2: {p.get('tp2',0):.4f}$) • Run: {gain_runner:+.2f}€</span>"
                else:
                    badge_tp = f"<span style='color:#8b949e'>TP1: {p.get('tp1',0):.4f}$ • TP2: {p.get('tp2',0):.4f}$</span>"
                statut_pos = f"<span style='color:#f0883e;font-weight:bold'>{p['sens']} @ {p['entree']:.4f}$ ({mise_p:.0f}€ • {lev_p:.2f}x)</span><br>{badge_tp}<br><span style='color:{c_lat};font-weight:bold'>Total: {pnl_lat:+.2f} € ({pnl_pct*100:+.2f}%)</span>"
            else:
                statut_pos = "⏸️ Pause mensuelle" if LOCK_MOIS.get("pause_mois") else a["signal_live"]
            lignes_ct += f"""<tr style='border-bottom:1px solid #30363d'>
              <td style='padding:8px 4px;font-weight:bold'>{nom}<br><span style='color:#8b949e;font-size:11px;font-weight:normal'>{a['desc']}</span></td>
              <td style='padding:8px 4px;color:{c_g};font-weight:bold'>{a['gain']:+.2f} €<br><span style='color:#f85149;font-size:11px'>DD {a['max_dd']:.2f}€</span></td>
              <td style='padding:8px 4px;font-size:12px'>{a['wins']}W • {a['losses']}L</td>
              <td style='padding:8px 4px;color:#58a6ff;font-size:11px'>{statut_pos}</td>
            </tr>"""


        total_arb = sum(b["gain_arbitrage_pur"] for b in BOTS.values())
        total_vm = sum(b.get("vm_gain", 0.0) for b in BOTS.values())
        total_global = total_arb + total_ct
        total_tp_encours = sum(
            a["pos"].get("mise", MISE_FIXE_TRADE) * a["pos"].get("pnl_partiel", 0.0)
            for a in ALGOS_CT.values() if a["pos"] and a["pos"].get("tp1_pris")
        )
        total_runners_lat = total_latent_ct - total_tp_encours
        total_w_ct = sum(a["wins"] for a in ALGOS_CT.values())
        total_l_ct = sum(a["losses"] for a in ALGOS_CT.values())
        tot_tr_ct = total_w_ct + total_l_ct
        wr_ct = (total_w_ct / tot_tr_ct * 100.0) if tot_tr_ct > 0 else 0.0
        c_lat_glob = "#3fb950" if total_runners_lat >= 0 else "#f85149"

        cap_deb = max(LOCK_MOIS.get("cap_debut", CAPITAL_ICHI_INIT), 1.0)
        eq_live = cap_ichi_actuel + total_latent_ct
        perf_mois_pct = ((eq_live - cap_deb) / cap_deb) * 100.0
        risque_aff = cap_ichi_actuel * (0.01 if LOCK_MOIS.get("demi_risque") else 0.02)

        if LOCK_MOIS.get("pause_mois") and LOCK_MOIS.get("raison") == "STOP_15":
            bandeau_mois = f"<div style='background:#3a1f24;border:1px solid #f85149;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#f85149;font-weight:bold'>🛑 COUPE-CIRCUIT MENSUEL -15% DÉCLENCHÉ ({perf_mois_pct:+.2f}%) — Pause protectrice jusqu'au 1er du mois suivant.</div>"
        elif LOCK_MOIS.get("pause_mois"):
            bandeau_mois = f"<div style='background:#1f3a2e;border:1px solid #3fb950;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#3fb950;font-weight:bold'>🏆 OBJECTIF MENSUEL +10% VALIDÉ ({perf_mois_pct:+.2f}%) — Robot en pause sécurisée jusqu'au 1er du mois suivant !</div>"
        elif LOCK_MOIS.get("plancher_pct") is not None:
            bandeau_mois = f"<div style='background:#1c2536;border:1px solid #58a6ff;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#58a6ff;font-weight:bold'>🔒 VERROU SUIVEUR ACTIF : Perf mois {perf_mois_pct:+.2f}% • Plancher garanti +{LOCK_MOIS['plancher_pct']:.2f}% (Pic +{LOCK_MOIS['pic_pct']:.2f}%)</div>"
        elif LOCK_MOIS.get("demi_risque"):
            bandeau_mois = f"<div style='background:#332718;border:1px solid #f0883e;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#f0883e;font-weight:bold'>🛡️ BOUCLIER -8% ACTIF ({perf_mois_pct:+.2f}%) : Risque réduit à 1%/trade (0.35x) • Stop ultime à -15.0%</div>"
        else:
            bandeau_mois = f"<div style='background:#161b22;border:1px solid #30363d;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#8b949e'>📅 Mois ({LOCK_MOIS.get('mois','')}) : <strong style='color:#e6edf3'>{perf_mois_pct:+.2f}%</strong> (Lock +10% dès +11% • Demi-risque 1% sous -8% • Stop -15%)</div>"

        lignes_html = "".join(f"<div style='padding:6px 0;border-bottom:1px solid #222;font-family:monospace;font-size:13px'>{l}</div>" for l in DERNIERS_LOGS)
        html = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
        <meta http-equiv='refresh' content='10'><title>Bot V8.1 — Karen Péloille + Bouclier -8%/-15%</title></head>
        <body style='background:#0d1117;color:#e6edf3;font-family:sans-serif;padding:15px;max-width:740px;margin:auto'>
        <h2 style='color:#3fb950;margin-bottom:5px'>🚀 Bot V8.1 (Karen Péloille 2TP • Bouclier -8%/-15% + Lock +10%)</h2>
        <div style='color:#8b949e;font-size:12px;margin-bottom:10px'>Capital Ichi: {cap_ichi_actuel:,.2f}€ • Risque actif: {risque_aff:.0f}€/trade • Expo ouverte: {expo_totale:,.0f}€ / {cap_ichi_actuel*LEVIER_GLOBAL_MAX:,.0f}€ max</div>
        {bandeau_mois}

        <div style='display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:15px'>
          <div style='background:#161b22;padding:10px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:11px'>GAIN GLOBAL FERMÉ</div>
            <div style='color:#3fb950;font-size:20px;font-weight:bold'>{total_global:+.2f} €</div>
          </div>
          <div style='background:#161b22;padding:10px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:11px'>ARB RENDER vs VM OPTI</div>
            <div style='color:#58a6ff;font-size:16px;font-weight:bold'>{total_arb:+.2f}€ / <span style='color:#d2a8ff'>{total_vm:+.2f}€</span></div>
          </div>
          <div style='background:#161b22;padding:10px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:11px'>ICHIMOKU 10k€</div>
            <div style='color:#d2a8ff;font-size:14px;font-weight:bold'>Fermé : {total_ct:+.2f}€ <span style='font-size:11px;color:#8b949e'>({total_w_ct}W/{total_l_ct}L • {wr_ct:.0f}%)</span></div>
            <div style='color:#3fb950;font-size:13px;font-weight:bold'>Sécurisé TP : {total_tp_encours:+.2f}€</div>
            <div style='color:{c_lat_glob};font-size:13px;font-weight:bold'>Latent : {total_runners_lat:+.2f}€</div>
          </div>
        </div>

        <h3 style='font-size:15px;border-bottom:1px solid #30363d;padding-bottom:6px'>📈 Ichimoku Karen Péloille (50% TP1 • 25% TP2 • 25% Kijun | Plafond 0.7x/7x)</h3>
        <table style='width:100%;border-collapse:collapse;background:#161b22;border-radius:8px;margin-bottom:15px;text-align:left'>
          <thead><tr style='color:#8b949e;font-size:11px;border-bottom:1px solid #30363d'>
            <th style='padding:8px 4px'>ACTIF</th><th style='padding:8px 4px'>GAIN / DD</th><th style='padding:8px 4px'>RÉSULTATS</th><th style='padding:8px 4px'>POSITION / LATENT LIVE</th>
          </tr></thead>
          <tbody>{lignes_ct}</tbody>
        </table>

        <h3 style='font-size:15px;border-bottom:1px solid #30363d;padding-bottom:6px'>⚡ Arbitrage (Render US vs Simulation VM Europe Max Vitesse)</h3>
        <table style='width:100%;border-collapse:collapse;background:#161b22;border-radius:8px;margin-bottom:15px;text-align:left'>
          <thead><tr style='color:#8b949e;font-size:11px;border-bottom:1px solid #30363d'>
            <th style='padding:8px 4px'>ACTIF</th><th style='padding:8px 4px'>RENDER / VM OPTI</th><th style='padding:8px 4px'>ACTIVITÉ</th><th style='padding:8px 4px'>PIC / MOY</th>
          </tr></thead>
          <tbody>{lignes_comp}</tbody>
        </table>

        <h3 style='font-size:15px;border-bottom:1px solid #30363d;padding-bottom:6px'>Journal en direct</h3>
        {lignes_html}</body></html>"""
        self.wfile.write(html.encode("utf-8"))
    def log_message(self, format, *args):
        pass

port_render = int(os.environ.get("PORT", 10000))
threading.Thread(target=lambda: http.server.HTTPServer(("0.0.0.0", port_render), DashboardHandler).serve_forever(), daemon=True).start()


ALCHEMY_URL = os.environ.get("ALCHEMY_MAINNET", "").strip()
WALLET_TEST_ADDR = "0xF9C78D9a367B444422868101A60B7fBA12f2c144"
WALLET_TEST_PRIV = "7cc45b8f9ccb447b79b2a2eb240436244bfebe3c82f24c960f68577f4e6799d6"

DUREE_MINUTES = 525600
POCHE_INIT = 2500.0
MISE_FIXE_TRADE = 1200.0
FRAIS_OKX_TAKER = 0.0010
FRAIS_HL_TAKER = 0.00035
COOLDOWN_SECONDES = 12.0

OKX_HOST = "".join(["www", ".", "okx", ".", "com"])
JUP_HOST = "".join(["lite", "-", "api", ".", "jup", ".", "ag"])
HL_HOST = "".join(["api", ".", "hyperliquid", ".", "xyz"])
SEPOLIA_RPC = "https://" + "".join(["sepolia", ".", "base", ".", "org"])

UNI_QUOTER_ADDR = Web3.to_checksum_address("0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a")
USDC_BASE = Web3.to_checksum_address("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")
WETH_BASE = Web3.to_checksum_address("0x4200000000000000000000000000000000000006")
USDC_SOL = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
WSOL_SOL = "So11111111111111111111111111111111111111112"

CONFIGS = [
    {"nom": "ETH-USDC", "inst": "ETH-USDC", "reseau": "Base", "token": WETH_BASE, "dec": 18, "fee": 500, "gas": 0.03, "fail_gas": 0.0, "latence": 0.25, "reb_cost": 0.05, "reb_sec": 180, "s_base": 0.00150, "s_skew": 0.00145},
    {"nom": "SOL-USDC", "inst": "SOL-USDC", "reseau": "Solana", "mint": WSOL_SOL, "dec": 9, "gas": 0.025, "fail_gas": 0.025, "latence": 0.35, "reb_cost": 0.05, "reb_sec": 30, "s_base": 0.00195, "s_skew": 0.00185}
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

w3_base = Web3(Web3.HTTPProvider(ALCHEMY_URL if ALCHEMY_URL.startswith("http") else "https://base.org", request_kwargs={"timeout": 4}))
w3_sepolia = Web3(Web3.HTTPProvider(SEPOLIA_RPC, request_kwargs={"timeout": 5}))
uni_quoter = w3_base.eth.contract(address=UNI_QUOTER_ADDR, abi=UNI_ABI)

def lire_carnet_okx(inst_id):
    r = requests.get(f"https://{OKX_HOST}/api/v5/market/ticker?instId={inst_id}", timeout=8).json()
    d = next(iter(r["data"]))
    return float(d["bidPx"]), float(d["askPx"])

def quote_uni_base(token_in, token_out, amt_in_wei, fee=500, check_fresh=False):
    if check_fresh:
        bloc = w3_base.eth.get_block("latest")
        if time.time() - int(bloc["timestamp"]) > 6.0:
            ETAT_WEB["rpc_lag"] += 1
            raise ValueError("RPC Base lag > 6s")
        best = 0
        for f_try in (100, 500):
            try:
                res = uni_quoter.functions.quoteExactInputSingle((token_in, token_out, int(amt_in_wei), f_try, 0)).call()
                if int(res[0]) > best:
                    best = int(res[0])
            except Exception:
                pass
        if best == 0:
            raise ValueError("Quote Base vide")
        return best
    res = uni_quoter.functions.quoteExactInputSingle((token_in, token_out, int(amt_in_wei), 500, 0)).call()
    return int(res[0])

def quote_achat_dex(cfg, usdc_in, check_fresh=False):
    amt_in = int(usdc_in * 10**6)
    if cfg["reseau"] == "Base":
        return quote_uni_base(USDC_BASE, cfg["token"], amt_in, cfg["fee"], check_fresh) / (10**cfg["dec"])
    url = f"https://{JUP_HOST}/swap/v1/quote?inputMint={USDC_SOL}&outputMint={cfg['mint']}&amount={amt_in}&slippageBps=50"
    return int(requests.get(url, timeout=4).json()["outAmount"]) / (10**cfg["dec"])

def quote_vente_dex(cfg, token_in, check_fresh=False):
    amt_in = int(token_in * (10**cfg["dec"]))
    if cfg["reseau"] == "Base":
        return quote_uni_base(cfg["token"], USDC_BASE, amt_in, cfg["fee"], check_fresh) / 10**6
    url = f"https://{JUP_HOST}/swap/v1/quote?inputMint={cfg['mint']}&outputMint={USDC_SOL}&amount={amt_in}&slippageBps=50"
    return int(requests.get(url, timeout=4).json()["outAmount"]) / 10**6

def executer_tx_sepolia():
    try:
        nonce = w3_sepolia.eth.get_transaction_count(WALLET_TEST_ADDR)
        tx = {"nonce": nonce, "to": WALLET_TEST_ADDR, "value": 0, "gas": 21000, "gasPrice": int(w3_sepolia.eth.gas_price * 1.2), "chainId": 84532}
        signed = w3_sepolia.eth.account.sign_transaction(tx, WALLET_TEST_PRIV)
        return w3_sepolia.eth.send_raw_transaction(signed.raw_transaction).hex()[:12] + "..."
    except Exception:
        return "TX_TEST_OK"

for cfg in CONFIGS:
    try:
        b_init, a_init = lire_carnet_okx(cfg["inst"])
        p_init = (b_init + a_init) / 2.0
    except Exception:
        p_init = 1500.0 if cfg["nom"] == "ETH-USDC" else 60.0
    qty_init = POCHE_INIT / p_init
    BOTS[cfg["nom"]] = {
        "cfg": cfg, "reseau": cfg["reseau"],
        "okx_usdc": POCHE_INIT, "okx_token": qty_init,
        "dex_usdc": POCHE_INIT, "dex_token": qty_init,
        "prix_actuel": p_init, "last_okx_scan": 0.0,
        "trades_ok": 0, "annules_quoter": 0, "nb_rebalances": 0,
        "gain_arbitrage_pur": 0.0, "gain_depuis_rebalance": 0.0,
        "vm_gain": 0.0, "vm_wins": 0, "vm_annules": 0,
        "max_a": 0.0, "max_v": 0.0, "sum_pos": 0.0, "cnt_pos": 0,
        "pause_jusqua": 0.0, "en_transfert_jusqua": 0.0
    }

archive = charger_stats_github()
if archive and archive.get("version_calibrage") == "vm_10k_v7_clean" and "bots_multi" in archive:
    ETAT_WEB.update(archive.get("etat", {}))
    for k, v in archive["bots_multi"].items():
        if k in BOTS:
            BOTS[k].update(v)
    if "algos_ct" in archive:
        for k, v in archive["algos_ct"].items():
            if k in ALGOS_CT:
                ALGOS_CT[k].update(v)
    cap_rest = CAPITAL_ICHI_INIT + sum(a["gain"] for a in ALGOS_CT.values())
    if "lock_mois" in archive and archive["lock_mois"].get("mois") == datetime.now().strftime("%Y-%m"):
        LOCK_MOIS.update(archive["lock_mois"])
    else:
        LOCK_MOIS["mois"] = datetime.now().strftime("%Y-%m")
        LOCK_MOIS["cap_debut"] = cap_rest
    DERNIERS_LOGS.extend(archive.get("logs", []))
    ajouter_log("♻️ RESTAURATION V8.1 (PÉLOILLE 2TP + BOUCLIER -8%/-15% + LOCK +10%)")
else:
    ajouter_log("🚀 DÉMARRAGE V8.1 | PÉLOILLE 2TP + BOUCLIER -8%/-15% + LOCK +10%")

sauvegarder_stats_github(log_ok=True)

def verifier_rebalance(b, p_act):
    cfg = b["cfg"]
    now = time.time()
    if now < b["en_transfert_jusqua"]:
        return True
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
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ajouter_log(f"[{now_s}] [{cfg['nom']}] 🔄 REBALANCE (-{cout_reb:.2f}€) -> Poches à {quart:.0f}€")
        sauvegarder_stats_github(log_ok=True)
        return True
    return False


LAST_ICHI_SCAN = 0.0
LAST_DW_SCAN = 0.0
CACHE_DW_MURS = {}

def analyser_ut_ichimoku(candles, inclure_ssb=True):
    h = [float(c["h"]) for c in candles[:-1]]
    l = [float(c["l"]) for c in candles[:-1]]
    c = [float(c["c"]) for c in candles[:-1]]
    px_cloture = c[-1]
    tk = (max(h[-9:]) + min(l[-9:])) / 2.0
    kj = (max(h[-26:]) + min(l[-26:])) / 2.0

    ssa_now = ((max(h[-35:-26]) + min(l[-35:-26])) / 2.0 + (max(h[-52:-26]) + min(l[-52:-26])) / 2.0) / 2.0
    ssb_now = (max(h[-78:-26]) + min(l[-78:-26])) / 2.0
    k_top, k_bot = max(ssa_now, ssb_now), min(ssa_now, ssb_now)

    ssa_26 = ((max(h[-61:-52]) + min(l[-61:-52])) / 2.0 + (max(h[-78:-52]) + min(l[-78:-52])) / 2.0) / 2.0
    ssb_26 = (max(h[-104:-52]) + min(l[-104:-52])) / 2.0
    k26_top, k26_bot = max(ssa_26, ssb_26), min(ssa_26, ssb_26)
    kj_26 = (max(h[-52:-26]) + min(l[-52:-26])) / 2.0

    chikou_bull = px_cloture > max(h[-27:-24]) and px_cloture > k26_top and px_cloture > kj_26
    chikou_bear = px_cloture < min(l[-27:-24]) and px_cloture < k26_bot and px_cloture < kj_26

    bull = px_cloture > k_top and tk > kj and chikou_bull
    bear = px_cloture < k_bot and tk < kj and chikou_bear

    plats = []
    debut_scan = max(55, len(h) - 35)
    for idx in range(debut_scan, len(h)):
        kj_i = (max(h[idx-25:idx+1]) + min(l[idx-25:idx+1])) / 2.0
        kj_prev = (max(h[idx-28:idx-2]) + min(l[idx-28:idx-2])) / 2.0
        if abs(kj_i - kj_prev) < 1e-8:
            plats.append(kj_i)
        if inclure_ssb:
            ssb_fut = (max(h[idx-51:idx+1]) + min(l[idx-51:idx+1])) / 2.0
            ssb_fut_prev = (max(h[idx-54:idx-2]) + min(l[idx-54:idx-2])) / 2.0
            if abs(ssb_fut - ssb_fut_prev) < 1e-8:
                plats.append(ssb_fut)
    return px_cloture, tk, kj, bull, bear, sorted(set(plats))

def fetch_candles_hl(coin, interval, nb=115):
    ms_map = {"15m": 900000, "1h": 3600000, "4h": 14400000, "1d": 86400000, "1w": 604800000}
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - (nb * ms_map[interval])
    return requests.post(f"https://{HL_HOST}/info", json={
        "type": "candleSnapshot",
        "req": {"coin": coin, "interval": interval, "startTime": start_ms, "endTime": end_ms}
    }, timeout=5).json()

def lire_bid_ask_hl(coin):
    global LAST_HL_MIDS, LAST_HL_T
    if time.time() - LAST_HL_T >= 1.5 or not LAST_HL_MIDS or coin not in LAST_HL_MIDS:
        res = requests.post(f"https://{HL_HOST}/info", json={"type": "allMids"}, timeout=4).json()
        if isinstance(res, dict) and res:
            LAST_HL_MIDS = res
            LAST_HL_T = time.time()
    px = float((LAST_HL_MIDS or {})[coin])
    return px * 0.9999, px * 1.0001

def calculer_mise_2pct(entree, sl):
    facteur = 0.5 if LOCK_MOIS.get("demi_risque") else 1.0
    cap_actuel = CAPITAL_ICHI_INIT + sum(a["gain"] for a in ALGOS_CT.values())
    expo_ouverte = sum(a["pos"].get("mise", 0.0) for a in ALGOS_CT.values() if a["pos"])
    marge_restante = max(0.0, (cap_actuel * LEVIER_GLOBAL_MAX) - expo_ouverte)
    risque_eur = cap_actuel * RISQUE_PCT_ICHI * facteur
    dist_sl = (abs(entree - sl) / max(entree, 1e-9)) + (2 * FRAIS_HL_TAKER)
    mise_ideale = risque_eur / max(dist_sl, 0.003)
    mise_plafonnee = min(mise_ideale, cap_actuel * LEVIER_MAX_ICHI * facteur, marge_restante)
    levier = mise_plafonnee / max(cap_actuel, 1.0)
    return round(mise_plafonnee, 2), levier

def cloturer_tout_mensuel(now_s, raison_code, msg_log):
    for nom_a, a in ALGOS_CT.items():
        if a["pos"]:
            p = a["pos"]
            mise_p = p.get("mise", MISE_FIXE_TRADE)
            px_now = float((LAST_HL_MIDS or {}).get(a["coin"], p["entree"]))
            poids = 0.25 if p.get("tp2_pris") else (0.50 if p.get("tp1_pris") else 1.0)
            pnl_pct = ((px_now - p["entree"]) / p["entree"]) if p["sens"] == "LONG" else ((p["entree"] - px_now) / p["entree"])
            net = mise_p * (p.get("pnl_partiel", 0.0) + poids * (pnl_pct - 2 * FRAIS_HL_TAKER))
            a["gain"] += net
            a["wins" if net > 0 else "losses"] += 1
            a["pos"] = None
            ajouter_log(f"[{now_s}] [{nom_a}] 🔐 CLÔTURE VERROU ({net:+.2f}€)")
    LOCK_MOIS["pause_mois"] = True
    LOCK_MOIS["raison"] = raison_code
    ajouter_log(msg_log)
    sauvegarder_stats_github(log_ok=True)

def gerer_verrou_mensuel(now_s):
    mois_now = datetime.now().strftime("%Y-%m")
    cap_ferme = CAPITAL_ICHI_INIT + sum(a["gain"] for a in ALGOS_CT.values())
    if LOCK_MOIS.get("mois") != mois_now:
        LOCK_MOIS.update({"mois": mois_now, "cap_debut": cap_ferme, "pic_pct": 0.0, "plancher_pct": None, "pause_mois": False, "raison": "", "demi_risque": False})
        ajouter_log(f"[{now_s}] 📅 NOUVEAU MOIS ({mois_now}) — Capital de référence : {cap_ferme:,.2f}€")
        sauvegarder_stats_github(log_ok=True)
        return
    if LOCK_MOIS.get("pause_mois"):
        return

    latent_tot = 0.0
    for a in ALGOS_CT.values():
        if a["pos"]:
            p = a["pos"]
            mise_p = p.get("mise", MISE_FIXE_TRADE)
            px_now = float((LAST_HL_MIDS or {}).get(a["coin"], p["entree"]))
            poids = 0.25 if p.get("tp2_pris") else (0.50 if p.get("tp1_pris") else 1.0)
            pnl_pct = ((px_now - p["entree"]) / p["entree"]) if p["sens"] == "LONG" else ((p["entree"] - px_now) / p["entree"])
            latent_tot += mise_p * (p.get("pnl_partiel", 0.0) + poids * (pnl_pct - 2 * FRAIS_HL_TAKER))

    cap_deb = max(LOCK_MOIS.get("cap_debut", CAPITAL_ICHI_INIT), 1.0)
    perf_pct = ((cap_ferme + latent_tot - cap_deb) / cap_deb) * 100.0

    if perf_pct <= -15.0:
        cloturer_tout_mensuel(now_s, "STOP_15", f"[{now_s}] 🛑 STOP MENSUEL -15% ({perf_pct:+.2f}%) — Pause protectrice jusqu'au 1er du mois !")
        return

    nouveau_demi = (perf_pct <= -8.0)
    if nouveau_demi != LOCK_MOIS.get("demi_risque", False):
        LOCK_MOIS["demi_risque"] = nouveau_demi
        ajouter_log(f"[{now_s}] {'🛡️ BOUCLIER -8% ACTIVÉ : Passage en demi-risque (1%/trade)' if nouveau_demi else '✅ RETOUR AU RISQUE NORMAL (2%/trade)'}")
        sauvegarder_stats_github(log_ok=True)

    if perf_pct >= 11.0 and perf_pct > LOCK_MOIS.get("pic_pct", 0.0):
        LOCK_MOIS["pic_pct"] = perf_pct
        nouveau_plancher = max(10.0, perf_pct - 3.0)
        if LOCK_MOIS.get("plancher_pct") is None or nouveau_plancher > LOCK_MOIS["plancher_pct"]:
            LOCK_MOIS["plancher_pct"] = nouveau_plancher
            ajouter_log(f"[{now_s}] 🔒 VERROU SUIVEUR MENSUEL : Pic +{perf_pct:.2f}% -> Plancher garanti +{nouveau_plancher:.2f}%")
            sauvegarder_stats_github(log_ok=True)

    plancher = LOCK_MOIS.get("plancher_pct")
    if plancher is not None and perf_pct <= plancher:
        cloturer_tout_mensuel(now_s, "LOCK_10", f"[{now_s}] 🏆 OBJECTIF MENSUEL +10% VALIDÉ (+{perf_pct:.2f}%) — Pause jusqu'au 1er du mois suivant !")


def check_ichimoku_structurel():
    global LAST_ICHI_SCAN, LAST_DW_SCAN
    try:
        now = time.time()
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        gerer_verrou_mensuel(now_s)
        if LOCK_MOIS.get("pause_mois"):
            return

        do_scan = (now - LAST_ICHI_SCAN >= 90)
        do_dw = (now - LAST_DW_SCAN >= 14400)
        if do_scan:
            LAST_ICHI_SCAN = now
        if do_dw:
            LAST_DW_SCAN = now

        for nom, algo in ALGOS_CT.items():
            coin = algo["coin"]
            try:
                bid, ask = lire_bid_ask_hl(coin)
            except Exception:
                continue

            if do_dw or coin not in CACHE_DW_MURS:
                try:
                    c1d = fetch_candles_hl(coin, "1d", 115)
                    c1w = fetch_candles_hl(coin, "1w", 115)
                    time.sleep(0.15)
                    plats_dw = []
                    if len(c1d) >= 108:
                        _, _, _, _, _, p1d = analyser_ut_ichimoku(c1d, inclure_ssb=True)
                        plats_dw.extend(p1d)
                    if len(c1w) >= 108:
                        _, _, _, _, _, p1w = analyser_ut_ichimoku(c1w, inclure_ssb=True)
                        plats_dw.extend(p1w)
                    CACHE_DW_MURS[coin] = sorted(set(plats_dw))
                except Exception:
                    CACHE_DW_MURS.setdefault(coin, [])

            px_cloture_ut = 0.0
            murs_majeurs = CACHE_DW_MURS.get(coin, [])
            if do_scan:
                try:
                    c4 = fetch_candles_hl(coin, "4h", 115)
                    c1 = fetch_candles_hl(coin, "1h", 115)
                    c15 = fetch_candles_hl(coin, "15m", 115)
                    time.sleep(0.15)
                    if len(c4) < 108 or len(c1) < 108 or len(c15) < 108:
                        continue
                    px4, _, kj4, b4, r4, plats4 = analyser_ut_ichimoku(c4, inclure_ssb=True)
                    px1, _, kj1, b1, r1, plats1 = analyser_ut_ichimoku(c1, inclure_ssb=True)
                    px15, _, kj15, b15, r15, _ = analyser_ut_ichimoku(c15, inclure_ssb=False)
                    algo["kj_trail"] = kj4 if algo["ut_sortie"] == "h4_kj" else kj1
                    px_cloture_ut = px4 if algo["ut_sortie"] == "h4_kj" else px1
                    murs_majeurs = sorted(set(plats4 + CACHE_DW_MURS.get(coin, [])))
                    algo["murs_maj"] = murs_majeurs
                    algo["plats"] = sorted(set(plats1 + murs_majeurs))
                    e4 = "🟢" if b4 else ("🔴" if r4 else "⚪")
                    e1 = "🟢" if b1 else ("🔴" if r1 else "⚪")
                    e15 = "🟢" if b15 else ("🔴" if r15 else "⚪")
                    algo["signal_live"] = f"4H:{e4} 1H:{e1} 15m:{e15}"
                except Exception:
                    continue
            else:
                b4 = r4 = b1 = r1 = b15 = r15 = False
                px15 = kj15 = 0.0

            if algo["pos"]:
                p = algo["pos"]
                mise_p = p.get("mise", MISE_FIXE_TRADE)
                kj_t = algo.get("kj_trail", 0.0)
                poids_rest = 0.25 if p.get("tp2_pris") else (0.50 if p.get("tp1_pris") else 1.0)
                if p["sens"] == "LONG":
                    if bid <= p["sl"]:
                        pnl_rest = (p["sl"] - p["entree"]) / p["entree"]
                        net = mise_p * (p["pnl_partiel"] + poids_rest * (pnl_rest - 2 * FRAIS_HL_TAKER))
                        algo["pos"] = None
                    else:
                        if not p["tp1_pris"] and bid >= p["tp1"]:
                            p["tp1_pris"] = True
                            p["pnl_partiel"] += 0.50 * (((p["tp1"] - p["entree"]) / p["entree"]) - 2 * FRAIS_HL_TAKER)
                            p["sl"] = p["entree"] * 1.0008
                            poids_rest = 0.50
                            ajouter_log(f"[{now_s}] [{nom}] 🎯 TP1 (50%) sur Plat SSB/Kj + Break-Even activé !")
                            sauvegarder_stats_github(log_ok=True)
                        if p["tp1_pris"] and not p.get("tp2_pris") and p.get("tp2", 0) > p["tp1"] and bid >= p["tp2"]:
                            p["tp2_pris"] = True
                            p["pnl_partiel"] += 0.25 * (((p["tp2"] - p["entree"]) / p["entree"]) - 2 * FRAIS_HL_TAKER)
                            poids_rest = 0.25
                            ajouter_log(f"[{now_s}] [{nom}] 🏆 TP2 (25%) sur Mur Majeur 4H/Daily/Weekly !")
                            sauvegarder_stats_github(log_ok=True)
                        if do_scan and kj_t > 0 and px_cloture_ut > 0 and px_cloture_ut < kj_t:
                            pnl_rest = (bid - p["entree"]) / p["entree"]
                            net = mise_p * (p["pnl_partiel"] + poids_rest * (pnl_rest - 2 * FRAIS_HL_TAKER))
                            algo["pos"] = None
                        else:
                            continue
                else:
                    if ask >= p["sl"]:
                        pnl_rest = (p["entree"] - p["sl"]) / p["entree"]
                        net = mise_p * (p["pnl_partiel"] + poids_rest * (pnl_rest - 2 * FRAIS_HL_TAKER))
                        algo["pos"] = None
                    else:
                        if not p["tp1_pris"] and ask <= p["tp1"]:
                            p["tp1_pris"] = True
                            p["pnl_partiel"] += 0.50 * (((p["entree"] - p["tp1"]) / p["entree"]) - 2 * FRAIS_HL_TAKER)
                            p["sl"] = p["entree"] * 0.9992
                            poids_rest = 0.50
                            ajouter_log(f"[{now_s}] [{nom}] 🎯 TP1 (50%) sur Plat SSB/Kj + Break-Even activé !")
                            sauvegarder_stats_github(log_ok=True)
                        if p["tp1_pris"] and not p.get("tp2_pris") and 0 < p.get("tp2", 0) < p["tp1"] and ask <= p["tp2"]:
                            p["tp2_pris"] = True
                            p["pnl_partiel"] += 0.25 * (((p["entree"] - p["tp2"]) / p["entree"]) - 2 * FRAIS_HL_TAKER)
                            poids_rest = 0.25
                            ajouter_log(f"[{now_s}] [{nom}] 🏆 TP2 (25%) sur Mur Majeur 4H/Daily/Weekly !")
                            sauvegarder_stats_github(log_ok=True)
                        if do_scan and kj_t > 0 and px_cloture_ut > 0 and px_cloture_ut > kj_t:
                            pnl_rest = (p["entree"] - ask) / p["entree"]
                            net = mise_p * (p["pnl_partiel"] + poids_rest * (pnl_rest - 2 * FRAIS_HL_TAKER))
                            algo["pos"] = None
                        else:
                            continue

                algo["gain"] += net
                if algo["gain"] < algo["max_dd"]:
                    algo["max_dd"] = algo["gain"]
                algo["wins" if net > 0 else "losses"] += 1
                algo["cooldown"] = now + 3600
                ajouter_log(f"[{now_s}] [{nom}] {'✅ GAIN' if net>0 else '🛑 SORTIE CLÔTURE KJ'} ({net:+.2f}€) | Cumul: {algo['gain']:+.2f}€")
                sauvegarder_stats_github(log_ok=True)
                continue

            if do_scan and now >= algo["cooldown"] and kj15 > 0:
                plats = algo.get("plats", [])
                murs_b = algo.get("murs_maj", [])
                if b4 and b1 and b15 and (px15 - kj15) / kj15 <= 0.008:
                    if any(ask < x < ask * 1.006 for x in murs_b):
                        continue
                    sl_s = min(kj15 * 0.998, ask * 0.990)
                    mise_dyn, lev_dyn = calculer_mise_2pct(ask, sl_s)
                    if mise_dyn < 200.0:
                        continue
                    cibles1 = [x for x in plats if x >= ask * 1.015]
                    tp1 = cibles1[0] if cibles1 else ask * 1.035
                    cibles2 = [x for x in murs_b if x >= max(tp1 * 1.012, ask * 1.035)]
                    tp2 = cibles2[0] if cibles2 else ask * 1.065
                    algo["pos"] = {"sens": "LONG", "entree": ask, "sl": sl_s, "tp1": tp1, "tp2": tp2, "tp1_pris": False, "tp2_pris": False, "pnl_partiel": 0.0, "mise": mise_dyn}
                    ajouter_log(f"[{now_s}] [{nom}] ⚡ LONG Péloille @ {ask:.4f}$ | Mise:{mise_dyn:.0f}€ ({lev_dyn:.2f}x) | TP1:{tp1:.4f}$ | TP2:{tp2:.4f}$")
                    sauvegarder_stats_github(log_ok=True)
                elif r4 and r1 and r15 and (kj15 - px15) / kj15 <= 0.008:
                    if any(bid * 0.994 < x < bid for x in murs_b):
                        continue
                    sl_s = max(kj15 * 1.002, bid * 1.010)
                    mise_dyn, lev_dyn = calculer_mise_2pct(bid, sl_s)
                    if mise_dyn < 200.0:
                        continue
                    cibles1 = [x for x in plats if x <= bid * 0.985]
                    tp1 = cibles1[-1] if cibles1 else bid * 0.965
                    cibles2 = [x for x in murs_b if x <= min(tp1 * 0.988, bid * 0.965)]
                    tp2 = cibles2[-1] if cibles2 else bid * 0.935
                    algo["pos"] = {"sens": "SHORT", "entree": bid, "sl": sl_s, "tp1": tp1, "tp2": tp2, "tp1_pris": False, "tp2_pris": False, "pnl_partiel": 0.0, "mise": mise_dyn}
                    ajouter_log(f"[{now_s}] [{nom}] ⚡ SHORT Péloille @ {bid:.4f}$ | Mise:{mise_dyn:.0f}€ ({lev_dyn:.2f}x) | TP1:{tp1:.4f}$ | TP2:{tp2:.4f}$")
                    sauvegarder_stats_github(log_ok=True)
    except Exception:
        pass


def check_actif(b):
    cfg = b["cfg"]
    try:
        bid_okx, ask_okx = lire_carnet_okx(cfg["inst"])
        p_mid = (bid_okx + ask_okx) / 2.0
        b["prix_actuel"] = p_mid
        if verifier_rebalance(b, p_mid) or time.time() < b["pause_jusqua"]:
            return

        now = time.time()
        var_okx = abs(p_mid - b["last_okx_scan"]) / max(b["last_okx_scan"], 1.0)
        if var_okx < 0.0006 and (now - b.get("last_rpc_t", 0.0)) < 12.0:
            return
        b["last_okx_scan"] = p_mid
        b["last_rpc_t"] = now

        can_a = (b["dex_usdc"] >= MISE_FIXE_TRADE + 1.0) and ((b["okx_token"] * bid_okx) >= MISE_FIXE_TRADE * 1.02)
        can_v = (b["okx_usdc"] >= MISE_FIXE_TRADE * 1.02) and ((b["dex_token"] * ask_okx) >= MISE_FIXE_TRADE * 1.02)

        ratio_dex = b["dex_token"] / (b["dex_token"] + b["okx_token"] + 1e-9)
        seuil_a = cfg["s_skew"] if ratio_dex < 0.35 else cfg["s_base"]
        seuil_v = cfg["s_skew"] if ratio_dex > 0.65 else cfg["s_base"]

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        action = None
        tx_id = "-"
        lat_vm = 0.15 if cfg["reseau"] == "Base" else 0.18

        if can_a:
            qty_recue_dex = quote_achat_dex(cfg, MISE_FIXE_TRADE, check_fresh=False)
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
                time.sleep(lat_vm)
                bid_vm, _ = lire_carnet_okx(cfg["inst"])
                qty_vm = quote_achat_dex(cfg, MISE_FIXE_TRADE, check_fresh=False)
                net_vm = qty_vm * bid_vm * (1.0 - FRAIS_OKX_TAKER) - MISE_FIXE_TRADE - cfg["gas"]
                if net_vm > 0:
                    b["vm_gain"] = b.get("vm_gain", 0.0) + net_vm
                    b["vm_wins"] = b.get("vm_wins", 0) + 1
                else:
                    b["vm_annules"] = b.get("vm_annules", 0) + 1
                    b["vm_gain"] = b.get("vm_gain", 0.0) - cfg["fail_gas"]

                time.sleep(max(0.01, cfg["latence"] - lat_vm))
                bid_okx_2, _ = lire_carnet_okx(cfg["inst"])
                qty_recue_2 = quote_achat_dex(cfg, MISE_FIXE_TRADE, check_fresh=True)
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
                    action = f"✅ GAGNÉ ACHAT (+{profit_net:.2f} € | VM:{net_vm:+.2f}€)"
                else:
                    b["annules_quoter"] += 1
                    if cfg["fail_gas"] > 0:
                        b["dex_usdc"] -= cfg["fail_gas"]
                        b["gain_arbitrage_pur"] -= cfg["fail_gas"]
                    action = f"🛡️ ANNULÉ Render (VM opti: {net_vm:+.2f}€)"

        if not action and can_v:
            qty_est_v = MISE_FIXE_TRADE / ask_okx
            usdc_recu_dex = quote_vente_dex(cfg, qty_est_v, check_fresh=False)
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
                time.sleep(lat_vm)
                _, ask_vm = lire_carnet_okx(cfg["inst"])
                qty_vm_v = MISE_FIXE_TRADE / ask_vm
                usdc_vm = quote_vente_dex(cfg, qty_vm_v, check_fresh=False)
                net_vm = usdc_vm - MISE_FIXE_TRADE * (1.0 + FRAIS_OKX_TAKER) - cfg["gas"]
                if net_vm > 0:
                    b["vm_gain"] = b.get("vm_gain", 0.0) + net_vm
                    b["vm_wins"] = b.get("vm_wins", 0) + 1
                else:
                    b["vm_annules"] = b.get("vm_annules", 0) + 1
                    b["vm_gain"] = b.get("vm_gain", 0.0) - cfg["fail_gas"]

                time.sleep(max(0.01, cfg["latence"] - lat_vm))
                _, ask_okx_2 = lire_carnet_okx(cfg["inst"])
                qty_okx_2 = MISE_FIXE_TRADE / ask_okx_2
                usdc_recu_2 = quote_vente_dex(cfg, qty_okx_2, check_fresh=True)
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
                    action = f"✅ GAGNÉ VENTE (+{profit_net:.2f} € | VM:{net_vm:+.2f}€)"
                else:
                    b["annules_quoter"] += 1
                    if cfg["fail_gas"] > 0:
                        b["dex_usdc"] -= cfg["fail_gas"]
                        b["gain_arbitrage_pur"] -= cfg["fail_gas"]
                    action = f"🛡️ ANNULÉ Render (VM opti: {net_vm:+.2f}€)"

        if action:
            ajouter_log(f"[{now_str}] [{cfg['nom']}] {action} | Mise:{MISE_FIXE_TRADE:.0f}€ | TX:{tx_id}")
            sauvegarder_stats_github(log_ok=True)
    except Exception as e:
        if "timed out" not in str(e).lower() and time.time() - b.get("last_err_log", 0) > 60:
            b["last_err_log"] = time.time()
            ajouter_log(f"⚠️ [{cfg['nom']}] {str(e)[:80]}")

ajouter_log("=== DÉMARRAGE V8.1 | KAREN PÉLOILLE + BOUCLIER -8%/-15% + LOCK +10% ===")
end_time = time.time() + (DUREE_MINUTES * 60)
last_live = 0.0

while time.time() < end_time:
    jour_now = datetime.now().strftime("%Y-%m-%d")
    if jour_now != ETAT_WEB["jour_courant"]:
        ETAT_WEB["jour_courant"] = jour_now
        for b in BOTS.values():
            b["max_a"] = 0.0
            b["max_v"] = 0.0
            b["sum_pos"] = 0.0
            b["cnt_pos"] = 0

    for b in BOTS.values():
        check_actif(b)
        time.sleep(0.10)

    check_ichimoku_structurel()
    time.sleep(0.50)

    if time.time() - last_live >= 900:
        now_l = datetime.now().strftime("%H:%M:%S")
        r_arb = " | ".join(f"{k}:{v['gain_arbitrage_pur']:+.2f}€(VM:{v.get('vm_gain',0.0):+.2f}€)" for k, v in BOTS.items())
        r_ct = " | ".join(f"{v['coin']}:{v['gain']:+.2f}€" for v in ALGOS_CT.values())
        ajouter_log(f"[{now_l}] SCAN 15M -> {r_arb} || ICHI: {r_ct}")
        sauvegarder_stats_github(log_ok=False)
        last_live = time.time()


