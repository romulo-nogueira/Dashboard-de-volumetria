"""Dashboard de volumetria de atendimentos (Dash).

Rodar:  python app.py   ->  http://127.0.0.1:8050
Dados:  data/atendimentos.csv  (ou variável de ambiente CSV_PATH)
"""
from __future__ import annotations

import os
from pathlib import Path

import dash
import numpy as np
import pandas as pd
from dash import Input, Output, State, callback_context, dash_table, dcc, html, no_update

import analytics as an
import figures as fg

BASE = Path(__file__).parent
CSV = Path(os.environ.get("CSV_PATH", BASE / "data" / "atendimentos.csv"))

DF = an.load_data(CSV)
PARCIAL = an.dia_parcial(DF)
D_MIN, D_MAX = DF["data"].min(), DF["data"].max()
CANAIS = sorted(DF["canal"].unique())
ORIGENS = sorted(DF["aberto_por"].unique())
CFG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}

app = dash.Dash(__name__, title="Volumetria de Atendimentos", suppress_callback_exceptions=True)
server = app.server  # para gunicorn: gunicorn app:server


# --------------------------------------------------------------------------- helpers de UI
def graph(fig, **kw):
    return dcc.Graph(figure=fig, config=CFG, className="graph", **kw)


def card(children, cls=""):
    return html.Div(children, className=f"card {cls}")


def row(*cols):
    return html.Div([html.Div(c, className="col") for c in cols], className="row")


def kpi(label, valor, sub=""):
    return html.Div([html.Div(label, className="kl"), html.Div(valor, className="kv"), html.Div(sub, className="ks")], className="kpi")


def nota(texto):
    return html.P(texto, className="nota")


def fmt(n, casas=0):
    if n is None or (isinstance(n, float) and np.isnan(n)):
        return "—"
    return f"{n:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def get_ctx(start, end, canais, origens, trat) -> an.Ctx:
    start = start or D_MIN
    end = end or D_MAX
    return an.montar(DF, start, end, canais or [], origens or [], trat or [], PARCIAL)


# --------------------------------------------------------------------------- layout
TABS = [
    ("geral", "Visão geral"), ("dow", "Dia da semana"), ("hora", "Intrahora"), ("picos", "Picos"),
    ("canal", "Canais e origem"), ("motivo", "Motivos"), ("dia", "Análise de um dia"),
    ("cap", "Capacidade e fila"), ("atend", "Atendentes"), ("cli", "Clientes e recorrência"),
    ("prev", "Previsão"), ("qual", "Qualidade dos dados"), ("dados", "Dados / exportar"),
]

app.layout = html.Div(
    [
        dcc.Store(id="theme", storage_type="local"),
        html.Div(
            [
                html.Div(
                    [
                        html.H1("Volumetria de atendimentos"),
                        html.Div(f"Suporte Técnico · {D_MIN:%d/%m/%Y} a {D_MAX:%d/%m/%Y} · volume = atendimentos abertos", className="sub"),
                    ]
                ),
                html.Button("🌙", id="theme-btn", className="theme-btn", title="Alternar modo dia/noite", n_clicks=0),
            ],
            className="top",
        ),
        html.Div(
            [
                html.Div([html.Label("Período"), dcc.DatePickerRange(id="f-data", min_date_allowed=D_MIN, max_date_allowed=D_MAX,
                                                                      start_date=D_MIN, end_date=D_MAX, display_format="DD/MM/YYYY")], className="f"),
                html.Div([html.Label("Canal"), dcc.Dropdown(id="f-canal", options=CANAIS, value=[], multi=True, placeholder="Todos")], className="f w2"),
                html.Div([html.Label("Aberto por"), dcc.Dropdown(id="f-origem", multi=True, placeholder="Todos",
                                                                  options=[{"label": {"Contato": "Cliente (receptivo)", "Atendente": "Atendente (ativo)"}.get(o, o), "value": o} for o in ORIGENS], value=[])], className="f w2"),
                html.Div(
                    [
                        html.Label("Tratamento das médias"),
                        dcc.Checklist(
                            id="f-trat", value=["parcial", "atipico", "feriado"], className="chk",
                            options=[{"label": " excluir dia parcial", "value": "parcial"},
                                     {"label": " excluir dias atípicos", "value": "atipico"},
                                     {"label": " excluir feriados", "value": "feriado"}],
                        ),
                    ],
                    className="f w2",
                ),
            ],
            className="filtros",
        ),
        dcc.Tabs(id="tabs", value="geral", className="tabs", children=[dcc.Tab(label=l, value=v, className="tab", selected_className="tab-sel") for v, l in TABS]),
        dcc.Loading(html.Div(id="tab-content", className="content"), type="dot"),
        html.Div("Tudo aqui é agregado: nomes e telefones de clientes não são exibidos.", className="rodape"),
        dcc.Download(id="download"),
    ],
    className="page",
)

