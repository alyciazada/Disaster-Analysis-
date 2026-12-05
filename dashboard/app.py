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

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("## 🌏 Disaster Analytics")
    st.caption("Analisis Big Data untuk Pemantauan dan Pemetaan Bencana Global")
    sel_types = st.multiselect("Jenis bencana", types_present, default=types_present)
    y_min, y_max = int(ev["year"].min()), int(ev["year"].max())
    sel_years = st.slider("Rentang tahun", y_min, y_max, (y_min, y_max))
    sel_alert = st.multiselect("Tingkat peringatan", T.ALERT_ORDER, default=T.ALERT_ORDER)
    st.divider()
    st.caption(f"Sumber data dashboard: **{D['_source']}**")
    st.caption(f"Histori: {info.get('hist_start', '-')} s/d {info.get('hist_end', '-')}")
    st.caption(f"Diperbarui: {info.get('generated_at', '-')}")

if not sel_types:
    st.warning("Pilih minimal satu jenis bencana di sidebar.")
    st.stop()
f_ev = ev[ev["jenis"].isin(sel_types) & ev["year"].between(*sel_years) & ev["alert"].isin(sel_alert)]
f_mc = mc[mc["jenis"].isin(sel_types) & mc["date"].dt.year.between(*sel_years)]

# ------------------------------------------------------------------ header
st.markdown('<span class="pill">Dashboard Interaktif</span>', unsafe_allow_html=True)
st.markdown('<div class="hero-title">Disaster Analytics</div>', unsafe_allow_html=True)
st.markdown('<div class="hero-sub">Pemantauan, pemetaan, dan prediksi frekuensi kejadian bencana global '
            'berdasarkan data GDACS</div>', unsafe_allow_html=True)
if info.get("data_mode") == "demo":
    st.markdown('<div class="demo">⚠️ MODE DEMO — data yang tampil adalah data SINTETIS untuk uji coba, '
                'bukan data GDACS asli. Jalankan pipeline dengan data hasil gdacs_client.py untuk hasil sebenarnya.</div>',
                unsafe_allow_html=True)

tab1, tab2, tab3, tab4, tab5 = st.tabs(["📈 Ringkasan & Tren", "🗺️ Peta & Zona",
                                        "🚨 Alert & Negara", "🔮 Forecast", "⚙️ Pipeline"])


def fmt(n):
    return f"{n:,.0f}".replace(",", ".")


def color_map():
    return {k: v for k, v in T.TYPE_COLORS.items()}


# ================================================================== TAB 1
with tab1:
    inc = f_mc[f_mc["is_increase"] == True]  # noqa: E712
    top_type = f_ev["jenis"].value_counts()
    top_country = f_ev.loc[~f_ev["country_main"].str.startswith("Laut"), "country_main"].value_counts()
    red_share = (f_ev["alert"] == "Merah").mean() if len(f_ev) else 0
    c = st.columns(5)
    c[0].markdown(T.kpi("Total kejadian", fmt(len(f_ev)), f"{sel_years[0]}–{sel_years[1]}"), unsafe_allow_html=True)
    c[1].markdown(T.kpi("Jenis terbanyak", top_type.index[0] if len(top_type) else "-",
                        f"{fmt(top_type.iloc[0])} kejadian" if len(top_type) else ""), unsafe_allow_html=True)
    c[2].markdown(T.kpi("Negara terbanyak", top_country.index[0] if len(top_country) else "-",
                        f"{fmt(top_country.iloc[0])} kejadian" if len(top_country) else ""), unsafe_allow_html=True)
    c[3].markdown(T.kpi("Bulan meningkat", fmt(len(inc)), "lonjakan ≥ 2 SD dari 12 bln sebelumnya"),
                  unsafe_allow_html=True)
    c[4].markdown(T.kpi("Peringatan merah", f"{red_share:.1%}", "dari kejadian terpilih"), unsafe_allow_html=True)
    st.write("")

    with st.container(border=True):
        st.subheader("Kejadian per bulan")
        st.caption("Tiap jenis punya sumbu sendiri agar pola jenis yang jarang tetap terlihat. "
                   "▲ = bulan yang terdeteksi meningkat. (Grafik ini tidak terpengaruh filter peringatan.)")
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

    col_a, col_b = st.columns([3, 2])
    with col_a, st.container(border=True):
        st.subheader("Kejadian per tahun")
        yr = f_ev.groupby(["year", "jenis"]).size().reset_index(name="n")
        fig = px.bar(yr, x="year", y="n", color="jenis", color_discrete_map=color_map(),
                     category_orders={"jenis": T.TYPE_ORDER}, labels={"year": "Tahun", "n": "Jumlah kejadian", "jenis": ""})
        fig.update_traces(marker_line_color=T.WHITE, marker_line_width=2,
                          hovertemplate="%{x} · %{fullData.name}: %{y}<extra></extra>")
        fig.update_layout(height=380, xaxis=dict(dtick=1))
        st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)
    with col_b, st.container(border=True):
        st.subheader("Periode meningkat")
        st.caption("Bulan dengan jumlah kejadian ≥ rata-rata 12 bulan sebelumnya + 2 standar deviasi.")
        tbl = inc.sort_values("date", ascending=False).assign(
            Bulan=lambda d: d["year_month"].map(T.bulan_label))[["jenis", "Bulan", "n", "rolling_mean", "z_score"]]
        tbl.columns = ["Jenis bencana", "Bulan", "Jumlah", "Rata-rata 12 bln", "Skor z"]
        st.dataframe(tbl.round(1), hide_index=True, use_container_width=True, height=330)

