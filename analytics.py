"""Carga e cálculos de volumetria. Nada aqui depende do Dash: dá para importar em notebook/teste."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

DOW_NOMES = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
SEM_ATENDENTE = "(sem atendente)"
SEM_MOTIVO = "(sem motivo)"

# Feriados nacionais que caem no período. Edite à vontade (inclua os municipais/estaduais).
FERIADOS = {
    pd.Timestamp("2026-11-02"): "Finados",
    pd.Timestamp("2026-11-15"): "Proclamação da República",
    pd.Timestamp("2026-11-20"): "Consciência Negra",
    pd.Timestamp("2026-12-25"): "Natal",
    pd.Timestamp("2027-01-01"): "Confraternização Universal",
}

# Critério de dia atípico: acima da mediana do mesmo dia da semana em Z_MIN desvios robustos (MAD)
# E pelo menos RAZAO_MIN vezes a mediana.
Z_MIN = 3.5
RAZAO_MIN = 1.5


# --------------------------------------------------------------------------- carga
def _dur_min(s: pd.Series) -> pd.Series:
    h = s.str.extract(r"(\d+)\s*h")[0].astype(float).fillna(0)
    m = s.str.extract(r"(\d+)\s*m(?!s)")[0].astype(float).fillna(0)
    sec = s.str.extract(r"(\d+)\s*s")[0].astype(float).fillna(0)
    return (h * 60 + m + sec / 60).where(s.notna())


def _norm_motivo(txt: str) -> str:
    t = txt.strip().upper().replace("°", "ª").rstrip(".").strip()
    return re.sub(r"\s+", " ", t)


def _motivos(txt) -> list[str]:
    if not isinstance(txt, str):
        return []
    found = re.findall(r'"([^"]+)"', txt) or [p for p in txt.split(",") if p.strip()]
    return [_norm_motivo(f) for f in found if f.strip()]


def load_data(path: str | Path) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    raw = raw.apply(lambda c: c.str.strip()).replace({"-": np.nan, "": np.nan})

    df = pd.DataFrame(
        {
            "id": raw["id"],
            "protocolo": raw["Protocolo"],
            "status": raw["Status"],
            "canal": raw["Canal"].fillna("(sem canal)"),
            "cliente_id": raw["Id do Cliente"],
            "atendente": raw["Último atendente"].fillna(SEM_ATENDENTE),
            "departamento": raw["Último departamento"],
            "aberto_por": raw["Aberto por"].fillna("(n/d)"),
            "encerrado_por": raw["Encerrado por"],
            "msgs_env": pd.to_numeric(raw["Mensagens enviadas"], errors="coerce"),
            "msgs_rec": pd.to_numeric(raw["Mensagens recebidas"], errors="coerce"),
            "ab": pd.to_datetime(raw["Aberto em"], format="%d/%m/%Y %H:%M", errors="coerce"),
            "assumido": pd.to_datetime(raw["Assumido em"], format="%d/%m/%Y %H:%M", errors="coerce"),
            "en": pd.to_datetime(raw["Encerrado em"], format="%d/%m/%Y %H:%M", errors="coerce"),
            "avaliacao": pd.to_numeric(raw["Avaliação"], errors="coerce"),
            "tma_min": _dur_min(raw["Tempo em atendimento"]),
            "espera_min": _dur_min(raw["Tempo em espera"]),
        }
    )
    lista = raw["Motivos do atendimento"].map(_motivos)
    df["n_motivos"] = lista.str.len()
    df["motivo"] = lista.map(lambda l: l[-1] if l else SEM_MOTIVO)  # último motivo = o de fechamento
    etq = raw["Etiquetas do atendimento"].fillna("")
    df["ia"] = etq.str.contains("Suporte IA", regex=False)
    df["transbordo"] = etq.str.contains("Transbordo", regex=False)

    df = df.dropna(subset=["ab"]).copy()
    df["data"] = df["ab"].dt.normalize()
    df["hora"] = df["ab"].dt.hour
    df["dow"] = df["ab"].dt.day_of_week
    df["dow_nome"] = df["dow"].map(dict(enumerate(DOW_NOMES)))
    df["fds"] = df["dow"] >= 5
    df["semana"] = (df["data"] - pd.to_timedelta(df["dow"], unit="D")).dt.normalize()
    df["ab_hora"] = df["ab"].dt.floor("h")
    df["quarto"] = df["ab"].dt.floor("15min")
    return df.sort_values("ab").reset_index(drop=True)


def dia_parcial(df: pd.DataFrame) -> pd.Timestamp | None:
    """O último dia da base é parcial se o último registro for antes das 22h."""
    ultimo = df["ab"].max()
    return ultimo.normalize() if ultimo.hour < 22 else None


# --------------------------------------------------------------------------- dias
def diario(df: pd.DataFrame, start, end, parcial) -> pd.DataFrame:
    idx = pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="D")
    vol = df.groupby("data").size().reindex(idx, fill_value=0)
    d = pd.DataFrame({"data": idx, "volume": vol.to_numpy()})
    d["dow"] = d["data"].dt.day_of_week
    d["dow_nome"] = d["dow"].map(dict(enumerate(DOW_NOMES)))
    d["fds"] = d["dow"] >= 5
    d["feriado"] = d["data"].map(FERIADOS)
    d["parcial"] = d["data"] == parcial if parcial is not None else False

    base = d[d["feriado"].isna() & ~d["parcial"] & (d["volume"] > 0)]
    d["mediana_dow"] = np.nan
    d["z"] = np.nan
    for _, g in base.groupby("dow"):
        med = g["volume"].median()
        mad = (g["volume"] - med).abs().median() * 1.4826
        if not mad:
            mad = g["volume"].std() or 1.0
        d.loc[g.index, "mediana_dow"] = med
        d.loc[g.index, "z"] = (g["volume"] - med) / mad
    d["razao"] = d["volume"] / d["mediana_dow"]
    d["atipico"] = (d["z"] > Z_MIN) & (d["razao"] >= RAZAO_MIN)

    def cat(r):
        if r["atipico"]:
            return "Dia atípico"
        if pd.notna(r["feriado"]):
            return "Feriado"
        if r["parcial"]:
            return "Dia parcial"
        return "Fim de semana" if r["fds"] else "Dia útil"

    d["categoria"] = d.apply(cat, axis=1)
    d["rotulo"] = d["data"].dt.strftime("%d/%m ") + d["dow_nome"]
    return d


@dataclass
class Ctx:
    df: pd.DataFrame
    daily: pd.DataFrame
    validos: pd.DatetimeIndex
    parcial: pd.Timestamp | None
    trat: tuple

    @property
    def dv(self) -> pd.DataFrame:
        """Dias válidos para médias (já sem parcial/atípico/feriado, conforme o tratamento)."""
        return self.daily[self.daily["data"].isin(self.validos)]

    @property
    def df_v(self) -> pd.DataFrame:
        return self.df[self.df["data"].isin(self.validos)]


def montar(df_all, start, end, canais, origens, trat, parcial) -> Ctx:
    df = df_all[(df_all["data"] >= pd.Timestamp(start)) & (df_all["data"] <= pd.Timestamp(end))]
    if canais:
        df = df[df["canal"].isin(canais)]
    if origens:
        df = df[df["aberto_por"].isin(origens)]
    daily = diario(df, start, end, parcial)
    ok = pd.Series(True, index=daily.index)
    if "parcial" in trat:
        ok &= ~daily["parcial"]
    if "atipico" in trat:
        ok &= ~daily["atipico"]
    if "feriado" in trat:
        ok &= daily["feriado"].isna()
    return Ctx(df, daily, pd.DatetimeIndex(daily.loc[ok, "data"]), parcial, tuple(trat))


# --------------------------------------------------------------------------- agregações
def contagem_dia_hora(df: pd.DataFrame, datas) -> pd.DataFrame:
    c = df.groupby(["data", "hora"]).size().unstack(fill_value=0)
    return c.reindex(index=pd.DatetimeIndex(datas), columns=range(24), fill_value=0)


def grade_dow_hora(cdh: pd.DataFrame, func="mean") -> pd.DataFrame:
    g = cdh.groupby(cdh.index.day_of_week)
    out = g.mean() if func == "mean" else g.quantile(func)
    return out.reindex(range(7))


def perfil_util_fds(cdh: pd.DataFrame):
    fds = cdh.index.day_of_week >= 5
    return cdh[~fds], cdh[fds]


def comparar_fds_util(dv: pd.DataFrame, B: int = 3000, seed: int = 7) -> dict:
    u = dv.loc[~dv["fds"], "volume"].to_numpy(float)
    f = dv.loc[dv["fds"], "volume"].to_numpy(float)
    out = dict(n_util=len(u), n_fds=len(f), media_util=u.mean() if len(u) else np.nan,
               media_fds=f.mean() if len(f) else np.nan,
               mediana_util=np.median(u) if len(u) else np.nan, mediana_fds=np.median(f) if len(f) else np.nan)
    if len(u) < 2 or len(f) < 2:
        return {**out, "razao": np.nan, "ic": (np.nan, np.nan)}
    rng = np.random.default_rng(seed)
    r = rng.choice(f, (B, len(f))).mean(1) / rng.choice(u, (B, len(u))).mean(1)
    return {**out, "razao": f.mean() / u.mean(), "ic": tuple(np.percentile(r, [2.5, 97.5]))}


def semanal(daily: pd.DataFrame) -> pd.DataFrame:
    d = daily.copy()
    d["semana"] = d["data"] - pd.to_timedelta(d["dow"], unit="D")
    w = d.groupby("semana").agg(
        volume=("volume", "sum"),
        dias=("volume", "size"),
        util=("volume", lambda s: s[~d.loc[s.index, "fds"]].sum()),
        fds=("volume", lambda s: s[d.loc[s.index, "fds"]].sum()),
        atipico=("atipico", "sum"),
    )
    w["completa"] = w["dias"] == 7
    return w.reset_index()


def faixas(cdh: pd.DataFrame) -> pd.Series:
    t = cdh.sum()
    tot = t.sum() or 1
    return pd.Series(
        {
            "Madrugada (0–5h)": t.loc[0:5].sum() / tot,
            "Manhã (6–11h)": t.loc[6:11].sum() / tot,
            "Tarde (12–17h)": t.loc[12:17].sum() / tot,
            "Noite (18–23h)": t.loc[18:23].sum() / tot,
        }
    )


# --------------------------------------------------------------------------- capacidade
def ocupacao_minuto(df: pd.DataFrame, cap_h: int = 4) -> pd.Series:
    """Atendimentos simultâneos minuto a minuto (abertura -> encerramento, limitado a cap_h horas)."""
    t0 = df["ab"].min().normalize()
    t1 = df["ab"].max().normalize() + pd.Timedelta(days=2)
    n = int((t1 - t0) / pd.Timedelta(minutes=1))
    alt = df["ab"] + pd.to_timedelta(df["tma_min"].fillna(30), unit="m")
    fim = df["en"].where(df["en"].notna(), alt)
    teto = df["ab"] + pd.Timedelta(hours=cap_h)
    fim = fim.where(fim <= teto, teto)
    ini = ((df["ab"] - t0) / pd.Timedelta(minutes=1)).astype(int).to_numpy()
    fi = ((fim - t0) / pd.Timedelta(minutes=1)).astype(int).to_numpy()
    fi = np.clip(np.maximum(fi, ini + 1), 0, n)
    diff = np.zeros(n + 1)
    np.add.at(diff, ini, 1)
    np.add.at(diff, fi, -1)
    return pd.Series(np.cumsum(diff)[:n], index=pd.date_range(t0, periods=n, freq="min"))


def simultaneos_dia_hora(occ: pd.Series, datas) -> pd.DataFrame:
    h = occ.resample("h").mean().to_frame("c")
    h["data"] = h.index.normalize()
    h["hora"] = h.index.hour
    piv = h.pivot(index="data", columns="hora", values="c")
    return piv.reindex(index=pd.DatetimeIndex(datas), columns=range(24)).fillna(0.0)


def atendentes_dia_hora(df: pd.DataFrame, datas) -> pd.DataFrame:
    x = df[df["atendente"] != SEM_ATENDENTE]
    p = x.groupby(["data", "hora"])["atendente"].nunique().unstack(fill_value=0)
    return p.reindex(index=pd.DatetimeIndex(datas), columns=range(24), fill_value=0)


# --------------------------------------------------------------------------- clientes
def reaberturas(df: pd.DataFrame) -> pd.DataFrame:
    c = df.dropna(subset=["cliente_id"]).sort_values("ab").copy()
    c["gap_h"] = c.groupby("cliente_id")["ab"].diff().dt.total_seconds() / 3600
    return c


# --------------------------------------------------------------------------- previsão
def previsao(daily: pd.DataFrame, horizonte: int = 14, n_semanas: int = 4) -> pd.DataFrame:
    base = daily[(daily["feriado"].isna()) & (~daily["parcial"]) & (~daily["atipico"]) & (daily["volume"] > 0)]
    ultimo = daily["data"].max()
    if daily["parcial"].iloc[-1]:
        ultimo = daily["data"].iloc[-1]  # o dia parcial entra como 1º dia previsto
        ini = ultimo
    else:
        ini = ultimo + pd.Timedelta(days=1)
    linhas = []
    for dt in pd.date_range(ini, periods=horizonte, freq="D"):
        hist = base[base["dow"] == dt.day_of_week].tail(n_semanas)["volume"]
        if hist.empty:
            continue
        linhas.append(
            dict(data=dt, dow_nome=DOW_NOMES[dt.day_of_week], previsto=float(hist.median()),
                 p80=float(hist.quantile(0.8)), minimo=float(hist.min()), maximo=float(hist.max()),
                 base_dias=len(hist), feriado=FERIADOS.get(dt))
        )
    return pd.DataFrame(linhas)