FILTROS = [Input("f-data", "start_date"), Input("f-data", "end_date"), Input("f-canal", "value"), Input("f-origem", "value"), Input("f-trat", "value")]
SKELETON = {"dia", "cap"}


# --------------------------------------------------------------------------- tema dia/noite
app.clientside_callback(
    """function(n, atual) {
        var sistema = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
        var cur = atual || sistema;
        if (!n) { return cur; }
        return cur === 'dark' ? 'light' : 'dark';
    }""",
    Output("theme", "data"), Input("theme-btn", "n_clicks"), State("theme", "data"),
)
app.clientside_callback(
    """function(t) {
        t = t || 'light';
        document.documentElement.setAttribute('data-theme', t);
        return t === 'dark' ? '☀️' : '🌙';
    }""",
    Output("theme-btn", "children"), Input("theme", "data"),
)


# --------------------------------------------------------------------------- abas
def aba_geral(c: an.Ctx):
    dv, d = c.dv, c.daily
    cmp = an.comparar_fds_util(dv)
    pico = d.loc[d["volume"].idxmax()] if len(d) else None
    cdh = an.contagem_dia_hora(c.df, c.validos)
    u, _ = an.perfil_util_fds(cdh)
    hora_pico = int(u.mean().idxmax()) if len(u) else None
    ic = cmp["ic"]
    kpis = [
        kpi("Atendimentos", fmt(len(c.df)), f"{len(d)} dias no período"),
        kpi("Média por dia", fmt(dv["volume"].mean()), f"mediana {fmt(dv['volume'].median())} · dias válidos"),
        kpi("Dia útil x fim de semana", f"{fmt(cmp['media_util'])} x {fmt(cmp['media_fds'])}", "média/dia"),
        kpi("Fim de semana vs útil", f"{fmt((cmp['razao'] - 1) * 100)}%" if not np.isnan(cmp["razao"]) else "—",
            f"IC95% [{fmt((ic[0]-1)*100)}%; {fmt((ic[1]-1)*100)}%]" if not np.isnan(ic[0]) else ""),
        kpi("Maior dia", fmt(pico["volume"]) if pico is not None else "—", pico["rotulo"] if pico is not None else ""),
        kpi("Hora mais forte (dia útil)", f"{hora_pico}h" if hora_pico is not None else "—", f"{fmt(u.mean().max(), 1)} atend./h" if len(u) else ""),
        kpi("Dias atípicos", str(int(d["atipico"].sum())), ", ".join(d.loc[d["atipico"], "rotulo"]) or "nenhum"),
    ]
    veredito = ""
    if not np.isnan(cmp["razao"]):
        if ic[1] < 1:
            veredito = (f"Sim, o fim de semana tem volume menor: em média {fmt(abs(cmp['razao']-1)*100)}% a menos que um dia útil "
                        f"(intervalo de confiança 95% por bootstrap: {fmt(abs(ic[1]-1)*100)}% a {fmt(abs(ic[0]-1)*100)}% a menos; "
                        f"{cmp['n_fds']} dias de fim de semana x {cmp['n_util']} dias úteis).")
        else:
            veredito = "Com os dados e filtros atuais não dá para afirmar que o fim de semana é menor (o intervalo de confiança inclui 100%)."
    return [
        html.Div(kpis, className="kpis"),
        card(html.Div([html.B("Conclusão: "), veredito]), "destaque") if veredito else None,
        card(graph(fg.fig_diario(c))),
        row(card(graph(fg.fig_semanal(c))), card(graph(fg.fig_media_hora_tipo(c)))),
        nota("Barras vermelhas = dias atípicos (acima de 3,5 desvios robustos da mediana do mesmo dia da semana e ≥ 1,5× a mediana). "
             "Atípicos, feriados e o dia parcial ficam fora das médias conforme o filtro 'Tratamento das médias'."),
    ]