# ================================================================== TAB 2
with tab2:
    st.markdown('<div class="note">Zona dibentuk dengan <b>HDBSCAN</b> (jarak haversine di permukaan bumi). '
                'Jumlah zona tidak ditentukan di awal; titik yang tidak masuk zona mana pun ditandai '
                '<b>Noise (tersebar)</b>. Clustering dijalankan terpisah untuk tiap jenis bencana.</div>',
                unsafe_allow_html=True)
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

    k = st.columns(4)
    k[0].markdown(T.kpi("Kejadian di peta", fmt(len(m))), unsafe_allow_html=True)
    k[1].markdown(T.kpi("Jumlah zona", fmt(cl_meta.get("n_clusters", 0)),
                        f"min_cluster_size = {cl_meta.get('min_cluster_size', '-')}"), unsafe_allow_html=True)
    k[2].markdown(T.kpi("Noise", f"{cl_meta.get('noise_ratio', 0):.0%}", "titik tidak masuk zona"), unsafe_allow_html=True)
    sil = cl_meta.get("silhouette")
    k[3].markdown(T.kpi("Silhouette", f"{sil:.2f}" if sil is not None else "-", "tanpa noise, jarak haversine"),
                  unsafe_allow_html=True)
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
        pt = prof.copy()
        pt["Zona"] = pt["zone_label"]
        pt = pt[["Zona", "n_events", "dominant_country", "dominant_share", "center_lat", "center_lon",
                 "radius_km_median", "avg_alert_score", "n_red", "first_year", "last_year"]]
        pt.columns = ["Zona", "Jumlah kejadian", "Negara dominan", "Porsi negara dominan", "Pusat lat",
                      "Pusat lon", "Radius median (km)", "Rata-rata alert (1–3)", "Jumlah merah",
                      "Tahun awal", "Tahun akhir"]
        st.dataframe(pt.style.format({"Porsi negara dominan": "{:.0%}", "Pusat lat": "{:.2f}", "Pusat lon": "{:.2f}",
                                      "Radius median (km)": "{:,.0f}", "Rata-rata alert (1–3)": "{:.2f}"}),
                     hide_index=True, use_container_width=True)

# ================================================================== TAB 3
with tab3:
    a_counts = f_ev["alert"].value_counts()
    k = st.columns(3)
    for i, a in enumerate(T.ALERT_ORDER):
        n = int(a_counts.get(a, 0))
        k[i].markdown(T.kpi(f"Peringatan {a}", fmt(n), f"{n / max(len(f_ev), 1):.1%} dari kejadian"),
                      unsafe_allow_html=True)
    st.write("")
    col_a, col_b = st.columns(2)
    with col_a, st.container(border=True):
        st.subheader("Komposisi peringatan per jenis")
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

# ================================================================== TAB 4
with tab4:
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
    months_back = st.slider("Tampilkan histori (bulan terakhir)", 12, 130, 48, step=6)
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

# ================================================================== TAB 5
with tab5:
    st.subheader("Alur & arsitektur (mode batch)")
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
            same = b.get("identical_output")
            st.markdown(f"Tugas: **{b.get('task', '')}**. Hasil kedua engine identik: "
                        f"**{'Ya ✅' if same else ('Tidak ❌' if same is False else '-')}**")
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
