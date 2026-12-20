"""Gráficos Plotly. Cada função recebe o contexto (Ctx) e devolve uma Figure."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import analytics as an

UTIL, FDS, ATIP, FER, PARC = "#1f5ea8", "#e08a1e", "#c0392b", "#7a869a", "#b8c0cc"
TXT = "#1d2733"
CAT_COR = {"Dia útil": UTIL, "Fim de semana": FDS, "Dia atípico": ATIP, "Feriado": FER, "Dia parcial": PARC}
PALETA = ["#1f5ea8", "#e08a1e", "#2e9e6b", "#8e5bb5", "#c0392b", "#2aa1b3", "#7a869a", "#b5a02a"]
HORAS = list(range(24))
HORAS_OP = list(range(6, 24))


def _base(f: go.Figure, titulo="", h=380, legenda=True) -> go.Figure:
    f.update_layout(
        template="plotly_white", title=dict(text=titulo, x=0, font=dict(size=15)), height=h,
        margin=dict(l=50, r=20, t=50 if titulo else 20, b=40), font=dict(color=TXT, size=12),
        legend=dict(orientation="h", y=-0.18) if legenda else dict(), showlegend=legenda,
        hoverlabel=dict(font_size=12), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    return f


def _heat(z, x, y, titulo, fmt=".0f", cs="Blues", h=360, zmax=None, colorbar="") -> go.Figure:
    f = go.Figure(
        go.Heatmap(z=z, x=x, y=y, colorscale=cs, zmax=zmax, xgap=2, ygap=2, texttemplate="%{z:" + fmt + "}",
                   textfont=dict(size=10), colorbar=dict(title=colorbar),
                   hovertemplate="%{y} · %{x}h<br>%{z:" + fmt + "}<extra></extra>")
    )
    f.update_yaxes(autorange="reversed", type="category")
    f.update_xaxes(dtick=1, title="hora do dia", type="category")
    return _base(f, titulo, h, legenda=False)


def vazio(msg="Sem dados para os filtros escolhidos") -> go.Figure:
    f = go.Figure()
    f.add_annotation(text=msg, showarrow=False, font=dict(size=14, color="#667085"))
    f.update_xaxes(visible=False)
    f.update_yaxes(visible=False)
    return _base(f, h=240, legenda=False)


# ----------------------------------------------------------------- visão geral
def fig_diario(c: an.Ctx) -> go.Figure:
    d = c.daily
    f = go.Figure()
    for cat, cor in CAT_COR.items():
        g = d[d["categoria"] == cat]
        if g.empty:
            continue
        f.add_bar(x=g["data"], y=g["volume"], name=cat, marker_color=cor,
                  customdata=np.stack([g["rotulo"], g["feriado"].fillna(""), g["z"].round(1).fillna(0)], axis=-1),
                  hovertemplate="%{customdata[0]}<br><b>%{y}</b> atendimentos<br>%{customdata[1]}<extra>" + cat + "</extra>")
    f.add_scatter(x=d["data"], y=d["volume"].rolling(7, min_periods=4).mean(), name="Média móvel 7 dias",
                  line=dict(color=TXT, width=2), hovertemplate="MM7: %{y:.0f}<extra></extra>")
    top = d.nlargest(3, "volume")
    for _, r in top.iterrows():
        f.add_annotation(x=r["data"], y=r["volume"], text=f"{int(r['volume'])}", showarrow=False, yshift=10, font=dict(size=11))
    f.update_yaxes(title="atendimentos/dia")
    f.update_layout(bargap=0.15)
    return _base(f, "Volume por dia", 400)


def fig_semanal(c: an.Ctx) -> go.Figure:
    w = c.daily.pipe(an.semanal)
    f = go.Figure()
    f.add_bar(x=w["semana"], y=w["util"], name="Dias úteis", marker_color=UTIL)
    f.add_bar(x=w["semana"], y=w["fds"], name="Fim de semana", marker_color=FDS)
    for _, r in w.iterrows():
        f.add_annotation(x=r["semana"], y=r["volume"], yshift=10, showarrow=False,
                         text=f"{int(r['volume']):,}".replace(",", ".") + ("" if r["completa"] else "*"), font=dict(size=11))
    f.update_layout(barmode="stack")
    f.update_xaxes(title="semana (início na segunda)", tickformat="%d/%m")
    f.update_yaxes(title="atendimentos/semana")
    return _base(f, "Volume por semana (* semana incompleta)", 340)


def fig_media_hora_tipo(c: an.Ctx) -> go.Figure:
    cdh = an.contagem_dia_hora(c.df, c.validos)
    u, fs = an.perfil_util_fds(cdh)
    f = go.Figure()
    for nome, g, cor in (("Dia útil", u, UTIL), ("Fim de semana", fs, FDS)):
        if g.empty:
            continue
        f.add_scatter(x=HORAS, y=g.mean(), name=nome, mode="lines+markers", line=dict(color=cor, width=2.5),
                      hovertemplate=f"{nome} %{{x}}h: %{{y:.1f}}/h<extra></extra>")
        f.add_scatter(x=HORAS + HORAS[::-1], y=list(g.quantile(0.75)) + list(g.quantile(0.25))[::-1], fill="toself",
                      line=dict(width=0), fillcolor="rgba(0,0,0,0.06)",
                      hoverinfo="skip", showlegend=False)
    f.update_xaxes(dtick=2, title="hora do dia")
    f.update_yaxes(title="atendimentos por hora (média/dia)")
    return _base(f, "Perfil intrahora: dia útil x fim de semana (faixa = P25–P75)", 380)


# ----------------------------------------------------------------- dia da semana
def fig_box_dow(c: an.Ctx) -> go.Figure:
    dv = c.dv
    f = go.Figure()
    for i, n in enumerate(an.DOW_NOMES):
        g = dv[dv["dow"] == i]
        f.add_box(y=g["volume"], x=[n] * len(g), name=n, marker_color=FDS if i >= 5 else UTIL, boxpoints="all",
                  jitter=0.4, pointpos=0, text=g["rotulo"], hovertemplate="%{text}: %{y}<extra></extra>", showlegend=False)
    f.update_yaxes(title="atendimentos/dia")
    return _base(f, "Distribuição do volume diário por dia da semana (cada ponto = um dia)", 400, legenda=False)


def fig_media_mediana_dow(c: an.Ctx) -> go.Figure:
    dv = c.dv
    g = dv.groupby("dow")["volume"].agg(["mean", "median", "max"]).reindex(range(7))
    f = go.Figure()
    f.add_bar(x=an.DOW_NOMES, y=g["mean"], name="Média", marker_color=[FDS if i >= 5 else UTIL for i in range(7)],
              text=g["mean"].round(0), textposition="outside")
    f.add_scatter(x=an.DOW_NOMES, y=g["median"], name="Mediana", mode="markers", marker=dict(color=TXT, size=10, symbol="diamond"))
    f.update_yaxes(title="atendimentos/dia")
    return _base(f, "Média (barra) e mediana (losango) por dia da semana", 360)


def fig_razao_semanal(c: an.Ctx) -> go.Figure:
    d = c.dv.copy()
    d["semana"] = d["data"] - pd.to_timedelta(d["dow"], unit="D")
    g = d.groupby(["semana", "fds"])["volume"].mean().unstack()
    if True not in g.columns or False not in g.columns:
        return vazio("Sem semanas com dia útil e fim de semana")
    g = g.dropna()
    r = (g[True] / g[False]).rename("razao")
    f = go.Figure(go.Bar(x=r.index, y=r * 100, marker_color=[ATIP if v >= 1 else FDS for v in r],
                         text=[f"{v*100:.0f}%" for v in r], textposition="outside",
                         hovertemplate="semana de %{x|%d/%m}: FDS = %{y:.0f}% do dia útil<extra></extra>"))
    f.add_hline(y=100, line_dash="dash", line_color="#667085", annotation_text="igual ao dia útil")
    f.update_yaxes(title="média FDS ÷ média dia útil (%)")
    f.update_xaxes(tickformat="%d/%m", title="semana")
    return _base(f, "Quanto o fim de semana representa do dia útil, semana a semana", 340, legenda=False)


# ----------------------------------------------------------------- intrahora
def fig_heat_dow_hora(c: an.Ctx, modo="media") -> go.Figure:
    cdh = an.contagem_dia_hora(c.df, c.validos)
    if cdh.empty:
        return vazio()
    g = an.grade_dow_hora(cdh)
    if modo == "share":
        g = g.div(g.sum(axis=1), axis=0) * 100
        return _heat(g.to_numpy(), HORAS, an.DOW_NOMES, "Distribuição % do volume do dia por hora", ".1f", colorbar="%")
    return _heat(g.to_numpy(), HORAS, an.DOW_NOMES, "Média de atendimentos por hora (dia da semana × hora)", ".0f", colorbar="atend./h")


def fig_heat_data_hora(c: an.Ctx) -> go.Figure:
    cdh = an.contagem_dia_hora(c.df, c.daily["data"])
    rot = c.daily.set_index("data")["rotulo"]
    f = go.Figure(go.Heatmap(z=cdh.to_numpy(), x=HORAS, y=[rot[d] for d in cdh.index], colorscale="Blues", xgap=1, ygap=1,
                             colorbar=dict(title="atend."), hovertemplate="%{y} · %{x}h<br>%{z} atendimentos<extra></extra>"))
    f.update_yaxes(autorange="reversed", type="category", tickfont=dict(size=9))
    f.update_xaxes(dtick=1, title="hora do dia", type="category")
    return _base(f, "Cada dia × cada hora (inclui dias atípicos)", max(420, 14 * len(cdh) + 90), legenda=False)


def fig_faixas(c: an.Ctx) -> go.Figure:
    cdh = an.contagem_dia_hora(c.df, c.validos)
    u, fs = an.perfil_util_fds(cdh)
    f = go.Figure()
    for nome, g, cor in (("Dia útil", u, UTIL), ("Fim de semana", fs, FDS)):
        if g.empty:
            continue
        s = an.faixas(g)
        f.add_bar(x=s.index, y=s * 100, name=nome, marker_color=cor, text=[f"{v*100:.0f}%" for v in s], textposition="outside")
    f.update_yaxes(title="% do volume")
    return _base(f, "Participação por faixa do dia", 340)


def fig_quarto(c: an.Ctx, n=15) -> go.Figure:
    t = c.df.groupby("quarto").size().nlargest(n).sort_values()
    f = go.Figure(go.Bar(x=t.values, y=[q.strftime("%d/%m %a %Hh%M").replace("Mon", "Seg") for q in t.index], orientation="h", marker_color=ATIP))
    f.update_xaxes(title="atendimentos em 15 min")
    return _base(f, f"Maiores picos em janelas de 15 minutos (top {n})", 420, legenda=False)


# ----------------------------------------------------------------- picos
def fig_top_dias(c: an.Ctx, n=15) -> go.Figure:
    t = c.daily.nlargest(n, "volume").sort_values("volume")
    f = go.Figure(go.Bar(x=t["volume"], y=t["rotulo"], orientation="h", marker_color=[CAT_COR[k] for k in t["categoria"]],
                         text=t["volume"], textposition="outside"))
    f.update_xaxes(title="atendimentos")
    return _base(f, f"Top {n} dias de maior volume", 440, legenda=False)


def fig_top_dia_hora(c: an.Ctx, n=15) -> go.Figure:
    t = c.df.groupby(["data", "hora"]).size().nlargest(n).sort_values().reset_index(name="v")
    rot = [f"{d:%d/%m} {an.DOW_NOMES[d.day_of_week]} {h:02d}h" for d, h in zip(t["data"], t["hora"])]
    f = go.Figure(go.Bar(x=t["v"], y=rot, orientation="h", marker_color=ATIP, text=t["v"], textposition="outside"))
    f.update_xaxes(title="atendimentos na hora")
    return _base(f, f"Top {n} combinações dia × hora", 440, legenda=False)


def fig_hora_total(c: an.Ctx) -> go.Figure:
    t = c.df.groupby("hora").size().reindex(HORAS, fill_value=0)
    top = t.nlargest(3).index
    f = go.Figure(go.Bar(x=HORAS, y=t.values, marker_color=[ATIP if h in top else UTIL for h in HORAS]))
    f.update_xaxes(dtick=1, title="hora do dia")
    f.update_yaxes(title="atendimentos no período")
    return _base(f, "Volume total por hora do dia (top 3 horas em vermelho)", 340, legenda=False)


def fig_pareto_horas(c: an.Ctx) -> go.Figure:
    t = c.df.groupby(["data", "hora"]).size().sort_values(ascending=False)
    if t.empty:
        return vazio()
    cum = t.cumsum() / t.sum() * 100
    x = np.arange(1, len(t) + 1) / len(c.daily) / 24 * 100  # % das horas do período
    f = go.Figure(go.Scatter(x=x, y=cum.values, mode="lines", line=dict(color=UTIL, width=2.5), fill="tozeroy", fillcolor="rgba(31,94,168,.08)"))
    for p in (5, 10, 20):
        v = float(np.interp(p, x, cum.values))
        f.add_annotation(x=p, y=v, text=f"{p}% das horas = {v:.0f}% do volume", showarrow=True, arrowhead=2, ax=70, ay=30, font=dict(size=11))
    f.update_xaxes(title="% das horas do período (da mais cheia p/ a mais vazia)", range=[0, 60])
    f.update_yaxes(title="% acumulado do volume", range=[0, 102])
    return _base(f, "Concentração do volume (Pareto de horas)", 360, legenda=False)


# ----------------------------------------------------------------- canais
def fig_canal_dia(c: an.Ctx) -> go.Figure:
    d = c.df.groupby(["data", "canal"]).size().unstack(fill_value=0).reindex(c.daily["data"], fill_value=0)
    f = go.Figure()
    for i, col in enumerate(d.columns):
        f.add_bar(x=d.index, y=d[col], name=col, marker_color=PALETA[i % len(PALETA)])
    f.update_layout(barmode="stack", bargap=0.15)
    return _base(f, "Volume diário por canal", 360)


def fig_canal_dow(c: an.Ctx) -> go.Figure:
    dv = c.dv
    d = c.df_v.groupby(["data", "canal"]).size().unstack(fill_value=0).reindex(dv["data"], fill_value=0)
    d["dow"] = d.index.day_of_week
    m = d.groupby("dow").mean().reindex(range(7))
    f = go.Figure()
    for i, col in enumerate([x for x in m.columns]):
        f.add_bar(x=an.DOW_NOMES, y=m[col], name=col, marker_color=PALETA[i % len(PALETA)])
    f.update_layout(barmode="stack")
    f.update_yaxes(title="média atend./dia")
    return _base(f, "Média diária por canal e dia da semana", 360)


def fig_canal_hora(c: an.Ctx) -> go.Figure:
    d = c.df_v.groupby(["hora", "canal"]).size().unstack(fill_value=0).reindex(HORAS, fill_value=0)
    n = max(len(c.validos), 1)
    f = go.Figure()
    for i, col in enumerate(d.columns):
        f.add_scatter(x=HORAS, y=d[col] / n, name=col, mode="lines+markers", line=dict(color=PALETA[i % len(PALETA)], width=2))
    f.update_xaxes(dtick=2, title="hora do dia")
    f.update_yaxes(title="média atend./hora (todos os dias válidos)")
    return _base(f, "Perfil intrahora por canal", 360)


def fig_origem_hora(c: an.Ctx) -> go.Figure:
    d = c.df_v.groupby(["hora", "aberto_por"]).size().unstack(fill_value=0).reindex(HORAS, fill_value=0)
    f = go.Figure()
    for i, col in enumerate(d.columns):
        f.add_bar(x=HORAS, y=d[col], name={"Contato": "Receptivo (cliente abriu)", "Atendente": "Ativo (atendente abriu)"}.get(col, col),
                  marker_color=PALETA[i % len(PALETA)])
    f.update_layout(barmode="stack")
    f.update_xaxes(dtick=1, title="hora do dia")
    return _base(f, "Quem abriu o atendimento, por hora (receptivo x ativo)", 340)


def fig_sem_atendente(c: an.Ctx) -> go.Figure:
    d = c.df.assign(sem=c.df["atendente"] == an.SEM_ATENDENTE).groupby("canal")["sem"].agg(["sum", "size"])
    d["pct"] = d["sum"] / d["size"] * 100
    f = go.Figure(go.Bar(x=d.index, y=d["pct"], marker_color=ATIP, text=[f"{int(s)} de {int(n)}" for s, n in zip(d["sum"], d["size"])], textposition="outside"))
    f.update_yaxes(title="% sem atendente")
    return _base(f, "Atendimentos sem atendente por canal (abandono/IVR/bot)", 320, legenda=False)


# ----------------------------------------------------------------- motivos
def _top_motivos(c: an.Ctx, n=12):
    return c.df.loc[c.df["motivo"] != an.SEM_MOTIVO, "motivo"].value_counts().head(n).index.tolist()


def fig_motivos(c: an.Ctx, n=15) -> go.Figure:
    t = c.df["motivo"].value_counts().head(n).sort_values()
    f = go.Figure(go.Bar(x=t.values, y=t.index, orientation="h", marker_color=[FER if k == an.SEM_MOTIVO else UTIL for k in t.index],
                         text=t.values, textposition="outside"))
    f.update_xaxes(title="atendimentos")
    return _base(f, f"Principais motivos (último motivo registrado) — top {n}", 480, legenda=False)


def fig_motivos_dow(c: an.Ctx) -> go.Figure:
    top = _top_motivos(c)
    d = c.df_v[c.df_v["motivo"].isin(top)]
    if d.empty:
        return vazio()
    ndias = c.dv.groupby("dow").size().reindex(range(7))
    t = d.groupby(["motivo", "dow"]).size().unstack(fill_value=0).reindex(index=top, columns=range(7), fill_value=0)
    t = t.div(ndias, axis=1)
    idx = t.div(t.mean(axis=1), axis=0)  # 1,0 = média do próprio motivo
    f = go.Figure(go.Heatmap(z=idx.to_numpy(), x=an.DOW_NOMES, y=top, colorscale="RdBu_r", zmid=1, zmin=0, zmax=2.5, xgap=2, ygap=2,
                             customdata=t.to_numpy(), texttemplate="%{customdata:.1f}", colorbar=dict(title="índice"),
                             hovertemplate="%{y} · %{x}<br>%{customdata:.1f} atend./dia<br>índice %{z:.2f}<extra></extra>"))
    f.update_yaxes(autorange="reversed")
    return _base(f, "Motivos por dia da semana (texto = média/dia; cor = índice vs. média do próprio motivo)", 460, legenda=False)


def fig_motivos_semana(c: an.Ctx) -> go.Figure:
    top = _top_motivos(c, 6)
    d = c.df[c.df["motivo"].isin(top)].groupby(["semana", "motivo"]).size().unstack(fill_value=0)
    f = go.Figure()
    for i, m in enumerate(top):
        if m in d:
            f.add_scatter(x=d.index, y=d[m], name=m, mode="lines+markers", line=dict(color=PALETA[i % len(PALETA)]))
    f.update_xaxes(tickformat="%d/%m", title="semana")
    return _base(f, "Evolução semanal dos 6 principais motivos", 360)


def fig_motivos_atipico(c: an.Ctx) -> go.Figure:
    at = c.daily.loc[c.daily["atipico"], "data"]
    if at.empty:
        return vazio("Nenhum dia atípico no período filtrado")
    a = c.df[c.df["data"].isin(at)]["motivo"].value_counts(normalize=True)
    b = c.df_v["motivo"].value_counts(normalize=True)
    t = pd.DataFrame({"atipico": a, "normal": b}).fillna(0)
    t["dif"] = (t["atipico"] - t["normal"]) * 100
    t = t.reindex(t["dif"].abs().sort_values(ascending=False).index).head(12).sort_values("dif")
    f = go.Figure(go.Bar(x=t["dif"], y=t.index, orientation="h", marker_color=[ATIP if v > 0 else UTIL for v in t["dif"]],
                         text=[f"{v:+.1f} p.p." for v in t["dif"]], textposition="outside"))
    f.update_xaxes(title="diferença de participação (pontos percentuais)")
    return _base(f, "O que explica os dias atípicos? Motivos acima/abaixo do normal", 440, legenda=False)


# ----------------------------------------------------------------- análise de um dia
def fig_dia_curva(c: an.Ctx, dia: pd.Timestamp) -> go.Figure:
    cdh_all = an.contagem_dia_hora(c.df, c.daily["data"])
    if dia not in cdh_all.index:
        return vazio()
    dow = dia.day_of_week
    ref = an.contagem_dia_hora(c.df, [d for d in c.validos if d.day_of_week == dow and d != dia])
    f = go.Figure()
    if not ref.empty:
        f.add_scatter(x=HORAS + HORAS[::-1], y=list(ref.quantile(0.75)) + list(ref.quantile(0.25))[::-1], fill="toself",
                      line=dict(width=0), fillcolor="rgba(0,0,0,0.08)", name="P25–P75 do mesmo dia da semana", hoverinfo="skip")
        f.add_scatter(x=HORAS, y=ref.median(), name=f"Mediana ({an.DOW_NOMES[dow]})", line=dict(color="#667085", dash="dash"))
    f.add_scatter(x=HORAS, y=cdh_all.loc[dia], name=f"{dia:%d/%m}", mode="lines+markers", line=dict(color=ATIP, width=3))
    f.update_xaxes(dtick=1, title="hora do dia")
    f.update_yaxes(title="atendimentos por hora")
    return _base(f, f"Curva intrahora de {dia:%d/%m/%Y} ({an.DOW_NOMES[dow]}) vs. normal", 380)


def fig_dia_motivos(c: an.Ctx, dia: pd.Timestamp) -> go.Figure:
    a = c.df[c.df["data"] == dia]["motivo"].value_counts(normalize=True).head(10)
    b = c.df_v["motivo"].value_counts(normalize=True)
    f = go.Figure()
    f.add_bar(y=a.index[::-1], x=a.values[::-1] * 100, orientation="h", name=f"{dia:%d/%m}", marker_color=ATIP)
    f.add_bar(y=a.index[::-1], x=[b.get(k, 0) * 100 for k in a.index[::-1]], orientation="h", name="Média dos dias válidos", marker_color="#b8c0cc")
    f.update_layout(barmode="group")
    f.update_xaxes(title="% do volume")
    return _base(f, "Motivos do dia x motivos normais", 420)


def fig_dia_canal(c: an.Ctx, dia: pd.Timestamp) -> go.Figure:
    a = c.df[c.df["data"] == dia]["canal"].value_counts(normalize=True) * 100
    b = c.df_v["canal"].value_counts(normalize=True) * 100
    cs = sorted(set(a.index) | set(b.index))
    f = go.Figure()
    f.add_bar(x=cs, y=[a.get(k, 0) for k in cs], name=f"{dia:%d/%m}", marker_color=ATIP)
    f.add_bar(x=cs, y=[b.get(k, 0) for k in cs], name="Média dos dias válidos", marker_color="#b8c0cc")
    f.update_yaxes(title="% do volume")
    return _base(f, "Mix de canais do dia x normal", 340)


# ----------------------------------------------------------------- capacidade
def fig_simultaneos(c: an.Ctx, occ: pd.Series, q: float) -> go.Figure:
    piv = an.simultaneos_dia_hora(occ, c.validos)
    g = an.grade_dow_hora(piv, q)[HORAS_OP]
    return _heat(g.to_numpy(), HORAS_OP, an.DOW_NOMES, f"Atendimentos simultâneos (P{int(q*100)} da média na hora)", ".0f", "Oranges", colorbar="simult.")


def fig_necessarios(c: an.Ctx, occ: pd.Series, q: float, cap: float) -> go.Figure:
    piv = an.simultaneos_dia_hora(occ, c.validos)
    g = np.ceil(an.grade_dow_hora(piv, q)[HORAS_OP] / cap)
    return _heat(g.to_numpy(), HORAS_OP, an.DOW_NOMES, f"Atendentes necessários (P{int(q*100)} ÷ {cap:g} simultâneos por atendente)", ".0f", "Greens", colorbar="atend.")


def fig_real_vs_necessario(c: an.Ctx, occ: pd.Series, q: float, cap: float) -> go.Figure:
    piv = an.simultaneos_dia_hora(occ, c.validos)
    ag = an.atendentes_dia_hora(c.df, c.validos)
    f = go.Figure()
    for nome, mask, cor in (("Dia útil", piv.index.day_of_week < 5, UTIL), ("Fim de semana", piv.index.day_of_week >= 5, FDS)):
        if mask.sum() == 0:
            continue
        nec = np.ceil(piv[mask].quantile(q) / cap)
        f.add_scatter(x=HORAS_OP, y=nec[HORAS_OP], name=f"Necessário — {nome}", line=dict(color=cor, dash="dash", width=2))
        f.add_scatter(x=HORAS_OP, y=ag[mask].mean()[HORAS_OP], name=f"Presentes (proxy) — {nome}", line=dict(color=cor, width=3))
    f.update_xaxes(dtick=1, title="hora do dia")
    f.update_yaxes(title="atendentes")
    return _base(f, "Atendentes presentes (proxy) x necessários", 380)


def fig_espera_hora(c: an.Ctx, sla: float) -> go.Figure:
    d = c.df.dropna(subset=["espera_min"])
    g = d.groupby("hora")["espera_min"]
    f = go.Figure()
    f.add_bar(x=HORAS, y=(g.apply(lambda s: (s > sla).mean()) * 100).reindex(HORAS), name=f"% com espera > {sla:g} min", marker_color=ATIP, opacity=0.8)
    f.add_scatter(x=HORAS, y=g.mean().reindex(HORAS), name="Espera média (min)", yaxis="y2", line=dict(color=TXT, width=2))
    f.add_scatter(x=HORAS, y=g.quantile(0.9).reindex(HORAS), name="Espera P90 (min)", yaxis="y2", line=dict(color=UTIL, dash="dash"))
    f.update_layout(yaxis=dict(title="% acima do SLA"), yaxis2=dict(title="minutos", overlaying="y", side="right", showgrid=False))
    f.update_xaxes(dtick=1, title="hora de abertura")
    return _base(f, "Tempo de espera por hora (barras e linhas em eixos distintos)", 380)


def fig_tma_hora(c: an.Ctx) -> go.Figure:
    d = c.df.dropna(subset=["tma_min"])
    g = d.groupby("hora")["tma_min"]
    f = go.Figure()
    f.add_scatter(x=HORAS, y=g.median().reindex(HORAS), name="Mediana", line=dict(color=UTIL, width=2.5))
    f.add_scatter(x=HORAS, y=g.quantile(0.9).reindex(HORAS), name="P90", line=dict(color=FDS, dash="dash"))
    f.update_xaxes(dtick=1, title="hora de abertura")
    f.update_yaxes(title="minutos em atendimento")
    return _base(f, "Tempo em atendimento (TMA) por hora", 340)


# ----------------------------------------------------------------- atendentes
def fig_atendentes(c: an.Ctx) -> go.Figure:
    t = c.df[c.df["atendente"] != an.SEM_ATENDENTE]["atendente"].value_counts().head(20).sort_values()
    f = go.Figure(go.Bar(x=t.values, y=t.index, orientation="h", marker_color=UTIL, text=t.values, textposition="outside"))
    f.update_xaxes(title="atendimentos")
    return _base(f, "Volume por atendente (top 20)", 520, legenda=False)


def fig_atendente_hora(c: an.Ctx) -> go.Figure:
    d = c.df[c.df["atendente"] != an.SEM_ATENDENTE]
    top = d["atendente"].value_counts().head(15).index
    t = d[d["atendente"].isin(top)].groupby(["atendente", "hora"]).size().unstack(fill_value=0).reindex(index=top, columns=HORAS, fill_value=0)
    t = t.div(t.sum(axis=1), axis=0) * 100
    return _heat(t.to_numpy(), HORAS, list(top), "Em que horas cada atendente recebe atendimentos (% do próprio volume)", ".0f", h=480, colorbar="%")


def fig_atendente_dow(c: an.Ctx) -> go.Figure:
    d = c.df[c.df["atendente"] != an.SEM_ATENDENTE]
    top = d["atendente"].value_counts().head(15).index
    t = d[d["atendente"].isin(top)].groupby(["atendente", "dow"]).size().unstack(fill_value=0).reindex(index=top, columns=range(7), fill_value=0)
    f = go.Figure(go.Heatmap(z=t.to_numpy(), x=an.DOW_NOMES, y=list(top), colorscale="Blues", xgap=2, ygap=2, texttemplate="%{z}", colorbar=dict(title="atend.")))
    f.update_yaxes(autorange="reversed")
    return _base(f, "Atendimentos por atendente e dia da semana (total no período)", 480, legenda=False)


# ----------------------------------------------------------------- clientes
def fig_freq_clientes(c: an.Ctx) -> go.Figure:
    n = c.df.dropna(subset=["cliente_id"]).groupby("cliente_id").size()
    faixas = pd.cut(n, [0, 1, 3, 10, 10**6], labels=["1 contato", "2–3 contatos", "4–10 contatos", "11+ contatos"])
    clientes = faixas.value_counts().reindex(faixas.cat.categories)
    volume = n.groupby(faixas, observed=False).sum().reindex(faixas.cat.categories)
    f = go.Figure()
    f.add_bar(x=clientes.index, y=clientes.values / clientes.sum() * 100, name="% dos clientes", marker_color=UTIL,
              text=[f"{v:,}".replace(",", ".") for v in clientes.values], textposition="outside")
    f.add_bar(x=volume.index, y=volume.values / volume.sum() * 100, name="% do volume", marker_color=FDS,
              text=[f"{int(v):,}".replace(",", ".") for v in volume.values], textposition="outside")
    f.update_yaxes(title="%")
    return _base(f, "Recorrência: quantos clientes e quanto do volume cada faixa gera", 360)


def fig_gap_reabertura(c: an.Ctx) -> go.Figure:
    r = an.reaberturas(c.df)
    g = r["gap_h"].dropna()
    if g.empty:
        return vazio()
    cortes = [0, 1, 24, 72, 168, 720, 10**6]
    rot = ["≤ 1 h", "1–24 h", "1–3 dias", "3–7 dias", "7–30 dias", "> 30 dias"]
    t = pd.cut(g, cortes, labels=rot, include_lowest=True).value_counts().reindex(rot)
    f = go.Figure(go.Bar(x=rot, y=t.values, marker_color=[ATIP, ATIP, FDS, FDS, UTIL, UTIL],
                         text=[f"{v/t.sum()*100:.0f}%" for v in t.values], textposition="outside"))
    f.update_yaxes(title="reaberturas")
    return _base(f, "Tempo até o cliente voltar a abrir atendimento (clientes identificados)", 340, legenda=False)


def fig_msgs_hora(c: an.Ctx) -> go.Figure:
    g = c.df.groupby("hora")[["msgs_env", "msgs_rec"]].sum().reindex(HORAS, fill_value=0)
    f = go.Figure()
    f.add_bar(x=HORAS, y=g["msgs_rec"], name="Recebidas (cliente)", marker_color=UTIL)
    f.add_bar(x=HORAS, y=g["msgs_env"], name="Enviadas (atendente/bot)", marker_color=FDS)
    f.update_layout(barmode="group")
    f.update_xaxes(dtick=1, title="hora de abertura do atendimento")
    return _base(f, "Volume de mensagens por hora (carga além da quantidade de atendimentos)", 340)


# ----------------------------------------------------------------- previsão
def fig_previsao(c: an.Ctx, prev: pd.DataFrame) -> go.Figure:
    d = c.daily.tail(28)
    f = go.Figure()
    f.add_bar(x=d["data"], y=d["volume"], name="Realizado", marker_color=[CAT_COR[k] for k in d["categoria"]])
    if not prev.empty:
        f.add_scatter(x=prev["data"], y=prev["p80"], name="Previsto P80", mode="lines+markers", line=dict(color=ATIP, dash="dot"))
        f.add_scatter(x=prev["data"], y=prev["previsto"], name="Previsto (mediana)", mode="lines+markers", line=dict(color=TXT, width=2.5),
                      customdata=prev["feriado"].fillna(""), hovertemplate="%{x|%d/%m}: %{y:.0f} %{customdata}<extra></extra>")
        for _, r in prev[prev["feriado"].notna()].iterrows():
            f.add_annotation(x=r["data"], y=r["previsto"], text=f"feriado: {r['feriado']}<br>(esperado menor)", showarrow=True, ay=-50, font=dict(size=10, color=ATIP))
    f.update_yaxes(title="atendimentos/dia")
    return _base(f, "Realizado (últimos 28 dias) e previsão sazonal", 400)


def fig_previsao_horas(prev: pd.DataFrame, cdh: pd.DataFrame, dias=7) -> go.Figure:
    if prev.empty or cdh.empty:
        return vazio()
    share = an.grade_dow_hora(cdh)
    share = share.div(share.sum(axis=1), axis=0)
    p = prev.head(dias)
    z = np.array([share.loc[r["data"].day_of_week].to_numpy() * r["previsto"] for _, r in p.iterrows()])[:, HORAS_OP[0]:]
    y = [f"{r['data']:%d/%m} {r['dow_nome']}" for _, r in p.iterrows()]
    return _heat(z, HORAS_OP, y, "Previsão por hora (mediana diária × perfil do dia da semana)", ".0f", "Blues", 340, colorbar="atend./h")