def aba_dow(c: an.Ctx):
    dv = c.dv
    g = dv.groupby("dow")["volume"].agg(n="size", media="mean", mediana="median", p80=lambda s: s.quantile(0.8), minimo="min", maximo="max").reindex(range(7))
    g.insert(0, "Dia", an.DOW_NOMES)
    tab = dash_table.DataTable(
        data=g.round(1).to_dict("records"),
        columns=[{"name": n, "id": i} for n, i in [("Dia", "Dia"), ("Nº de dias", "n"), ("Média", "media"), ("Mediana", "mediana"), ("P80", "p80"), ("Mínimo", "minimo"), ("Máximo", "maximo")]],
        style_cell={"textAlign": "right", "padding": "6px 10px", "fontFamily": "system-ui, Segoe UI, sans-serif", "fontSize": "13px"}, style_cell_conditional=[{"if": {"column_id": "Dia"}, "textAlign": "left"}],
        style_header={"fontWeight": "600"},
    )
    return [
        row(card(graph(fg.fig_box_dow(c))), card(graph(fg.fig_media_mediana_dow(c)))),
        row(card(graph(fg.fig_razao_semanal(c))), card([html.H3("Estatísticas por dia da semana (dias válidos)"), tab, nota("P80 é uma boa referência para dimensionar escala.")])),
    ]


def aba_hora(c: an.Ctx):
    return [
        row(card(graph(fg.fig_heat_dow_hora(c, "media"))), card(graph(fg.fig_heat_dow_hora(c, "share")))),
        row(card(graph(fg.fig_media_hora_tipo(c))), card(graph(fg.fig_faixas(c)))),
        card(graph(fg.fig_heat_data_hora(c))),
    ]


def aba_picos(c: an.Ctx):
    at = c.daily[c.daily["atipico"] | (c.daily["z"] > 2)].sort_values("z", ascending=False)
    tab = dash_table.DataTable(
        data=[{"Dia": r["rotulo"], "Volume": int(r["volume"]), "Mediana do dia da semana": fmt(r["mediana_dow"]), "× mediana": fmt(r["razao"], 2), "z robusto": fmt(r["z"], 1),
               "Classificação": "ATÍPICO" if r["atipico"] else "acima do normal"} for _, r in at.iterrows()],
        columns=[{"name": k, "id": k} for k in ["Dia", "Volume", "Mediana do dia da semana", "× mediana", "z robusto", "Classificação"]],
        style_cell={"textAlign": "right", "padding": "6px 10px", "fontFamily": "system-ui, Segoe UI, sans-serif", "fontSize": "13px"}, style_cell_conditional=[{"if": {"column_id": "Dia"}, "textAlign": "left"}],
        style_header={"fontWeight": "600"}, style_data_conditional=[{"if": {"filter_query": '{Classificação} = "ATÍPICO"'}, "color": fg.ATIP, "fontWeight": "600"}],
    )
    return [
        row(card(graph(fg.fig_top_dias(c))), card(graph(fg.fig_top_dia_hora(c)))),
        row(card(graph(fg.fig_quarto(c))), card(graph(fg.fig_hora_total(c)))),
        row(card(graph(fg.fig_pareto_horas(c))), card([html.H3("Dias acima do normal"), tab, nota("z robusto = (volume − mediana do mesmo dia da semana) ÷ (1,4826 × MAD).")])),
    ]


def aba_canal(c: an.Ctx):
    return [
        card(graph(fg.fig_canal_dia(c))),
        row(card(graph(fg.fig_canal_dow(c))), card(graph(fg.fig_canal_hora(c)))),
        row(card(graph(fg.fig_origem_hora(c))), card(graph(fg.fig_sem_atendente(c)))),
    ]


def aba_motivo(c: an.Ctx):
    return [
        row(card(graph(fg.fig_motivos(c))), card(graph(fg.fig_motivos_atipico(c)))),
        row(card(graph(fg.fig_motivos_dow(c))), card(graph(fg.fig_motivos_semana(c)))),
        nota("Motivo = último motivo registrado no atendimento. Atendimentos sem motivo ficam em '(sem motivo)'."),
    ]


def aba_dia_skeleton():
    opts = [{"label": f"{d:%d/%m/%Y} ({an.DOW_NOMES[d.day_of_week]})", "value": str(d.date())} for d in pd.date_range(D_MIN, D_MAX)]
    default = str(DF.groupby("data").size().idxmax().date())
    return [
        card([html.Label("Escolha o dia"), dcc.Dropdown(id="dia-sel", options=opts, value=default, clearable=False, style={"maxWidth": "320px"}),
              html.Div(id="dia-kpis", className="kpis")]),
        card(dcc.Loading(html.Div(id="dia-graficos"), type="dot")),
    ]


