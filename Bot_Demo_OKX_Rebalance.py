import os
import time
import json
import base64
import threading
import http.server
import requests
from datetime import datetime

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
            "version_calibrage": "vm_10k_v82_top6",
            "lock_mois": LOCK_MOIS,
            "gains_archives": GAINS_ARCHIVES,
            "algos_ct": {
                k: {
                    "gain": v["gain"], "wins": v["wins"], "losses": v["losses"],
                    "max_dd": v["max_dd"], "pos": v["pos"],
                    "kj_trail": v.get("kj_trail", 0.0),
                    "plats": v.get("plats", []), "murs_maj": v.get("murs_maj", [])
                } for k, v in ALGOS_CT.items()
            },
            "logs": DERNIERS_LOGS[:45]
        }
        b64 = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("utf-8")
        body = {"message": "Sauvegarde auto V8.2 Maker Top 6 Booste + Lock +10.4%", "content": b64}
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
RISQUE_PCT_ICHI = 0.025
LEVIER_MAX_ICHI = 1.0
LEVIER_GLOBAL_MAX = 6.0
FRAIS_HL_TAKER = 0.00035
FRAIS_HL_MAKER = -0.00002
HL_HOST = "".join(["api", ".", "hyperliquid", ".", "xyz"])
GAINS_ARCHIVES = 0.0

LOCK_MOIS = {
    "mois": datetime.now().strftime("%Y-%m"),
    "cap_debut": CAPITAL_ICHI_INIT,
    "pic_pct": 0.0,
    "plancher_pct": None,
    "pause_mois": False,
    "raison": "",
    "demi_risque": False
}

