"""
Dashboard Disaster Analytics (Streamlit) - Tahap VII.
Jalankan:  streamlit run dashboard/app.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent))
import theme as T  # noqa: E402
from data_loader import load_all  # noqa: E402
from nearby import circle, find_nearby, month_history  # noqa: E402

st.set_page_config(page_title="Disaster Analytics", page_icon="🌏", layout="wide")
T.register_plotly_template()
st.markdown(T.CSS, unsafe_allow_html=True)
PLOT_CFG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}
# peta dunia dibaca dari dashboard/static/ (tidak bergantung pada cdn.plot.ly)
GEO_CFG = {**PLOT_CFG, "topojsonURL": "app/static/"}

D = load_all()
info = D.get("run_info", {})
if D["events"].empty:
    st.error("Belum ada hasil pipeline di data/serving/. Jalankan dulu `./run_pipeline.sh` "
             "(atau `./run_pipeline.sh --demo` untuk mencoba).")
    st.stop()

# ------------------------------------------------------------------ data prep
ev = D["events"].copy()
ev["jenis"] = ev["event_type"].map(T.TYPE_NAMES)
ev["alert"] = ev["alert_level"].map(T.ALERT_NAMES)
ev["from_date"] = pd.to_datetime(ev["from_date"])
mc = D["monthly_counts"].copy()
mc["jenis"] = mc["event_type"].map(T.TYPE_NAMES)
mc["date"] = pd.to_datetime(mc["year_month"] + "-01")
types_present = [t for t in T.TYPE_ORDER if t in set(ev["jenis"])]

HASIL, SIMULASI, METODE = "📊 Disaster Insights", "📍 Disaster Explorer", "🧪 Methods & Performance"
fc_all = D["forecast"]
pred_ym = fc_all.loc[fc_all["kind"] == "prediksi", "year_month"]
f_from, f_to = T.bulan_label(pred_ym.min()), T.bulan_label(pred_ym.max())
# pertahankan pilihan filter saat berpindah halaman
st.session_state.setdefault("f_types", types_present)
st.session_state.setdefault("f_years", (int(ev["year"].min()), int(ev["year"].max())))
st.session_state.setdefault("f_alert", T.ALERT_ORDER)
for key in ("f_types", "f_years", "f_alert"):
    st.session_state[key] = st.session_state[key]

with st.sidebar:
    st.markdown("## 🌏 Disaster Analytics")
    st.caption("Analisis Big Data untuk Pemantauan dan Pemetaan Bencana Global")
    page = st.radio("Navigasi", [HASIL, SIMULASI, METODE], key="page")
    st.divider()
    if page == HASIL:
        st.markdown("**Filter analisis**")
        sel_types = st.multiselect("Jenis bencana", types_present, key="f_types")
        sel_years = st.slider("Rentang tahun", int(ev["year"].min()), int(ev["year"].max()), key="f_years")
        sel_alert = st.multiselect("Tingkat peringatan", T.ALERT_ORDER, key="f_alert")
        st.divider()
    st.caption(f"Sumber data dashboard: **{D['_source']}**")

st.markdown('<div class="hero-title">Disaster Analytics</div>', unsafe_allow_html=True)
st.markdown('<div class="hero-sub">Analisis pemantauan dan pemetaan serta prediksi frekuensi kejadian bencana '
            'global berdasarkan data GDACS.</div>', unsafe_allow_html=True)
if info.get("data_mode") == "demo":
    st.markdown('<div class="demo">⚠️ MODE DEMO — data yang tampil adalah data SINTETIS untuk uji coba, '
                'bukan data GDACS asli. Jalankan pipeline dengan data hasil gdacs_client.py untuk hasil sebenarnya.</div>',
                unsafe_allow_html=True)

def fmt(n):
    return f"{n:,.0f}".replace(",", ".")


def color_map():
    return {k: v for k, v in T.TYPE_COLORS.items()}


def sec_ringkasan():
    inc = f_mc[f_mc["is_increase"] == True]  # noqa: E712
    top_type = f_ev["jenis"].value_counts()
    top_country = f_ev.loc[~f_ev["country_main"].str.startswith("Laut"), "country_main"].value_counts()
    red_share = (f_ev["alert"] == "Merah").mean() if len(f_ev) else 0
    c = st.columns(4)
    c[0].markdown(T.kpi("Total kejadian", fmt(len(f_ev)), f"{sel_years[0]}–{sel_years[1]}"), unsafe_allow_html=True)
    c[1].markdown(T.kpi("Jenis terbanyak", top_type.index[0] if len(top_type) else "-",
                        f"{fmt(top_type.iloc[0])} kejadian" if len(top_type) else ""), unsafe_allow_html=True)
    c[2].markdown(T.kpi("Negara terbanyak", top_country.index[0] if len(top_country) else "-",
                        f"{fmt(top_country.iloc[0])} kejadian" if len(top_country) else ""), unsafe_allow_html=True)
    c[3].markdown(T.kpi("Peringatan merah", f"{red_share:.1%}", "dari kejadian terpilih"), unsafe_allow_html=True)
    st.write("")

    with st.container(border=True):
        st.subheader("Kejadian per tahun")
        st.caption("Grafik menunjukkan komposisi jumlah kejadian per jenis bencana pada setiap tahun sehingga "
                   "kontribusi tiap jenis terhadap total tahunan dapat dibandingkan.")
        if len(top_type):
            st.caption(f"Pada filter aktif, {top_type.index[0]} memberi kontribusi terbesar, yaitu "
                       f"{top_type.iloc[0] / len(f_ev):.0%} dari seluruh kejadian terpilih.")
        yr = f_ev.groupby(["year", "jenis"]).size().reset_index(name="n")
        fig = px.bar(yr, x="year", y="n", color="jenis", color_discrete_map=color_map(),
                     category_orders={"jenis": T.TYPE_ORDER}, labels={"year": "Tahun", "n": "Jumlah kejadian", "jenis": ""})
        fig.update_traces(marker_line_color=T.WHITE, marker_line_width=2,
                          hovertemplate="%{x} · %{fullData.name}: %{y}<extra></extra>")
        fig.update_layout(height=380, xaxis=dict(dtick=1))
        st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)
    with st.container(border=True):
        st.subheader("Kejadian per bulan")
        st.caption("Setiap jenis ditampilkan pada sumbu yang berbeda untuk memperjelas pola kejadian dengan "
                   "frekuensi rendah. Simbol ▲ menunjukkan bulan yang mengalami peningkatan jumlah kejadian. "
                   "Grafik ini disajikan tanpa dipengaruhi oleh penerapan filter peringatan.")
        rows = [t for t in T.TYPE_ORDER if t in sel_types]
        fig = make_subplots(rows=len(rows), cols=1, shared_xaxes=True, vertical_spacing=0.035,
                            subplot_titles=rows)
        for i, t in enumerate(rows, 1):
            g = f_mc[f_mc["jenis"] == t].sort_values("date")
            col = T.TYPE_COLORS[t]
            fig.add_trace(go.Scatter(x=g["date"], y=g["n"], mode="lines", line=dict(color=col, width=2),
                                     name=t, showlegend=False,
                                     hovertemplate=f"<b>{t}</b><br>%{{x|%b %Y}}: %{{y}} kejadian<extra></extra>"),
                          row=i, col=1)
            gi = g[g["is_increase"] == True]  # noqa: E712
            fig.add_trace(go.Scatter(x=gi["date"], y=gi["n"], mode="markers", showlegend=False,
                                     marker=dict(symbol="triangle-up", size=10, color=col,
                                                 line=dict(color=T.WHITE, width=2)),
                                     hovertemplate=f"<b>{t} meningkat</b><br>%{{x|%b %Y}}: %{{y}} kejadian<extra></extra>"),
                          row=i, col=1)
        fig.update_layout(height=150 * len(rows) + 60, hovermode="x unified")
        fig.update_annotations(font=dict(size=13, color=T.BROWN), x=0, xanchor="left")
        st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)



def sec_peta():
    st.markdown('<div class="note">Zona menunjukkan wilayah geografis tempat kejadian bencana cenderung terkumpul. '
                'Pengelompokan ini dilakukan berdasarkan kedekatan lokasi kejadian untuk setiap jenis bencana. '
                'Proses identifikasi menggunakan metode HDBSCAN, sedangkan lokasi yang tidak membentuk kelompok '
                'tertentu dikategorikan sebagai Noise (tersebar).</div>', unsafe_allow_html=True)
    st.write("")
    t_sel = st.radio("Jenis bencana", [t for t in T.TYPE_ORDER if t in sel_types], horizontal=True, key="map_type")
    code = {v: k for k, v in T.TYPE_NAMES.items()}[t_sel]
    m = f_ev[f_ev["event_type"] == code].copy()
    prof = D["cluster_profiles"]
    prof = prof[prof["event_type"] == code].sort_values("cluster_id")
    cl_meta = next((c for c in info.get("clustering", {}).get("per_type", []) if c["event_type"] == code), {})

    def zone_name(cid):
        return "Noise (tersebar)" if cid < 0 else (f"Zona {cid + 1}" if cid < 8 else "Zona lain")
    m["Zona"] = m["cluster_id"].astype(int).map(zone_name)
    zmap = {f"Zona {i + 1}": T.ZONE_COLORS[i] for i in range(8)}
    zmap.update({"Zona lain": T.ZONE_OTHER, "Noise (tersebar)": T.ZONE_NOISE})
    order = [z for z in list(zmap) if z in set(m["Zona"])]

    k = st.columns(2)
    k[0].markdown(T.kpi("Kejadian di peta", fmt(len(m))), unsafe_allow_html=True)
    k[1].markdown(T.kpi("Jumlah zona", fmt(cl_meta.get("n_clusters", 0)),
                        f"min_cluster_size = {cl_meta.get('min_cluster_size', '-')}"), unsafe_allow_html=True)
    st.write("")

    with st.container(border=True):
        # scatter_geo: peta vektor tanpa tile (jalan offline & di Streamlit Cloud tanpa token)
        fig = px.scatter_geo(m.sort_values("cluster_id", ascending=False), lat="lat", lon="lon", color="Zona",
                             color_discrete_map=zmap, category_orders={"Zona": order},
                             hover_name="event_name",
                             hover_data={"country": True, "from_date": "|%d %b %Y", "alert": True,
                                         "lat": False, "lon": False, "Zona": True},
                             labels={"country": "Negara", "from_date": "Tanggal", "alert": "Peringatan"},
                             projection="natural earth", height=560)
        fig.update_traces(marker=dict(size=6, opacity=0.85, line=dict(width=0.5, color=T.WHITE)))
        fig.update_geos(showland=True, landcolor=T.CREAM, showocean=True, oceancolor="#FFFFFF",
                        showcountries=True, countrycolor=T.PEACH, coastlinecolor=T.BROWN_MUTED,
                        showframe=False, showlakes=False, bgcolor="rgba(0,0,0,0)",
                        projection_rotation=dict(lon=15), lataxis_range=[-60, 85])
        fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), legend=dict(y=0.98, x=0.0, yanchor="top",
                          bgcolor="rgba(255,255,255,.85)", orientation="v"))
        st.plotly_chart(fig, use_container_width=True, config=GEO_CFG)

    with st.container(border=True):
        st.subheader(f"Profil zona — {t_sel}")
        z = ev[(ev["event_type"] == code) & (ev["cluster_id"] >= 0)]
        cnt = pd.crosstab(z["cluster_id"], z["alert"]).reindex(columns=T.ALERT_ORDER, fill_value=0)
        # jika seri, dipilih kategori yang lebih berat
        dom = cnt[T.ALERT_ORDER[::-1]].idxmax(axis=1)
        pt = prof[prof["cluster_id"] >= 0].copy()
        pt["dom"] = pt["cluster_id"].map(dom)
        out = pt[["zone_label", "n_events", "dominant_country", "dominant_share", "dom", "center_lat", "center_lon"]]
        out.columns = ["Zona", "Jumlah kejadian", "Negara dominan", "Porsi negara dominan",
                       "Kategori Peringatan Dominan", "Pusat lat", "Pusat lon"]
        st.dataframe(out.style.format({"Porsi negara dominan": "{:.0%}", "Pusat lat": "{:.2f}",
                                       "Pusat lon": "{:.2f}"}), hide_index=True, use_container_width=True)
        st.caption("Tabel memakai seluruh data. Jika dua kategori sama banyak, dipilih yang lebih berat.")

    with st.container(border=True):
        st.subheader("Zona dengan peringatan merah terbanyak")
        red = pt["cluster_id"].map(cnt["Merah"]).fillna(0).astype(int)
        if red.empty or red.max() == 0:
            st.info("Tidak ada kejadian berperingatan merah pada zona jenis bencana ini.")
        else:
            top = pt[red == red.max()][["zone_label", "dominant_country"]]
            top.columns = ["Zona", "Negara dominan"]
            st.dataframe(top.assign(**{"Jumlah peringatan merah": red.max()}), hide_index=True,
                         use_container_width=True)
            if len(top) > 1:
                st.caption(f"Terdapat {len(top)} zona dengan jumlah tertinggi yang sama.")


def sec_alert():
    a_counts = f_ev["alert"].value_counts()
    k = st.columns(3)
    for i, a in enumerate(T.ALERT_ORDER):
        n = int(a_counts.get(a, 0))
        k[i].markdown(T.kpi(f"Peringatan {a}", fmt(n), f"{n / max(len(f_ev), 1):.1%} dari kejadian"),
                      unsafe_allow_html=True)
    st.write("")
    col_a, col_b = st.columns(2)
    with col_a, st.container(border=True):
        st.subheader("Proporsi Peringatan Berdasarkan Jenis Bencana")
        comp = f_ev.groupby(["jenis", "alert"]).size().reset_index(name="n")
        comp["pct"] = comp["n"] / comp.groupby("jenis")["n"].transform("sum")
        fig = px.bar(comp, y="jenis", x="pct", color="alert", orientation="h",
                     color_discrete_map=T.ALERT_COLORS, custom_data=["n"],
                     category_orders={"alert": T.ALERT_ORDER, "jenis": T.TYPE_ORDER[::-1]},
                     labels={"pct": "Porsi kejadian", "jenis": "", "alert": ""})
        fig.update_traces(marker_line_color=T.WHITE, marker_line_width=2,
                          hovertemplate="%{y} · %{fullData.name}: %{x:.1%} (%{customdata[0]} kejadian)<extra></extra>")
        fig.update_layout(height=400, xaxis=dict(tickformat=".0%"))
        st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)
    with col_b, st.container(border=True):
        st.subheader("15 negara terdampak terbanyak")
        cn = (f_ev[~f_ev["country_main"].str.startswith("Laut")]
              .groupby("country_main").agg(n=("event_id", "size"), red=("alert", lambda s: (s == "Merah").sum()))
              .sort_values("n", ascending=False).head(15).reset_index())
        fig = px.bar(cn.iloc[::-1], x="n", y="country_main", orientation="h", custom_data=["red"],
                     labels={"n": "Jumlah kejadian", "country_main": ""})
        fig.update_traces(marker_color=T.ORANGE, hovertemplate="%{y}: %{x} kejadian · %{customdata[0]} merah<extra></extra>",
                          texttemplate="%{x}", textposition="outside", textfont_color=T.BROWN, cliponaxis=False)
        fig.update_layout(height=400, xaxis=dict(range=[0, cn["n"].max() * 1.15 if len(cn) else 1]))
        st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)


def sec_forecast():
    fc = D["forecast"].copy()
    fc["jenis"] = fc["event_type"].map(T.TYPE_NAMES)
    fc["date"] = pd.to_datetime(fc["year_month"] + "-01")
    fm = D["forecast_metrics"].copy()
    fm["jenis"] = fm["event_type"].map(T.TYPE_NAMES)
    pred = fc[fc["kind"] == "prediksi"]
    f_from, f_to = T.bulan_label(pred["year_month"].min()), T.bulan_label(pred["year_month"].max())
    st.markdown(f'<div class="note"><b>Apa yang di-forecast?</b> Jumlah event per bulan untuk setiap jenis bencana, '
                f'selama 6 bulan ke depan ({f_from} – {f_to}). Yang diprediksi adalah <b>frekuensi kejadian</b>, '
                f'bukan bencana tertentu. Model: Gradient-Boosted Trees (Spark MLlib) dengan fitur lag & musim; '
                f'rentang = prediksi ± 1,96 × RMSE backtest.</div>', unsafe_allow_html=True)
    st.write("")
    t_sel = st.radio("Jenis bencana", [t for t in T.TYPE_ORDER if t in sel_types], horizontal=True, key="fc_type")
    months_back = st.slider("Tampilkan histori (bulan terakhir)", 12, 60, 36, step=6)
    col = T.TYPE_COLORS[t_sel]
    g = fc[fc["jenis"] == t_sel]
    hist = g[g["kind"] == "histori"].sort_values("date").tail(months_back)
    bt = g[g["kind"] == "backtest"].sort_values("date")
    pr = g[g["kind"] == "prediksi"].sort_values("date")
    # sambungkan garis prediksi ke titik histori terakhir
    joint = pd.concat([hist.tail(1).assign(lower=hist["value"].iloc[-1], upper=hist["value"].iloc[-1]), pr])

    with st.container(border=True):
        st.subheader(f"Histori & prediksi — {t_sel}")
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=list(joint["date"]) + list(joint["date"][::-1]),
                                 y=list(joint["upper"]) + list(joint["lower"][::-1]),
                                 fill="toself", fillcolor="rgba(240,90,40,0.15)", line=dict(width=0), mode="lines",
                                 name="Rentang kesalahan (95%)", hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=hist["date"], y=hist["value"], mode="lines", name="Histori (aktual)",
                                 line=dict(color=col, width=2),
                                 hovertemplate="%{x|%b %Y}: %{y} kejadian<extra>Histori</extra>"))
        fig.add_trace(go.Scatter(x=bt["date"], y=bt["value"], mode="lines", name="Backtest (uji 12 bln)",
                                 line=dict(color=T.BROWN_MUTED, width=2, dash="dot"),
                                 hovertemplate="%{x|%b %Y}: %{y:.1f}<extra>Backtest</extra>"))
        fig.add_trace(go.Scatter(x=joint["date"], y=joint["value"], mode="lines+markers", name="Prediksi",
                                 line=dict(color=T.ORANGE, width=2.5), marker=dict(size=9, line=dict(color=T.WHITE, width=2)),
                                 customdata=np.stack([joint["lower"], joint["upper"]], axis=1),
                                 hovertemplate="%{x|%b %Y}: %{y:.1f} (%{customdata[0]:.1f}–%{customdata[1]:.1f})<extra>Prediksi</extra>"))
        fig.add_vline(x=pr["date"].min(), line_dash="dash", line_color=T.BROWN_MUTED, line_width=1)
        fig.update_layout(height=430, hovermode="x unified", yaxis_title="Kejadian per bulan")
        st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)

    col_a, col_b = st.columns([3, 2])
    with col_a, st.container(border=True):
        st.subheader("Tabel prediksi semua jenis")
        tb = pred.copy()
        tb["Bulan"] = tb["year_month"].map(T.bulan_label)
        tb["txt"] = tb.apply(lambda r: f"{r['value']:.0f}  ({r['lower']:.0f}–{r['upper']:.0f})", axis=1)
        piv = tb.pivot_table(index=["year_month", "Bulan"], columns="jenis", values="txt", aggfunc="first") \
                .reset_index().drop(columns="year_month")
        piv = piv[["Bulan"] + [t for t in T.TYPE_ORDER if t in piv.columns]]
        st.dataframe(piv, hide_index=True, use_container_width=True)
        st.caption("Format: prediksi (batas bawah–batas atas).")
    with col_b, st.container(border=True):
        st.subheader("Akurasi backtest")
        mt = fm[["jenis", "mae", "rmse", "mae_naive", "skill_vs_naive"]].copy()
        mt.columns = ["Jenis bencana", "MAE model", "RMSE model", "MAE naive musiman", "Skill vs naive"]
        st.dataframe(mt.style.format({"MAE model": "{:.2f}", "RMSE model": "{:.2f}", "MAE naive musiman": "{:.2f}",
                                      "Skill vs naive": "{:+.0%}"}, na_rep="-"),
                     hide_index=True, use_container_width=True)
        st.caption("Backtest = model dilatih tanpa 12 bulan terakhir lalu memprediksinya secara rekursif. "
                   "Skill > 0 berarti model lebih baik dari baseline 'sama dengan bulan yang sama tahun lalu'.")


def sec_model():
    am = D.get("alert_model", {})
    with st.container(border=True):
        st.subheader("Model klasifikasi tingkat peringatan (Spark MLlib)")
        if am.get("status") != "ok":
            st.info("Model klasifikasi belum tersedia.")
        else:
            st.caption(am.get("model", ""))
            k = st.columns(5)
            k[0].markdown(T.kpi("Akurasi", f"{am['accuracy']:.1%}"), unsafe_allow_html=True)
            k[1].markdown(T.kpi("F1 tertimbang", f"{am['f1_weighted']:.2f}"), unsafe_allow_html=True)
            for i, (lab, nm) in enumerate([("Green", "Hijau"), ("Orange", "Oranye"), ("Red", "Merah")]):
                v = am.get(f"recall_{lab}")
                k[2 + i].markdown(T.kpi(f"Recall {nm}", f"{v:.1%}" if v is not None else "-"), unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            cm = D["alert_confusion"].copy()
            if not cm.empty:
                cm["actual"] = cm["actual"].map(T.ALERT_NAMES)
                cm["predicted"] = cm["predicted"].map(T.ALERT_NAMES)
                piv = cm.pivot_table(index="actual", columns="predicted", values="count", fill_value=0) \
                        .reindex(index=T.ALERT_ORDER, columns=T.ALERT_ORDER, fill_value=0)
                fig = px.imshow(piv, text_auto=True, aspect="auto",
                                color_continuous_scale=[T.CREAM, T.ORANGE_SOFT, T.BROWN],
                                labels=dict(x="Prediksi", y="Aktual", color="Jumlah"))
                fig.update_layout(height=320, title="Confusion matrix (data uji 20%)", coloraxis_showscale=False)
                c1.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)
            fi = pd.Series(am.get("feature_importance", {})).sort_values()
            fig = px.bar(x=fi.values, y=fi.index, orientation="h", labels={"x": "Kepentingan", "y": ""})
            fig.update_traces(marker_color=T.BROWN_MID, hovertemplate="%{y}: %{x:.3f}<extra></extra>")
            fig.update_layout(height=320, title="Kepentingan fitur")
            c2.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)


CITIES = {"Surabaya": (-7.2575, 112.7521), "Jakarta": (-6.2088, 106.8456), "Bandung": (-6.9175, 107.6191),
          "Padang": (-0.9471, 100.4172), "Palu": (-0.8917, 119.8707), "Jayapura": (-2.5337, 140.7181)}
NAMA_BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
              "Oktober", "November", "Desember"]


def page_simulasi():
    st.header("📍 Cek Sekitarku")
    st.write("Bencana apa yang pernah tercatat di sekitar lokasi ini pada bulan tertentu?")
    st.warning("Fitur ini menampilkan riwayat kejadian bencana yang tercatat dalam dataset, bukan sistem peringatan "
               "dini maupun prediksi bencana. Setiap event direpresentasikan oleh satu titik koordinat. Oleh karena "
               "itu, bencana yang berdampak pada wilayah geografis luas mungkin tidak sepenuhnya terwakili oleh "
               "titik lokasi tersebut. Tidak ditemukannya kejadian dalam radius pencarian tidak berarti wilayah "
               "tersebut aman dari bencana.")
    city = st.selectbox("Lokasi", list(CITIES) + ["Koordinat manual"], key="city")
    manual = city not in CITIES
    st.session_state.setdefault("lat", CITIES["Surabaya"][0])
    st.session_state.setdefault("lon", CITIES["Surabaya"][1])
    if not manual:
        st.session_state["lat"], st.session_state["lon"] = CITIES[city]
    c = st.columns(2)
    lat = c[0].number_input("Latitude", -90.0, 90.0, format="%.4f", key="lat", disabled=not manual)
    lon = c[1].number_input("Longitude", -180.0, 180.0, format="%.4f", key="lon", disabled=not manual)
    c = st.columns(2)
    radius = c[0].slider("Radius pencarian (km)", 50, 500, 200, step=10, key="radius")
    month = c[1].selectbox("Bulan kejadian", range(1, 13), index=pd.Timestamp.today().month - 1,
                           format_func=lambda i: NAMA_BULAN[i - 1], key="month")

    near = find_nearby(ev, lat, lon, radius).assign(alert=lambda d: d["alert"].fillna("Tidak diketahui"))
    top = near["jenis"].value_counts()
    k = st.columns(3)
    k[0].markdown(T.kpi("Total kejadian", fmt(len(near)), "seluruh periode data"), unsafe_allow_html=True)
    k[1].markdown(T.kpi("Jenis terbanyak", top.index[0] if len(top) else "-"), unsafe_allow_html=True)
    k[2].markdown(T.kpi("Kejadian terdekat", f"{near['jarak_km'].iloc[0]:.1f} km" if len(near) else "-"),
                  unsafe_allow_html=True)
    if near.empty:
        st.info("Tidak ada kejadian tercatat dalam radius dan periode data yang dipilih.")
        return

    start, end = info.get("hist_start", ev["from_date"].min()), info.get("hist_end", ev["from_date"].max())
    years, total = month_history(near, month, start, end)
    st.subheader(f"Riwayat bulan {NAMA_BULAN[month - 1]}")
    for jenis, n in years.items():
        st.write(f"**{NAMA_BULAN[month - 1]}: {jenis.lower()} tercatat pada {n} dari {total} tahun dalam "
                 f"radius {radius} km.**")
    if not years:
        st.write("Tidak ada kejadian tercatat pada bulan ini dalam radius yang dipilih.")
    st.caption(f"Periode data {pd.Timestamp(start):%d-%m-%Y} sampai {pd.Timestamp(end):%d-%m-%Y}. Tahun kalender "
               "pertama dan terakhir tidak penuh, tetapi hitungan memakai tahun yang memiliki bulan tersebut.")

    clat, clon = circle(lat, lon, radius)
    fig = go.Figure(go.Scattermap(lat=clat, lon=clon, mode="lines", line=dict(color=T.BROWN), name="Radius"))
    for jenis in [t for t in T.TYPE_ORDER if t in set(near["jenis"])]:
        g = near[near["jenis"] == jenis]
        fig.add_trace(go.Scattermap(lat=g["lat"], lon=g["lon"], mode="markers", name=jenis, text=g["event_name"],
                                    marker=dict(size=9, color=T.TYPE_COLORS[jenis])))
    fig.add_trace(go.Scattermap(lat=[lat], lon=[lon], mode="markers", name="Lokasi pilihan",
                                marker=dict(size=16, color=T.ORANGE)))
    fig.update_layout(map=dict(style="open-street-map", center=dict(lat=lat, lon=lon),
                               zoom=float(8 - np.log2(radius / 50))), height=500, margin=dict(l=0, r=0, t=0, b=0))
    st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)

    col_a, col_b = st.columns(2)
    per_month = near["from_date"].dt.month.value_counts().reindex(range(1, 13), fill_value=0)
    fig = px.bar(x=[b[:3] for b in NAMA_BULAN], y=per_month.values, title="Jumlah kejadian per bulan kalender",
                 labels={"x": "Bulan", "y": "Jumlah kejadian"})
    fig.update_traces(marker_color=T.ORANGE)
    col_a.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)
    order = T.ALERT_ORDER + ["Tidak diketahui"]
    comp = near["alert"].value_counts().reindex(order, fill_value=0)
    comp = comp[(comp.index != "Tidak diketahui") | (comp > 0)]
    fig = px.bar(x=comp.index, y=comp.values, color=comp.index, title="Komposisi peringatan",
                 color_discrete_map={**T.ALERT_COLORS, "Tidak diketahui": T.ZONE_NOISE},
                 labels={"x": "Peringatan", "y": "Jumlah kejadian"})
    fig.update_layout(showlegend=False)
    col_b.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)

    out = near[["jenis", "event_name", "from_date", "country", "alert", "lat", "lon", "jarak_km"]].copy()
    out.columns = ["Jenis bencana", "Kejadian", "Tanggal", "Negara", "Peringatan", "Latitude", "Longitude",
                   "Jarak (km)"]
    st.subheader("10 kejadian terdekat")
    st.dataframe(out.head(10).round({"Jarak (km)": 1}), hide_index=True, use_container_width=True)
    st.download_button(f"Unduh CSV ({fmt(len(out))} kejadian)", out.to_csv(index=False).encode("utf-8-sig"),
                       "cek_sekitarku.csv", "text/csv")


def page_metode():
    st.header("Alur dan arsitektur pipeline")
    st.graphviz_chart(f"""
    digraph G {{
      rankdir=LR; bgcolor="transparent";
      node [shape=box, style="rounded,filled", fillcolor="{T.PEACH}", color="{T.ORANGE}",
            fontname="Helvetica", fontcolor="{T.BROWN}", penwidth=1.5];
      edge [color="{T.BROWN_MID}"];
      a [label="I. GDACS API\\nGeoJSON"]; b [label="II. Ingestion\\ngdacs_client.py"];
      c [label="III. HDFS\\nraw JSON"]; d [label="IV. Spark ETL\\nspark_etl.py"];
      e [label="V. Hive + MapReduce\\ndw_event, dw_agg_*"];
      f [label="VI. Analytics\\nHDBSCAN · MLlib\\n→ MongoDB"]; g [label="VII. Streamlit\\nDashboard", fillcolor="{T.ORANGE}", fontcolor="white"];
      a -> b -> c -> d -> e -> f -> g;
    }}""", use_container_width=True)
    st.caption("Seluruh pipeline dijalankan oleh run_pipeline.sh dan dikemas dengan Docker Compose.")

    st.write("Data GDACS diambil melalui API, disimpan mentah di HDFS, diolah dengan ETL Spark, lalu diringkas "
             "dengan Hive dan MapReduce. Hasil analitik disimpan dan disajikan melalui Streamlit. Pipeline berjalan "
             "secara batch dengan run_pipeline.sh dan Docker Compose.")

    st.header("Metode analisis tren")
    st.write("Kejadian dikelompokkan menurut jenis bencana dan periode waktu. Grafik tahunan membandingkan "
             "perubahan frekuensi, sedangkan grafik bulanan memperlihatkan polanya. Penanda ▲ menunjukkan bulan "
             "dengan jumlah minimal sebesar rata-rata 12 bulan sebelumnya ditambah 2 standar deviasi.")

    st.header("Clustering geografis (HDBSCAN)")
    st.write("Clustering dilakukan terpisah untuk setiap jenis bencana dengan jarak haversine. Jumlah zona adalah "
             "banyaknya kelompok yang terbentuk. Noise adalah porsi kejadian di luar zona. Silhouette (-1 sampai 1) "
             "menunjukkan keterpisahan zona, dan nilai yang lebih tinggi berarti lebih terpisah.")
    cl = pd.DataFrame(info.get("clustering", {}).get("per_type", []))
    if not cl.empty:
        cl["Jenis bencana"] = cl["event_type"].map(T.TYPE_NAMES)
        tb = cl[["Jenis bencana", "n", "min_cluster_size", "n_clusters", "noise_ratio", "silhouette"]]
        tb.columns = ["Jenis bencana", "Kejadian", "min_cluster_size", "Zona", "Noise", "Silhouette"]
        st.dataframe(tb.style.format({"Noise": "{:.0%}", "Silhouette": "{:.2f}"}, na_rep="-"),
                     hide_index=True, use_container_width=True)
        lo, hi = cl.loc[cl["noise_ratio"].idxmin()], cl.loc[cl["noise_ratio"].idxmax()]
        st.info(f"Porsi Noise terendah terdapat pada {lo['Jenis bencana']} ({lo['noise_ratio']:.0%}) dan tertinggi "
                f"pada {hi['Jenis bencana']} ({hi['noise_ratio']:.0%}). Kualitas pengelompokan tidak seragam "
                "antarjenis sehingga zona perlu dibaca bersama porsi Noise.")

    st.header("Klasifikasi tingkat peringatan")
    sec_model()
    am = D.get("alert_model", {})
    rec = {n: am.get(f"recall_{k}") for k, n in T.ALERT_NAMES.items()}
    rec = {n: v for n, v in rec.items() if v is not None}
    if rec:
        best, worst = max(rec, key=rec.get), min(rec, key=rec.get)
        teks = (f"Recall tertinggi ada pada kelas {best} ({rec[best]:.1%}) dan terendah pada kelas {worst} "
                f"({rec[worst]:.1%}). Akurasi keseluruhan tidak cukup untuk menilai kemampuan model pada tiap kelas.")
        cm = D["alert_confusion"]
        if not cm.empty:
            n = cm.groupby("actual")["count"].sum()
            teks += " Jumlah data uji per kelas: " + ", ".join(
                f"{T.ALERT_NAMES.get(k, k)} {fmt(v)}" for k, v in n.items()) + "."
        st.info(teks)

    st.header("Forecast")
    st.write("Gradient-Boosted Trees (Spark MLlib) memprediksi frekuensi kejadian bulanan tiap jenis dengan fitur "
             "lag dan musim. Model diuji dengan backtest pada 12 bulan terakhir. Rentang prediksi dihitung sebagai "
             "prediksi ± 1,96 × RMSE backtest. Forecast tidak menentukan waktu atau lokasi bencana secara pasti.")
    fm = D["forecast_metrics"].copy()
    fm["jenis"] = fm["event_type"].map(T.TYPE_NAMES)
    mt = fm[["jenis", "mae", "rmse", "mae_naive", "skill_vs_naive"]]
    mt.columns = ["Jenis bencana", "MAE model", "RMSE model", "MAE naive musiman", "Skill vs naive"]
    st.dataframe(mt.style.format({"MAE model": "{:.2f}", "RMSE model": "{:.2f}", "MAE naive musiman": "{:.2f}",
                                  "Skill vs naive": "{:+.0%}"}, na_rep="-"), hide_index=True,
                 use_container_width=True)
    good = fm.loc[fm["skill_vs_naive"] > 0, "jenis"].tolist()
    bad = fm.loc[fm["skill_vs_naive"] <= 0, "jenis"].tolist()
    st.info(f"Skill di atas nol berarti model lebih baik daripada baseline naive musiman. Model mengungguli "
            f"baseline pada: {', '.join(good) or 'tidak ada'}. Model belum mengungguli baseline pada: "
            f"{', '.join(bad) or 'tidak ada'}.")

    st.header("Spark, MapReduce, dan info run")
    b = D.get("benchmark", {})
    col_a, col_b = st.columns(2)
    with col_a, st.container(border=True):
        st.subheader("Spark vs MapReduce")
        res = pd.DataFrame(b.get("results", []))
        if res.empty:
            st.info("Benchmark belum tersedia.")
        else:
            fig = px.bar(res, x="seconds", y="engine", orientation="h", color="engine",
                         color_discrete_map={"Spark": T.ORANGE, "MapReduce": T.BROWN_MID},
                         labels={"seconds": "Waktu (detik)", "engine": ""}, custom_data=["mode"])
            fig.update_traces(texttemplate="%{x:.2f} s", textposition="outside", cliponaxis=False,
                              textfont_color=T.BROWN, hovertemplate="%{y} (%{customdata[0]}): %{x:.2f} s<extra></extra>")
            fig.update_layout(height=230, showlegend=False, xaxis=dict(range=[0, res["seconds"].max() * 1.25]))
            st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)
            if b.get("identical_output"):
                st.markdown("Perbandingan Spark dan MapReduce menunjukkan bahwa keduanya menghasilkan perhitungan "
                            "jumlah kejadian bencana berdasarkan jenis dan bulan yang sama.")
            else:
                st.markdown("Kesamaan hasil Spark dan MapReduce belum dapat dipastikan dari data benchmark.")
            st.caption("Pada data kecil, waktu didominasi overhead start-up JVM/job, bukan komputasi.")
    with col_b, st.container(border=True):
        st.subheader("Info run")
        cl = pd.DataFrame(info.get("clustering", {}).get("per_type", []))
        st.markdown(f"- Mode data: **{'DEMO (sintetis)' if info.get('data_mode') == 'demo' else 'GDACS asli'}**\n"
                    f"- Penyimpanan: **{info.get('storage', '-')}**\n"
                    f"- Jumlah kejadian bersih: **{fmt(info.get('n_events', 0))}**\n"
                    f"- Forecast: **{f_from} – {f_to}**\n"
                    f"- Clustering: {info.get('clustering', {}).get('algorithm', '-')}")
        if not cl.empty:
            cl["Jenis bencana"] = cl["event_type"].map(T.TYPE_NAMES)
            cl = cl[["Jenis bencana", "n", "min_cluster_size", "n_clusters", "noise_ratio", "silhouette"]]
            cl.columns = ["Jenis bencana", "Kejadian", "min_cluster_size", "Zona", "Noise", "Silhouette"]
            st.dataframe(cl.style.format({"Noise": "{:.0%}", "Silhouette": "{:.2f}"}, na_rep="-"),
                         hide_index=True, use_container_width=True)
    st.caption("Waktu eksekusi hanya menggambarkan satu tugas pada data dan lingkungan run ini.")


if page == HASIL:
    if not sel_types:
        st.warning("Pilih minimal satu jenis bencana di sidebar.")
        st.stop()
    f_ev = ev[ev["jenis"].isin(sel_types) & ev["year"].between(*sel_years) & ev["alert"].isin(sel_alert)]
    f_mc = mc[mc["jenis"].isin(sel_types) & mc["date"].dt.year.between(*sel_years)]
    st.markdown("[Ringkasan dan Tren](#ringkasan) · [Peta dan Zona](#peta) · [Alert dan Negara](#alert) · "
                "[Forecast](#forecast)")
    for judul, anchor, render in [("Ringkasan dan Tren", "ringkasan", sec_ringkasan),
                                  ("Peta dan Zona", "peta", sec_peta), ("Alert dan Negara", "alert", sec_alert),
                                  ("Forecast", "forecast", sec_forecast)]:
        st.header(judul, anchor=anchor)
        render()
elif page == SIMULASI:
    page_simulasi()
else:
    page_metode()