def aba_cap_skeleton():
    return [
        card(
            html.Div(
                [
                    html.Div([html.Label("Atendimentos simultâneos por atendente"), dcc.Slider(id="cap-cap", min=1, max=8, step=0.5, value=3, marks={i: str(i) for i in range(1, 9)})], className="f w2"),
                    html.Div([html.Label("SLA de espera (minutos)"), dcc.Slider(id="cap-sla", min=1, max=30, step=1, value=10, marks={i: str(i) for i in (1, 5, 10, 15, 20, 30)})], className="f w2"),
                    html.Div([html.Label("Percentil de dimensionamento"), dcc.RadioItems(id="cap-q", value=0.8, inline=True, className="chk",
                                                                                         options=[{"label": " P50", "value": 0.5}, {"label": " P80", "value": 0.8}, {"label": " P90", "value": 0.9}])], className="f"),
                ],
                className="filtros inner",
            )
        ),
        dcc.Loading(html.Div(id="cap-graficos"), type="dot"),
    ]


def aba_atend(c: an.Ctx):
    sem = (c.df["atendente"] == an.SEM_ATENDENTE).sum()
    return [
        row(card(graph(fg.fig_atendentes(c))), card(graph(fg.fig_atendente_dow(c)))),
        card(graph(fg.fig_atendente_hora(c))),
        nota(f"{fmt(sem)} atendimentos ({sem / max(len(c.df), 1) * 100:.1f}%) não têm atendente (principalmente ligações que não chegaram a ser atendidas) e ficam fora dos gráficos acima."),
    ]


def aba_cli(c: an.Ctx):
    r = an.reaberturas(c.df)
    g = r["gap_h"].dropna()
    n = c.df["cliente_id"].nunique()
    sem_id = c.df["cliente_id"].isna().sum()
    kp = [
        kpi("Clientes identificados", fmt(n), f"{fmt(sem_id)} atendimentos sem ID de cliente"),
        kpi("Reaberturas ≤ 24 h", f"{(g <= 24).mean() * 100:.0f}%" if len(g) else "—", "dos retornos de clientes"),
        kpi("Reaberturas ≤ 7 dias", f"{(g <= 168).mean() * 100:.0f}%" if len(g) else "—", "dos retornos de clientes"),
        kpi("Atend. por cliente", fmt(c.df["cliente_id"].notna().sum() / max(n, 1), 1), "média"),
    ]
    return [html.Div(kp, className="kpis"), row(card(graph(fg.fig_freq_clientes(c))), card(graph(fg.fig_gap_reabertura(c)))), card(graph(fg.fig_msgs_hora(c)))]


def aba_prev(c: an.Ctx):
    prev = an.previsao(c.daily)
    cdh = an.contagem_dia_hora(c.df, c.validos)
    tab = dash_table.DataTable(
        id="prev-tab", style_table={"overflowX": "auto"}, css=[{"selector": ".dash-spreadsheet td div", "rule": "white-space: nowrap"}],
        data=[{"Data": f"{r['data']:%d/%m/%Y}", "Dia": r["dow_nome"], "Previsto (mediana)": round(r["previsto"]), "P80 (planejar)": round(r["p80"]),
               "Mín–máx histórico": f"{r['minimo']:.0f}–{r['maximo']:.0f}", "Base (nº de dias)": r["base_dias"], "Feriado": r["feriado"] if isinstance(r["feriado"], str) else "—"} for _, r in prev.iterrows()],
        columns=[{"name": k, "id": k} for k in ["Data", "Dia", "Previsto (mediana)", "P80 (planejar)", "Mín–máx histórico", "Base (nº de dias)", "Feriado"]],
        style_cell={"textAlign": "right", "padding": "6px 10px", "fontFamily": "system-ui, Segoe UI, sans-serif", "fontSize": "13px"}, style_cell_conditional=[{"if": {"column_id": c_}, "textAlign": "left"} for c_ in ("Data", "Dia", "Feriado")],
        style_header={"fontWeight": "600"}, style_data_conditional=[{"if": {"filter_query": '{Feriado} != "—"'}, "color": fg.ATIP}],
    )
    return [
        card(graph(fg.fig_previsao(c, prev))),
        card([html.H3("Próximos 14 dias"), tab, html.Button("Baixar previsão (CSV)", id="btn-prev", className="btn")]),
        card(graph(fg.fig_previsao_horas(prev, cdh))),
        nota("Previsão sazonal ingênua: mediana (e P80) dos últimos 4 mesmos dias da semana, sem atípicos/feriados. Há só ~7 semanas de histórico, "
             "então use como referência, não como modelo estatístico. Feriados (Natal, Ano Novo) tendem a ficar abaixo do previsto; picos por incidente não são previsíveis."),
    ]