ALGOS_CT = {
    "1. Ichimoku 3UT (SOL)":  {"coin": "SOL",  "ut_sortie": "h1_kj", "desc": "Péloille 2TP Maker • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "2. Ichimoku 3UT (XRP)":  {"coin": "XRP",  "ut_sortie": "h1_kj", "desc": "Péloille 2TP Maker • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "3. Ichimoku 3UT (DOGE)": {"coin": "DOGE", "ut_sortie": "h1_kj", "desc": "Péloille 2TP Maker • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "4. Ichimoku 3UT (ETH)":  {"coin": "ETH",  "ut_sortie": "h4_kj", "desc": "Péloille 2TP Maker • SSB 1H/4H/1D/1W + Kj 4H", "gain": 0.0, "wins": 0, "losses": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "5. Ichimoku 3UT (AVAX)": {"coin": "AVAX", "ut_sortie": "h1_kj", "desc": "Péloille 2TP Maker • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."},
    "6. Ichimoku 3UT (BTC)":  {"coin": "BTC",  "ut_sortie": "h1_kj", "desc": "Péloille 2TP Maker • SSB 1H/4H/1D/1W + Kj 1H", "gain": 0.0, "wins": 0, "losses": 0, "max_dd": 0.0, "pos": None, "cooldown": 0.0, "signal_live": "Init..."}
}


class DashboardHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()

        total_ct = sum(a["gain"] for a in ALGOS_CT.values()) + GAINS_ARCHIVES
        cap_ichi_actuel = CAPITAL_ICHI_INIT + total_ct
        expo_totale = sum(a["pos"].get("mise", 0.0) for a in ALGOS_CT.values() if a["pos"])
        lignes_ct = ""
        total_latent_ct = 0.0

        for nom, a in ALGOS_CT.items():
            c_g = "#3fb950" if a["gain"] >= 0 else "#f85149"
            if a["pos"]:
                p = a["pos"]
                mise_p = p.get("mise", 1000.0)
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
                    badge_tp = f"<span style='color:#3fb950'>🎯 TP1+TP2 Maker: {gain_secu:+.2f}€ • Runner(25%): {gain_runner:+.2f}€</span>"
                elif p.get("tp1_pris"):
                    badge_tp = f"<span style='color:#3fb950'>🎯 TP1 Maker: {gain_secu:+.2f}€ (TP2: {p.get('tp2',0):.4f}$) • Run: {gain_runner:+.2f}€</span>"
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

        total_tp_encours = sum(
            a["pos"].get("mise", 1000.0) * a["pos"].get("pnl_partiel", 0.0)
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
        risque_aff = cap_ichi_actuel * (0.0125 if LOCK_MOIS.get("demi_risque") else RISQUE_PCT_ICHI)

        if LOCK_MOIS.get("pause_mois") and LOCK_MOIS.get("raison") == "STOP_15":
            bandeau_mois = f"<div style='background:#3a1f24;border:1px solid #f85149;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#f85149;font-weight:bold'>🛑 COUPE-CIRCUIT MENSUEL -15% DÉCLENCHÉ ({perf_mois_pct:+.2f}%) — Pause protectrice jusqu'au 1er du mois suivant.</div>"
        elif LOCK_MOIS.get("pause_mois"):
            bandeau_mois = f"<div style='background:#1f3a2e;border:1px solid #3fb950;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#3fb950;font-weight:bold'>🏆 OBJECTIF MENSUEL +10% VALIDÉ ({perf_mois_pct:+.2f}%) — Robot en pause sécurisée jusqu'au 1er du mois suivant !</div>"
        elif LOCK_MOIS.get("plancher_pct") is not None:
            bandeau_mois = f"<div style='background:#1c2536;border:1px solid #58a6ff;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#58a6ff;font-weight:bold'>🔒 VERROU SUIVEUR ACTIF : Perf mois {perf_mois_pct:+.2f}% • Plancher garanti +{LOCK_MOIS['plancher_pct']:.2f}% (Pic +{LOCK_MOIS['pic_pct']:.2f}%)</div>"
        elif LOCK_MOIS.get("demi_risque"):
            bandeau_mois = f"<div style='background:#332718;border:1px solid #f0883e;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#f0883e;font-weight:bold'>🛡️ BOUCLIER -8% ACTIF ({perf_mois_pct:+.2f}%) : Risque réduit à 1.25%/trade (0.5x) • Stop ultime à -15.0%</div>"
        else:
            bandeau_mois = f"<div style='background:#161b22;border:1px solid #30363d;padding:8px 12px;border-radius:8px;margin-bottom:12px;font-size:12px;color:#8b949e'>📅 Mois ({LOCK_MOIS.get('mois','')}) : <strong style='color:#e6edf3'>{perf_mois_pct:+.2f}%</strong> (Lock +10.4% dès +11.6% • Demi-risque sous -8% • Stop -15%)</div>"

        lignes_html = "".join(f"<div style='padding:6px 0;border-bottom:1px solid #222;font-family:monospace;font-size:13px'>{l}</div>" for l in DERNIERS_LOGS)
        html = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
        <meta http-equiv='refresh' content='10'><title>Bot V8.2 Maker — Top 6 Boosté</title></head>
        <body style='background:#0d1117;color:#e6edf3;font-family:sans-serif;padding:15px;max-width:740px;margin:auto'>
        <h2 style='color:#3fb950;margin-bottom:5px'>🚀 Bot V8.2 Maker — Top 6 Boosté (1.0x • 2.5% • Lock +10.4%)</h2>
        <div style='color:#8b949e;font-size:12px;margin-bottom:10px'>Capital Total: {cap_ichi_actuel:,.2f}€ • Risque actif: {risque_aff:.0f}€/trade • Expo ouverte: {expo_totale:,.0f}€ / {cap_ichi_actuel*LEVIER_GLOBAL_MAX:,.0f}€ max</div>
        {bandeau_mois}

        <div style='display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:15px'>
          <div style='background:#161b22;padding:10px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:11px'>CAPITAL ACTUEL</div>
            <div style='color:#3fb950;font-size:20px;font-weight:bold'>{cap_ichi_actuel:,.2f} €</div>
          </div>
          <div style='background:#161b22;padding:10px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:11px'>GAIN NET FERMÉ</div>
            <div style='color:#d2a8ff;font-size:18px;font-weight:bold'>{total_ct:+.2f} €</div>
            <div style='color:#8b949e;font-size:11px'>{total_w_ct}W / {total_l_ct}L ({wr_ct:.0f}%)</div>
          </div>
          <div style='background:#161b22;padding:10px;border-radius:8px;border:1px solid #30363d'>
            <div style='color:#8b949e;font-size:11px'>POSITIONS EN COURS</div>
            <div style='color:#3fb950;font-size:13px;font-weight:bold'>Sécurisé TP : {total_tp_encours:+.2f}€</div>
            <div style='color:{c_lat_glob};font-size:13px;font-weight:bold'>Latent : {total_runners_lat:+.2f}€</div>
          </div>
        </div>

        <h3 style='font-size:15px;border-bottom:1px solid #30363d;padding-bottom:6px'>📈 Top 6 Leaders (50% TP1 Maker • 25% TP2 Maker • 25% Kijun | 1.0x/6.0x)</h3>
        <table style='width:100%;border-collapse:collapse;background:#161b22;border-radius:8px;margin-bottom:15px;text-align:left'>
          <thead><tr style='color:#8b949e;font-size:11px;border-bottom:1px solid #30363d'>
            <th style='padding:8px 4px'>ACTIF</th><th style='padding:8px 4px'>GAIN / DD</th><th style='padding:8px 4px'>RÉSULTATS</th><th style='padding:8px 4px'>POSITION / LATENT LIVE</th>
          </tr></thead>
          <tbody>{lignes_ct}</tbody>
        </table>

        <h3 style='font-size:15px;border-bottom:1px solid #30363d;padding-bottom:6px'>Journal en direct</h3>
        {lignes_html}</body></html>"""
        self.wfile.write(html.encode("utf-8"))
    def log_message(self, format, *args):
        pass

port_render = int(os.environ.get("PORT", 10000))
threading.Thread(target=lambda: http.server.HTTPServer(("0.0.0.0", port_render), DashboardHandler).serve_forever(), daemon=True).start()


archive = charger_stats_github()
if archive and "algos_ct" in archive:
    GAINS_ARCHIVES = float(archive.get("gains_archives", 0.0))
    for k, v in archive["algos_ct"].items():
        coin_old = k.split("(")[-1].replace(")", "").strip()
        cible = next((nom_new for nom_new, info in ALGOS_CT.items() if info["coin"] == coin_old), None)
        if cible:
            ALGOS_CT[cible].update(v)
        else:
            GAINS_ARCHIVES += float(v.get("gain", 0.0))
    cap_rest = CAPITAL_ICHI_INIT + sum(a["gain"] for a in ALGOS_CT.values()) + GAINS_ARCHIVES
    if "lock_mois" in archive and archive["lock_mois"].get("mois") == datetime.now().strftime("%Y-%m"):
        LOCK_MOIS.update(archive["lock_mois"])
    else:
        LOCK_MOIS["mois"] = datetime.now().strftime("%Y-%m")
        LOCK_MOIS["cap_debut"] = cap_rest
    DERNIERS_LOGS.extend(archive.get("logs", []))
    ajouter_log("♻️ RESTAURATION V8.2 MAKER TOP 6 BOOSTÉ (1.0x / 2.5% / LOCK +10.4%)")
else:
    ajouter_log("🚀 DÉMARRAGE V8.2 MAKER TOP 6 BOOSTÉ | LEVIER 1.0x • RISQUE 2.5% • LOCK +10.4%")

sauvegarder_stats_github(log_ok=True)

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


def calculer_mise_v82(entree, sl):
    facteur = 0.5 if LOCK_MOIS.get("demi_risque") else 1.0
    cap_actuel = CAPITAL_ICHI_INIT + sum(a["gain"] for a in ALGOS_CT.values()) + GAINS_ARCHIVES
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
            mise_p = p.get("mise", 1000.0)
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
    cap_ferme = CAPITAL_ICHI_INIT + sum(a["gain"] for a in ALGOS_CT.values()) + GAINS_ARCHIVES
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
            mise_p = p.get("mise", 1000.0)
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
        ajouter_log(f"[{now_s}] {'🛡️ BOUCLIER -8% ACTIVÉ : Passage en demi-risque (1.25%/trade)' if nouveau_demi else '✅ RETOUR AU RISQUE NORMAL (2.5%/trade)'}")
        sauvegarder_stats_github(log_ok=True)

    if perf_pct >= 11.6 and perf_pct > LOCK_MOIS.get("pic_pct", 0.0):
        LOCK_MOIS["pic_pct"] = perf_pct
        nouveau_plancher = max(10.4, perf_pct - 3.0)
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
                mise_p = p.get("mise", 1000.0)
                kj_t = algo.get("kj_trail", 0.0)
                poids_rest = 0.25 if p.get("tp2_pris") else (0.50 if p.get("tp1_pris") else 1.0)
                frais_ar_maker = FRAIS_HL_TAKER + FRAIS_HL_MAKER
                if p["sens"] == "LONG":
                    if bid <= p["sl"]:
                        pnl_rest = (p["sl"] - p["entree"]) / p["entree"]
                        net = mise_p * (p["pnl_partiel"] + poids_rest * (pnl_rest - 2 * FRAIS_HL_TAKER))
                        algo["pos"] = None
                    else:
                        if not p["tp1_pris"] and bid >= p["tp1"]:
                            p["tp1_pris"] = True
                            p["pnl_partiel"] += 0.50 * (((p["tp1"] - p["entree"]) / p["entree"]) - frais_ar_maker)
                            p["sl"] = p["entree"] * 1.0008
                            poids_rest = 0.50
                            ajouter_log(f"[{now_s}] [{nom}] 🎯 TP1 Maker (50%) sur Plat SSB/Kj + Break-Even activé !")
                            sauvegarder_stats_github(log_ok=True)
                        if p["tp1_pris"] and not p.get("tp2_pris") and p.get("tp2", 0) > p["tp1"] and bid >= p["tp2"]:
                            p["tp2_pris"] = True
                            p["pnl_partiel"] += 0.25 * (((p["tp2"] - p["entree"]) / p["entree"]) - frais_ar_maker)
                            poids_rest = 0.25
                            ajouter_log(f"[{now_s}] [{nom}] 🏆 TP2 Maker (25%) sur Mur Majeur 4H/Daily/Weekly !")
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
                            p["pnl_partiel"] += 0.50 * (((p["entree"] - p["tp1"]) / p["entree"]) - frais_ar_maker)
                            p["sl"] = p["entree"] * 0.9992
                            poids_rest = 0.50
                            ajouter_log(f"[{now_s}] [{nom}] 🎯 TP1 Maker (50%) sur Plat SSB/Kj + Break-Even activé !")
                            sauvegarder_stats_github(log_ok=True)
                        if p["tp1_pris"] and not p.get("tp2_pris") and 0 < p.get("tp2", 0) < p["tp1"] and ask <= p["tp2"]:
                            p["tp2_pris"] = True
                            p["pnl_partiel"] += 0.25 * (((p["entree"] - p["tp2"]) / p["entree"]) - frais_ar_maker)
                            poids_rest = 0.25
                            ajouter_log(f"[{now_s}] [{nom}] 🏆 TP2 Maker (25%) sur Mur Majeur 4H/Daily/Weekly !")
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
                    mise_dyn, lev_dyn = calculer_mise_v82(ask, sl_s)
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
                    mise_dyn, lev_dyn = calculer_mise_v82(bid, sl_s)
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

ajouter_log("=== DÉMARRAGE V8.2 MAKER | TOP 6 BOOSTÉ (1.0x • 2.5% • LOCK +10.4%) ===")
last_live = 0.0

while True:
    check_ichimoku_structurel()
    time.sleep(1.5)

    if time.time() - last_live >= 900:
        now_l = datetime.now().strftime("%H:%M:%S")
        r_ct = " | ".join(f"{v['coin']}:{v['gain']:+.2f}€" for v in ALGOS_CT.values())
        ajouter_log(f"[{now_l}] SCAN 15M TOP 6 -> {r_ct}")
        sauvegarder_stats_github(log_ok=False)
        last_live = time.time()


