"""DressLoop look: KZ Unbounded headings, Inter text, blush paper, one rose accent, plum ink.
One place for the CSS and the small HTML pieces every screen uses."""
import html

import streamlit as st

from i18n import t

INK, ROSE, BLUSH, LINE, SOFT, TEAL = "#2A1420", "#C2416E", "#F5E6EC", "#EBD5DD", "#6B5560", "#1F6F63"
CHART = [ROSE, INK, "#E79AB5", "#8C6B78", TEAL]

# real colours of the dresses in stock, for the fabric swatches
SWATCH = {"black": "#1E1A1D", "champagne": "#E9D6B5", "emerald": "#1F6B52", "silver": "#C9CBD1", "navy": "#1F2B4D",
          "burgundy": "#6E1F33", "gold": "#C9A24B", "white": "#F7F5F2", "red": "#B3242F", "ivory": "#F1EAD9",
          "lilac": "#B9A3D6", "pink": "#EDA7BE", "mint": "#A9DCC8", "blue": "#3F6FC2", "peach": "#F2B99A",
          "turquoise": "#2FA3A6"}

CSS = """
<style>
:root{--ink:#2A1420;--soft:#6B5560;--rose:#C2416E;--rose-dk:#A3325A;--blush:#F5E6EC;--paper:#FBF6F7;
      --card:#FFFDFD;--line:#EBD5DD;--teal:#1F6F63}
.block-container{padding-top:1.4rem;padding-bottom:4rem;max-width:1240px}
h1,h2,h3{letter-spacing:-0.02em}
[data-testid="stHeader"]{background:transparent}
/* tabs as pills */
.stTabs [role="tablist"]{gap:6px;flex-wrap:wrap;border-bottom:none!important;box-shadow:none!important}
.stTabs [role="tab"]{padding:7px 16px!important;border-radius:999px!important;border:1px solid var(--line)!important;background:var(--card)}
.stTabs [role="tab"][aria-selected="true"]{background:var(--ink)!important;border-color:var(--ink)!important}
.stTabs [role="tab"][aria-selected="true"] p{color:#FBF6F7!important}
.stTabs [role="tab"] p{font-weight:600}
.stTabs [role="tab"] > div:not([data-testid]){display:none}
.stTabs [role="tablist"]{border-bottom:none!important}
.stTabs [role="tablist"]::after,.stTabs [role="tablist"]::before{display:none!important}
[data-testid="stMarkdownContainer"] .dl-dress [data-testid="stHeaderActionElements"],
[data-testid="stMarkdownContainer"] [class^="dl-"] [data-testid="stHeaderActionElements"]{display:none}
/* metrics as cards */
[data-testid="stMetric"]{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px 18px}
[data-testid="stMetricValue"]{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.9rem}
[data-testid="stMetricLabel"] p{color:var(--soft);font-size:.85rem}
/* bordered containers = cards */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]){border-radius:20px}
div[data-testid="stForm"]{border-radius:20px;background:var(--card)}
/* sidebar */
section[data-testid="stSidebar"] .dl-side{font-family:'KZ Unbounded',Inter,sans-serif;font-size:1.35rem;color:#FBF6F7;margin:0 0 2px}
section[data-testid="stSidebar"] .dl-side b{font-weight:900;color:#F08DB0}
section[data-testid="stSidebar"] .dl-side-sub{font-size:.8rem;color:#C9AEBA;margin-bottom:14px}

/* brand + page headers */
.dl-logo{font-family:'KZ Unbounded',Inter,sans-serif;font-size:1.25rem;color:var(--ink);line-height:1}
.dl-logo b{font-weight:900;color:var(--rose)}
.dl-nav{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:6px 0 18px;border-bottom:1px solid var(--line);margin-bottom:8px;flex-wrap:wrap}
.dl-nav .links{display:flex;gap:22px;flex-wrap:wrap}
.dl-nav .links a{color:var(--soft);text-decoration:none;font-size:.92rem}
.dl-nav .links a:hover{color:var(--rose)}
.dl-eyebrow{font-size:.78rem;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--rose);margin:0 0 8px}
.dl-head{margin:4px 0 18px}
.dl-head h2{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.9rem;margin:0;padding:0;color:var(--ink)}
.dl-head p{color:var(--soft);margin:6px 0 0;max-width:760px}
.dl-chip{display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:999px;background:var(--blush);color:var(--ink);font-size:.82rem;font-weight:600}
.dl-chip.rose{background:var(--rose);color:#FFF7FA}
.dl-chip.teal{background:#DDEFEA;color:var(--teal)}

/* landing */
.dl-hero h1{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:clamp(2.1rem,4.4vw,3.5rem);line-height:1.04;margin:.2rem 0 1rem;color:var(--ink);padding:0}
.dl-hero h1 em{font-style:normal;font-weight:200;color:var(--rose)}
.dl-hero .lead{font-size:1.08rem;line-height:1.55;color:var(--soft);max-width:540px;margin:0 0 1.4rem}
.dl-stats{display:flex;gap:28px;flex-wrap:wrap;margin:6px 0 4px}
.dl-stats div{min-width:110px}
.dl-stats b{display:block;font-family:'KZ Unbounded',Inter,sans-serif;font-weight:900;font-size:1.8rem;color:var(--ink);line-height:1.1}
.dl-stats span{font-size:.85rem;color:var(--soft)}
.dl-cta{display:inline-block;text-decoration:none!important;margin-top:18px;padding:12px 22px;border-radius:999px;background:var(--rose);color:#FFF7FA!important;text-decoration:none;font-weight:600}
.dl-cta:hover{background:var(--rose-dk)}
.dl-swatches{display:flex;gap:6px;flex-wrap:wrap;margin-top:22px}
.dl-swatches i{width:26px;height:38px;border-radius:13px 13px 4px 4px;border:1px solid rgba(42,20,32,.12);display:block}
.dl-section{margin:56px 0 18px}
.dl-section h2{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:clamp(1.5rem,3vw,2.2rem);margin:0;padding:0;color:var(--ink)}
.dl-section p.sub{color:var(--soft);margin:8px 0 0;max-width:640px}
.dl-cats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:22px}
.dl-cat{background:var(--card);border:1px solid var(--line);border-radius:22px;padding:20px 20px 18px;display:flex;flex-direction:column;gap:6px}
.dl-cat .n{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:200;font-size:2.8rem;line-height:1;color:var(--rose)}
.dl-cat h3{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.1rem;margin:4px 0 0;padding:0;color:var(--ink)}
.dl-cat p{margin:0;color:var(--soft);font-size:.9rem}
.dl-cat .price{margin-top:auto;padding-top:10px;border-top:1px solid var(--line);color:var(--ink);font-weight:600}
.dl-steps{display:grid;grid-template-columns:repeat(4,1fr);gap:0;margin-top:22px;border:1px solid var(--line);border-radius:22px;overflow:hidden;background:var(--card)}
.dl-step{padding:22px 20px;border-right:1px solid var(--line)}
.dl-step:last-child{border-right:none}
.dl-step .k{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:900;font-size:.85rem;color:#FFF7FA;background:var(--ink);border-radius:999px;width:30px;height:30px;display:flex;align-items:center;justify-content:center}
.dl-step h3{font-size:1rem;font-weight:700;margin:12px 0 4px;padding:0;color:var(--ink);font-family:Inter,sans-serif}
.dl-step p{margin:0;color:var(--soft);font-size:.9rem;line-height:1.45}
.dl-band{margin-top:56px;background:var(--ink);border-radius:28px;padding:34px 34px 30px;color:#F5E6EC;display:grid;grid-template-columns:1.1fr 1.4fr;gap:34px}
.dl-band h2{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:clamp(1.4rem,2.6vw,2rem);color:#FBF6F7;margin:0;padding:0}
.dl-band p{color:#D9C2CC;margin:10px 0 0}
.dl-towns{display:grid;grid-template-columns:repeat(2,1fr);gap:0 26px}
.dl-towns div{display:flex;justify-content:space-between;gap:12px;padding:9px 0;border-bottom:1px solid #4A2D3B;font-size:.92rem}
.dl-towns span{color:#C9AEBA}
.dl-foot{margin-top:40px;padding-top:18px;border-top:1px solid var(--line);display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;color:var(--soft);font-size:.85rem}

/* shop */
.dl-dress{display:flex;gap:16px;align-items:stretch}
.dl-dress .sw{width:74px;min-width:74px;height:104px;align-self:flex-start;border-radius:38px 38px 10px 10px;border:1px solid rgba(42,20,32,.12)}
.dl-dress .body{flex:1;display:flex;flex-direction:column;gap:3px}
.dl-dress .code{font-size:.75rem;font-weight:700;letter-spacing:.12em;color:var(--rose)}
.dl-dress .ttl{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.05rem;margin:0;padding:0;color:var(--ink)}
.dl-dress .meta{color:var(--soft);font-size:.88rem}
.dl-dress .money{margin-top:6px;display:flex;gap:16px;flex-wrap:wrap;align-items:baseline}
.dl-dress .money b{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.25rem;color:var(--ink)}
.dl-dress .money s{color:var(--soft)}
.dl-dress .money span{color:var(--soft);font-size:.85rem}
.dl-total{display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:16px 0 6px;border-top:1px solid var(--line);margin-top:8px}
.dl-total b{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.6rem}
.dl-tl{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 6px}
.dl-tl span{font-size:.78rem;padding:4px 10px;border-radius:999px;border:1px solid var(--line);color:#A8939C;background:var(--card)}
.dl-tl span.on{background:var(--blush);border-color:#E7C3D1;color:var(--ink)}
.dl-tl span.now{background:var(--rose);border-color:var(--rose);color:#FFF7FA;font-weight:600}

/* KPI cards (dashboard) */
.kpi{border:1px solid var(--line);border-radius:20px;padding:16px 18px;background:var(--card);height:100%}
.kpi .t{font-size:.82rem;color:var(--soft)}
.kpi .v{font-family:'KZ Unbounded',Inter,sans-serif;font-size:1.7rem;font-weight:400;color:var(--ink);line-height:1.25;margin:4px 0}
.kpi .g{font-size:.78rem;color:#8C7A82}
.kpi .ok{color:var(--teal);font-weight:600}.kpi .bad{color:var(--rose-dk);font-weight:600}
.guide{background:var(--card);border:1px dashed #D9A9BB;border-radius:16px;padding:12px 16px;white-space:pre-wrap;font-size:.92rem}

@media (max-width:900px){
 .dl-cats{grid-template-columns:repeat(2,1fr)}
 .dl-steps{grid-template-columns:repeat(2,1fr)}
 .dl-step:nth-child(2){border-right:none}
 .dl-step:nth-child(-n+2){border-bottom:1px solid var(--line)}
 .dl-band{grid-template-columns:1fr}
}
@media (max-width:560px){
 .dl-cats,.dl-steps,.dl-towns{grid-template-columns:1fr}
 .dl-step{border-right:none;border-bottom:1px solid var(--line)}
 .dl-step:last-child{border-bottom:none}
 .dl-nav .links{display:none}
 .dl-band{padding:26px 22px}
 .block-container{padding-left:1rem;padding-right:1rem}
}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)
    inject2()


def esc(x):
    return html.escape(str(x))


def logo():
    return '<span class="dl-logo">Dress<b>Loop</b></span>'


def header(eyebrow, title, sub=None):
    st.markdown(f'<div class="dl-head"><p class="dl-eyebrow">{esc(eyebrow)}</p><h2>{esc(title)}</h2>'
                + (f"<p>{esc(sub)}</p>" if sub else "") + "</div>", unsafe_allow_html=True)


def swatch(color):
    c = SWATCH.get(str(color).lower(), "#D8C3CC")
    # a soft highlight on the fabric colour, like satin under light
    return f"background:linear-gradient(160deg, rgba(255,255,255,.28) 0%, rgba(255,255,255,0) 45%), {c}"


def money(n):
    return f"{int(n):,}".replace(",", " ") + " ₸"


def dress_card(d, rent, fee2, pay, full=None, size=None):
    old = f"<s>{money(full)}</s>" if full and full != rent else ""
    return (f'<div class="dl-dress"><div class="sw" style="{swatch(d["color"])}" role="img" '
            f'aria-label="{esc(d["color"])} fabric"></div><div class="body">'
            f'<span class="code">{esc(d["code"])} · {esc(d["category"]).upper()} · SIZE {esc(size or d["size"])}</span>'
            f'<div class="ttl">{esc(d["name"])}</div><span class="meta">{esc(str(d["color"]).capitalize())} · 3 days · deposit {money(d["deposit"])}</span>'
            f'<div class="money"><b>{money(rent)}</b>{old}'
            + (f"<span>+ delivery both ways {money(fee2)}</span>" if fee2 else "")
            + f'<span>pay now {money(pay)}</span></div></div></div>')


def timeline(steps, cancelled=False):
    if cancelled:
        return f'<div class="dl-tl"><span class="now">{t("Cancelled")}</span></div>'
    last = max([i for i, (_, ok) in enumerate(steps) if ok] or [0])
    parts = []
    for i, (name, ok) in enumerate(steps):
        cls = "now" if i == last else "on" if ok else ""
        parts.append(f'<span class="{cls}">{esc(t(name))}</span>')
    return '<div class="dl-tl">' + "".join(parts) + "</div>"


# ---------------------------------------------------------------- drawings of the real stock
# simple silhouettes per category on a 100 x 200 canvas (hanger at the top)
SHAPES = {
    "Evening": "M35 36 Q50 42 65 36 L63 72 Q57 112 61 150 Q70 182 80 196 L20 196 Q30 182 39 150 Q43 112 37 72 Z",
    "Uzatu": "M37 36 Q50 42 63 36 L61 74 Q84 118 97 196 L3 196 Q16 118 39 74 Z",
    "Prom": "M37 36 Q50 42 63 36 L61 72 Q78 98 90 134 Q50 146 10 134 Q22 98 39 72 Z",
    "National": "M35 36 Q50 42 65 36 L67 74 L74 196 L26 196 L33 74 Z",
}
HEM = {"Evening": 196, "Uzatu": 196, "Prom": 134, "National": 196}


def garment_svg(category, color, uid, height=220, hanger=True, label=None):
    c = SWATCH.get(str(color).lower(), "#D8C3CC")
    path = SHAPES.get(category, SHAPES["Evening"])
    extra = ""
    if category == "National":       # camzol vest and an embroidered hem
        extra = (f'<path d="M35 36 L45 38 L47 112 L34 112 Z M65 36 L55 38 L53 112 L66 112 Z" fill="rgba(42,20,32,.22)"/>'
                 f'<path d="M27 186 L73 186" stroke="#E3C77A" stroke-width="4" stroke-dasharray="3 3"/>')
    if category == "Uzatu":          # veil
        extra = '<path d="M50 20 Q20 60 14 150" fill="none" stroke="rgba(255,255,255,.55)" stroke-width="2"/>'
    seam = 74 if category != "Prom" else 72
    hang = ('<path d="M50 3 q-6 0 -6 6 M50 9 v7 M50 16 L20 34 M50 16 L80 34" fill="none" stroke="#8C6B78" '
            'stroke-width="2.2" stroke-linecap="round"/>') if hanger else ""
    title = f"<title>{esc(label)}</title>" if label else ""
    return (f'<svg viewBox="0 0 100 200" height="{height}" role="img" aria-label="{esc(label or category)}" '
            f'xmlns="http://www.w3.org/2000/svg">{title}<defs><linearGradient id="g{uid}" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="#fff" stop-opacity=".38"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="#000" stop-opacity=".12"/></linearGradient></defs>{hang}'
            f'<path d="{path}" fill="{c}" stroke="rgba(42,20,32,.18)" stroke-width="1"/>'
            f'<path d="{path}" fill="url(#g{uid})"/>{extra}'
            f'<path d="M37 {seam} Q50 {seam + 5} 63 {seam}" fill="none" stroke="rgba(42,20,32,.18)" stroke-width="1.2"/></svg>')


def rail_svg(dresses):
    """The whole showroom on one rail: every active dress in its real colour, grouped by category."""
    order = ["Evening", "Uzatu", "Prom", "National"]
    x, step, gap, items = 30, 26, 46, []
    for k, cat in enumerate(order):
        group = [d for d in dresses if d["category"] == cat]
        for i, d in enumerate(group):
            c = SWATCH.get(str(d["color"]).lower(), "#D8C3CC")
            path = SHAPES[cat]
            dy = (i % 3) * 3
            items.append(f'<g transform="translate({x},{14 + dy}) scale(.62)">'
                         f'<path d="M50 3 q-6 0 -6 6 M50 9 v7 M50 16 L20 34 M50 16 L80 34" fill="none" stroke="#8C6B78" stroke-width="2.4"/>'
                         f'<path d="{path}" fill="{c}" stroke="rgba(42,20,32,.22)" stroke-width="1.2"/>'
                         f'<path d="{path}" fill="url(#sheen)"/></g>')
            x += step
        x += gap
    w = x + 10
    return (f'<svg class="dl-rail" viewBox="0 0 {w} 150" preserveAspectRatio="xMidYMin slice" role="img" '
            f'aria-label="All {len(dresses)} dresses of the showroom on one rail, in their real colours" '
            f'xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="sheen" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/>'
            f'</linearGradient></defs><rect x="0" y="12" width="{w}" height="4" rx="2" fill="#8C6B78"/>'
            + "".join(items) + "</svg>")


CSS2 = """
<style>
/* ---------- app header with top navigation ---------- */
header[data-testid="stHeader"]{background:rgba(251,246,247,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
[data-testid="stLogo"]{height:2.1rem;max-width:none}
.st-key-topright{position:fixed;top:.55rem;right:3.6rem;z-index:999991;width:auto!important}
.st-key-topright button{min-height:2.3rem;padding:.25rem 1rem}
/* ---------- landing ---------- */
.st-key-landnav{position:fixed;top:1.1rem;right:max(1rem,calc(50vw - 600px));z-index:999991;width:auto!important;
  background:rgba(251,246,247,.85);backdrop-filter:blur(8px);border-radius:999px;padding:4px}
.dl-heroband{position:relative;width:100vw;margin-left:calc(50% - 50vw);margin-top:-1.4rem;height:clamp(230px,26vw,330px);overflow:hidden;
  background:#F7ECEF}
.dl-heroband .dl-rail{position:absolute;left:0;right:0;top:64px;width:100%;height:calc(100% - 40px);
  -webkit-mask-image:linear-gradient(to bottom,#000 55%,transparent 100%);mask-image:linear-gradient(to bottom,#000 55%,transparent 100%)}
.dl-heroband nav{position:relative;z-index:2;max-width:1240px;margin:0 auto;padding:1.25rem 1.5rem;display:flex;align-items:center;gap:34px}
.dl-heroband nav .links{display:flex;gap:26px}
.dl-heroband nav a{color:var(--ink);text-decoration:none;font-weight:600;font-size:.95rem}
.dl-heroband nav a:hover{color:var(--rose)}
.dl-centerhero{text-align:center;max-width:860px;margin:2.2rem auto .6rem}
.dl-centerhero h1{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:clamp(2rem,4.6vw,3.6rem);line-height:1.06;margin:0 0 1rem;padding:0;color:var(--ink)}
.dl-centerhero h1 em{font-style:normal;font-weight:200;color:var(--rose)}
.dl-centerhero p{font-size:1.15rem;color:var(--soft);margin:0 auto;max-width:620px}
.st-key-herobtns{margin:1.4rem 0 .4rem}
.st-key-herobtns button{min-height:3.1rem;padding:.4rem 2.2rem;font-size:1rem;min-width:230px}
.dl-stats.center{justify-content:center;margin:1.6rem 0 0;text-align:center}
.dl-cat .art{display:flex;justify-content:center;background:var(--blush);border-radius:16px;margin:-4px -4px 10px;padding:12px 0 4px}
/* ---------- shop ---------- */
.dl-filters-title{font-size:.78rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--soft);margin:0 0 4px}
.dl-card{display:flex;flex-direction:column;gap:4px}
.dl-card .art{display:flex;justify-content:center;align-items:flex-end;border-radius:16px;padding:16px 0 6px;margin-bottom:10px;min-height:250px}
.dl-card .code{font-size:.72rem;font-weight:700;letter-spacing:.12em;color:var(--rose)}
.dl-card .ttl{font-family:'KZ Unbounded',Inter,sans-serif;font-size:1.15rem;color:var(--ink);line-height:1.2}
.dl-card .meta{color:var(--soft);font-size:.86rem}
.dl-card .price{display:flex;gap:10px;align-items:baseline;margin-top:8px}
.dl-card .price b{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.35rem;color:var(--ink)}
.dl-card .price s{color:var(--soft);font-size:.9rem}
.dl-card .now{color:var(--soft);font-size:.82rem}
.dl-book{display:flex;flex-direction:column;gap:2px}
.dl-book .art{display:flex;justify-content:center;border-radius:20px;padding:20px 0 8px}
.dl-kv{display:grid;grid-template-columns:auto 1fr;gap:8px 18px;margin:12px 0 4px;font-size:.92rem}
.dl-kv span{color:var(--soft)}.dl-kv b{color:var(--ink);font-weight:600;text-align:right}
.dl-sum{background:var(--blush);border-radius:16px;padding:14px 16px;margin:10px 0}
.dl-sum div{display:flex;justify-content:space-between;font-size:.92rem;padding:3px 0;color:var(--soft)}
.dl-sum div.t{border-top:1px solid #E7C3D1;margin-top:6px;padding-top:9px;color:var(--ink)}
.dl-sum div.t:first-child{border-top:none;margin-top:0;padding-top:3px}
.dl-sum div.t b{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.25rem}
.dl-mini{display:flex;gap:12px;align-items:center}
.dl-mini .body{display:flex;flex-direction:column;gap:2px;font-size:.88rem;color:var(--soft)}
.dl-mini .body b{color:var(--ink);font-size:.95rem}
.dl-acct h3{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.3rem;margin:0;padding:0}
.dl-acct p{color:var(--soft);margin:4px 0 0}
section[data-testid="stSidebar"] .dl-today{display:flex;flex-direction:column;gap:8px;margin-top:6px}
section[data-testid="stSidebar"] .dl-today div{display:flex;justify-content:space-between;align-items:center;background:#3B2130;border-radius:14px;padding:10px 12px;font-size:.88rem;color:#E9D3DC}
section[data-testid="stSidebar"] .dl-today b{font-family:'KZ Unbounded',Inter,sans-serif;font-weight:400;font-size:1.15rem;color:#FBF6F7}
section[data-testid="stSidebar"] .dl-today b.hot{color:#F08DB0}
.dl-note{display:flex;gap:8px;align-items:center;font-size:.82rem;color:var(--ink);background:var(--blush);
  border:1px solid #E7C3D1;border-radius:12px;padding:7px 12px;margin:0 0 12px;line-height:1.35}
.dl-note svg{flex:0 0 auto;color:var(--rose)}
.st-key-landnav [data-testid="stButtonGroup"] button,.st-key-topright [data-testid="stButtonGroup"] button{min-height:2.1rem;padding:.2rem .6rem;font-size:.8rem}
@media (max-width:640px){
 [data-testid="stHeaderLogo"]{content:url("/app/static/favicon.png");width:2.1rem!important;height:2.1rem!important;max-width:2.1rem!important}
 .st-key-topright{position:static!important;z-index:auto!important;width:100%!important;justify-content:flex-end;margin:.2rem 0 .4rem}
 .st-key-topright button{padding:.2rem .7rem;font-size:.85rem}
 .dl-heroband nav .links{display:none}
 .st-key-landnav{right:.6rem;top:.8rem}
 .st-key-herobtns button{min-width:0;width:100%}
 .dl-card .art{min-height:200px}
}
</style>
"""


def inject2():
    st.markdown(CSS2, unsafe_allow_html=True)


def tint(color):
    """A pale panel behind a dress, taken from its own colour."""
    c = SWATCH.get(str(color).lower(), "#D8C3CC").lstrip("#")
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    mix = lambda v, w: int(v * 0.16 + w * 0.84)
    return f"#{mix(r, 0xF7):02X}{mix(g, 0xEC):02X}{mix(b, 0xEF):02X}"