def aba_qual(c: an.Ctx):
    df = c.df
    n = max(len(df), 1)
    itens = [
        ("Registros", len(df), ""),
        ("Sem motivo", int((df["motivo"] == an.SEM_MOTIVO).sum()), "dificulta analisar causa do volume"),
        ("Sem atendente", int((df["atendente"] == an.SEM_ATENDENTE).sum()), "ligações não atendidas, bot/abandono"),
        ("Sem ID de cliente", int(df["cliente_id"].isna().sum()), "inclui um cadastro genérico usado em ligações"),
        ("Sem data de encerramento", int(df["en"].isna().sum()), "em andamento"),
        ("Protocolos duplicados", int(df["protocolo"].duplicated().sum()), ""),
        ("Atendimentos com mais de 4 h até o fechamento", int(((df["en"] - df["ab"]) > pd.Timedelta(hours=4)).sum()), "tratados com teto de 4 h na ocupação simultânea"),
    ]
    tab = dash_table.DataTable(
        data=[{"Item": a, "Quantidade": fmt(b), "% do total": f"{b / n * 100:.1f}%", "Observação": o} for a, b, o in itens],
        columns=[{"name": k, "id": k} for k in ["Item", "Quantidade", "% do total", "Observação"]],
        style_cell={"textAlign": "left", "padding": "6px 10px", "fontFamily": "system-ui, Segoe UI, sans-serif", "fontSize": "13px"}, style_header={"fontWeight": "600"},
    )
    return [card([html.H3("Completude e consistência"), tab]),
            nota(f"Dia parcial detectado: {PARCIAL:%d/%m/%Y}" if PARCIAL is not None else "Nenhum dia parcial detectado."),
            nota("Feriados considerados: " + "; ".join(f"{k:%d/%m/%Y} {v}" for k, v in an.FERIADOS.items()) + ". Edite em analytics.py (FERIADOS).")]


def aba_dados(c: an.Ctx):
    d = c.daily[["data", "dow_nome", "volume", "categoria", "mediana_dow", "razao", "z"]].copy()
    d["data"] = d["data"].dt.strftime("%Y-%m-%d")
    d = d.round(2)
    tab = dash_table.DataTable(
        data=d.to_dict("records"), columns=[{"name": n, "id": i} for n, i in [("Data", "data"), ("Dia", "dow_nome"), ("Volume", "volume"), ("Categoria", "categoria"), ("Mediana do dia da semana", "mediana_dow"), ("× mediana", "razao"), ("z robusto", "z")]],
        page_size=20, sort_action="native", filter_action="native", style_cell={"padding": "6px 10px", "fontFamily": "system-ui, Segoe UI, sans-serif", "fontSize": "13px"}, style_header={"fontWeight": "600"},
    )
    return [card([html.H3("Volume diário"), tab,
                  html.Div([html.Button("Baixar diário (CSV)", id="btn-diario", className="btn"), html.Button("Baixar dia × hora (CSV)", id="btn-dh", className="btn")], className="btns")])]


BUILDERS = {"geral": aba_geral, "dow": aba_dow, "hora": aba_hora, "picos": aba_picos, "canal": aba_canal, "motivo": aba_motivo,
            "atend": aba_atend, "cli": aba_cli, "prev": aba_prev, "qual": aba_qual, "dados": aba_dados}


# --------------------------------------------------------------------------- callbacks
@app.callback(Output("tab-content", "children"), Input("tabs", "value"), *FILTROS)
def render(tab, start, end, canais, origens, trat):
    if tab in SKELETON:
        if callback_context.triggered_id != "tabs":
            return no_update
        return aba_dia_skeleton() if tab == "dia" else aba_cap_skeleton()
    c = get_ctx(start, end, canais, origens, trat)
    if c.df.empty:
        return card(graph(fg.vazio()))
    return BUILDERS[tab](c)


