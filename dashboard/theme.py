"""Warna & gaya dashboard, diambil dari palet PPT (krem, oranye, cokelat tua)."""
import plotly.graph_objects as go
import plotly.io as pio

# --- palet PPT ---
CREAM = "#FFF2EA"      # latar kartu slide
PEACH = "#FFDFCB"      # kotak sekunder
ORANGE = "#F05A28"     # judul & aksen
ORANGE_SOFT = "#F1723F"
BROWN = "#4D2112"      # teks utama / pill "Streamlit"
BROWN_MID = "#764F3F"
BROWN_MUTED = "#9F7E70"
WHITE = "#FFFFFF"
GRID = "#F2E4DA"

# --- jenis bencana: nama lengkap (tanpa singkatan) & warna tetap ---
TYPE_NAMES = {"EQ": "Gempa Bumi", "TC": "Siklon Tropis", "FL": "Banjir",
              "VO": "Gunung Api", "DR": "Kekeringan", "WF": "Kebakaran Hutan"}
TYPE_ORDER = ["Gempa Bumi", "Banjir", "Gunung Api", "Siklon Tropis", "Kekeringan", "Kebakaran Hutan"]
# urutan & nilai sudah dicek dengan validator palet (CVD & beda warna antar-tetangga)
TYPE_COLORS = {"Gempa Bumi": "#8C3B1F", "Banjir": "#1F6FB2", "Gunung Api": "#E8762C",
               "Siklon Tropis": "#17917A", "Kekeringan": "#C99A1E", "Kebakaran Hutan": "#7A4E9C"}

# --- tingkat peringatan (warna status, hanya dipakai untuk alert) ---
ALERT_NAMES = {"Green": "Hijau", "Orange": "Oranye", "Red": "Merah"}
ALERT_ORDER = ["Hijau", "Oranye", "Merah"]
ALERT_COLORS = {"Hijau": "#3A8F5C", "Oranye": "#E89A1C", "Merah": "#C0392B"}

# --- zona HDBSCAN: 8 warna tetap, sisanya "Zona lain", noise abu-abu ---
ZONE_COLORS = ["#8C3B1F", "#1F6FB2", "#E8762C", "#17917A", "#C99A1E", "#7A4E9C", "#5E8C2E", "#D14E73"]
ZONE_OTHER = "#B9A398"
ZONE_NOISE = "#D9D4D0"

BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def bulan_label(ym: str) -> str:
    y, m = ym.split("-")
    return f"{BULAN[int(m) - 1]} {y}"


def register_plotly_template():
    t = go.layout.Template()
    t.layout = go.Layout(
        font=dict(family="Plus Jakarta Sans, sans-serif", color=BROWN, size=13),
        paper_bgcolor=WHITE, plot_bgcolor=WHITE,
        colorway=list(TYPE_COLORS.values()),
        xaxis=dict(gridcolor=GRID, linecolor=BROWN_MUTED, zeroline=False, ticks=""),
        yaxis=dict(gridcolor=GRID, linecolor="rgba(0,0,0,0)", zeroline=False, ticks=""),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
        hoverlabel=dict(bgcolor=WHITE, bordercolor=BROWN_MUTED, font=dict(color=BROWN)),
        margin=dict(l=10, r=10, t=40, b=10),
        bargap=0.25,
    )
    pio.templates["ppt"] = t
    pio.templates.default = "ppt"


CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Lilita+One&family=Plus+Jakarta+Sans:wght@400;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, p, li, label {{
  font-family: 'Plus Jakarta Sans', sans-serif; color: {BROWN};
}}
h1, h2, h3, .hero-title {{ font-family: 'Lilita One', 'Plus Jakarta Sans', sans-serif !important;
  color: {ORANGE} !important; letter-spacing: .5px; }}
h2, h3 {{ font-weight: 400 !important; }}
[data-testid="stSidebar"] {{ background: {BROWN}; }}
[data-testid="stSidebar"] * {{ color: {CREAM} !important; }}
[data-testid="stSidebar"] [data-baseweb="tag"] {{ background: {ORANGE} !important; }}
[data-testid="stSidebar"] [data-baseweb="select"] > div {{ background: {BROWN_MID}; border-color: {BROWN_MUTED}; }}
.block-container {{ padding-top: 3.2rem; }}
.pill {{ display:inline-block; background:{BROWN}; color:{CREAM}; padding:.35rem 1.6rem;
  border-radius:999px; font-weight:600; letter-spacing:1px; font-size:.9rem; }}
.hero-title {{ font-size: 3.1rem; line-height: 1.05; margin: .4rem 0 .2rem 0; }}
.hero-sub {{ font-size: 1.1rem; color: {BROWN_MID}; margin-bottom: .6rem; }}
.kpi {{ background:{WHITE}; border:1.5px solid {PEACH}; border-radius:18px; padding:14px 18px; height:100%; }}
.kpi .lbl {{ font-size:.82rem; color:{BROWN_MID}; font-weight:600; text-transform:uppercase; letter-spacing:.5px; }}
.kpi .val {{ font-family:'Lilita One', sans-serif; font-size:2rem; color:{ORANGE}; line-height:1.15; }}
.kpi.small .val {{ font-size:1.45rem; padding-top:.35rem; }}
.kpi .sub {{ font-size:.8rem; color:{BROWN_MUTED}; }}
.demo {{ background:{ORANGE}; color:{WHITE}; border-radius:14px; padding:12px 18px; font-weight:600; margin:.4rem 0 1rem 0; }}
.note {{ background:{PEACH}; border-radius:14px; padding:10px 16px; font-size:.9rem; }}
.stTabs [role="tablist"] {{ gap: 8px; border-bottom: none !important; }}
.stTabs [role="tab"], .stTabs [data-baseweb="tab"] {{ background:{PEACH}; border-radius:999px; padding:6px 18px !important;
  color:{BROWN}; font-weight:600; border: none !important; }}
.stTabs [role="tab"][aria-selected="true"] {{ background:{ORANGE} !important; }}
.stTabs [role="tab"][aria-selected="true"] p {{ color:{WHITE} !important; }}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display:none; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ border-color: {PEACH} !important; border-radius: 18px !important; background: {WHITE}; }}
</style>
"""


def kpi(label, value, sub=""):
    small = " small" if len(str(value)) > 9 else ""
    return f'<div class="kpi{small}"><div class="lbl">{label}</div><div class="val">{value}</div><div class="sub">{sub}</div></div>'