@app.callback(Output("dia-kpis", "children"), Output("dia-graficos", "children"), Input("dia-sel", "value"), *FILTROS)
def atualiza_dia(dia, start, end, canais, origens, trat):
    c = get_ctx(start, end, canais, origens, trat)
    dia = pd.Timestamp(dia)
    if dia not in set(c.daily["data"]) or c.df.empty:
        return [], card(graph(fg.vazio("Dia fora do período filtrado")))
    r = c.daily.set_index("data").loc[dia]
    dd = c.df[c.df["data"] == dia]
    h = dd.groupby("hora").size()
    kp = [
        kpi("Volume do dia", fmt(r["volume"]), r["categoria"]),
        kpi("× mediana do dia da semana", f"{r['razao']:.2f}×" if pd.notna(r["razao"]) else "—", f"mediana {fmt(r['mediana_dow'])}"),
        kpi("Hora de pico", f"{int(h.idxmax())}h" if len(h) else "—", f"{int(h.max())} atendimentos" if len(h) else ""),
        kpi("Pico em 15 min", fmt(dd.groupby("quarto").size().max()) if len(dd) else "—", "atendimentos"),
    ]
    return kp, [graph(fg.fig_dia_curva(c, dia)), row(graph(fg.fig_dia_motivos(c, dia)), graph(fg.fig_dia_canal(c, dia)))]


@app.callback(Output("cap-graficos", "children"), Input("cap-cap", "value"), Input("cap-sla", "value"), Input("cap-q", "value"), *FILTROS)
def atualiza_cap(cap, sla, q, start, end, canais, origens, trat):
    c = get_ctx(start, end, canais, origens, trat)
    if c.df.empty:
        return card(graph(fg.vazio()))
    occ = an.ocupacao_minuto(c.df)
    simult = an.simultaneos_dia_hora(occ, c.validos)
    media_u = simult[simult.index.day_of_week < 5].mean()
    kp = [
        kpi("Pico de simultâneos (todo o período)", fmt(occ.max()), f"{occ.idxmax():%d/%m %Hh%M}"),
        kpi("Simultâneos médios · dia útil, 10h–11h", fmt(media_u.loc[10:11].mean(), 1) if len(media_u) else "—", "atendimentos abertos ao mesmo tempo"),
        kpi("Espera média", f"{c.df['espera_min'].mean():.1f} min", f"P90 {c.df['espera_min'].quantile(.9):.1f} min"),
        kpi("Espera acima do SLA", fmt((c.df['espera_min'] > sla).sum()), f"{(c.df['espera_min'] > sla).sum() / max(c.df['espera_min'].notna().sum(), 1) * 100:.1f}% (> {sla:g} min)"),
        kpi("TMA mediano", f"{c.df['tma_min'].median():.0f} min", f"P90 {c.df['tma_min'].quantile(.9):.0f} min"),
    ]
    return [
        html.Div(kp, className="kpis"),
        row(card(graph(fg.fig_simultaneos(c, occ, q))), card(graph(fg.fig_necessarios(c, occ, q, cap)))),
        row(card(graph(fg.fig_real_vs_necessario(c, occ, q, cap))), card(graph(fg.fig_espera_hora(c, sla)))),
        card(graph(fg.fig_tma_hora(c))),
        nota("Simultâneos = atendimentos entre abertura e encerramento (teto de 4 h por atendimento). 'Presentes (proxy)' = atendentes distintos com atendimento aberto na hora; "
             "não é escala real. Atendentes necessários = ⌈simultâneos no percentil escolhido ÷ capacidade por atendente⌉. Ajuste a capacidade à realidade do time."),
    ]


@app.callback(Output("download", "data"), Input("btn-prev", "n_clicks"), Input("btn-diario", "n_clicks"), Input("btn-dh", "n_clicks"), *FILTROS, prevent_initial_call=True)
def baixar(_a, _b, _c, start, end, canais, origens, trat):
    trig = callback_context.triggered_id
    if trig not in ("btn-prev", "btn-diario", "btn-dh") or not callback_context.triggered[0]["value"]:
        return no_update
    c = get_ctx(start, end, canais, origens, trat)
    if trig == "btn-prev":
        return dcc.send_data_frame(an.previsao(c.daily).to_csv, "previsao.csv", index=False)
    if trig == "btn-diario":
        return dcc.send_data_frame(c.daily.drop(columns=["rotulo"]).to_csv, "volume_diario.csv", index=False)
    return dcc.send_data_frame(an.contagem_dia_hora(c.df, c.daily["data"]).to_csv, "volume_dia_hora.csv")


if __name__ == "__main__":
    app.run(debug=os.environ.get("DEBUG") == "1", host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8050)))
