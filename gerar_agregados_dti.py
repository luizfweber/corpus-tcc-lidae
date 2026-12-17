#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gera os TOTAIS de egressos que o dashboard publica. Nenhuma linha é uma pessoa.

Decisão do coordenador (17/12/2026): o painel deixa de publicar nomes de
egressos. Ele lê só os arquivos abaixo, em dados/canonico/:

  egressos_agregado.csv      egressos por habilitação, semestre de saída e
                             situação do TCC (DTI × corpus)
  permanencia_agregado.csv   permanência por habilitação, saídas 2015.1 a 2025.1
  ingresso_agregado.csv      egressos por ano de ingresso (mesmo recorte)
  sexo_proeg.csv             formados por sexo e curso (tabela da PROEG)
  agregados_meta.json        data e totais, para conferência

Regras
- Ingresso: primeiro semestre de `matriculas_validas` (provisório, até a DTI
  enviar o campo oficial). Ausente fica de fora: nunca imputar.
- Permanência: semestres do calendário, do ingresso à saída, contando os dois.
- Supressão: permanência só com 10 ou mais egressos; ingresso por curso e sexo
  só com 5 ou mais em cada célula.
- Situação do TCC: nome do egresso = autor no corpus, no mesmo grupo de curso,
  sem acento e caixa. Rode de novo a cada importação do corpus.

Uso: python3 gerar_agregados_dti.py   (idempotente)
"""
from datetime import date
from pathlib import Path
import json
import re
import unicodedata

import pandas as pd

from gerar_ingresso_dti import primeiro_semestre

BASE = Path(__file__).parent
PESSOAIS = BASE / "dados" / "_pessoais"
CANON = BASE / "dados" / "canonico"
CORPUS = BASE / "outputs" / "corpus_tccs_consolidado.csv"
PROEG = BASE.parents[3] / "Dados da pesquisa inicial - PROEG" / "TABELA DE GRADUADOS PARICARANA ULT..xls"

INI, FIM = 2015.1, 2025.1
MIN_PERMANENCIA, MIN_CELULA = 10, 5


def fold(s):
    s = unicodedata.normalize("NFKD", str(s).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s)).strip()


def habilitacao(r):
    """Rótulo da habilitação a partir das duas colunas da DTI."""
    g, s = r["grupo_tcc"], fold(f"{r['curso_nome']} {r['curso_habilitacao']}")
    if g == "Insikiran":
        for chave, nome in (("comunicacao", "Comunicação e Artes"),
                            ("natureza", "Ciências da Natureza"), ("sociais", "Ciências Sociais")):
            if chave in s:
                return f"Insikiran — {nome}"
        return "Insikiran — sem habilitação"
    if g == "LEDUCARR":
        return ("LEDUCARR — Ciências da Natureza e Matemática" if "natureza" in s
                else "LEDUCARR — Ciências Humanas e Sociais")
    if g == "Letras":
        for chave, nome in (("espanhol", "Espanhol"), ("frances", "Francês"), ("ingles", "Inglês")):
            if chave in s:
                return f"Letras — {nome}"
        if any(x in s for x in ("literatura", "portugues", "vernaculas")):
            return "Letras — Português/Literatura"
        return "Letras — sem habilitação"
    return g


def habilitacao_corpus(r):
    """Mesmo rótulo, a partir do curso informado no corpus."""
    if r["grupo_tcc"] in ("Insikiran", "LEDUCARR"):
        return r["curso_fonte"].replace(" – ", " — ")
    if r["grupo_tcc"] == "Letras":
        return "Letras — Inglês" if "Inglês" in r["curso_fonte"] else "Letras — Português/Literatura"
    return r["grupo_tcc"]


def preparar():
    arqs = sorted(PESSOAIS.glob("egressos_dti_licenciaturas_*.csv"))
    if not arqs:
        raise SystemExit(f"[ERRO] Nenhuma base em {PESSOAIS}/")
    d = pd.read_csv(arqs[-1], dtype=str)
    d = d[~d["curso_habilitacao"].astype(str).str.contains(r"\(B\)", na=False)].copy()
    d["_tit"] = d["titulo"].notna() & (d["titulo"].fillna("").str.strip() != "")
    # uma linha por egresso; basta um dos registros ter título
    d = d.sort_values("_tit", ascending=False).drop_duplicates("discente_matricula")
    d["curso_hab"] = d.apply(habilitacao, axis=1)

    c = pd.read_csv(CORPUS, dtype=str)
    c["_k"] = c["autor"].map(lambda s: re.sub(r"\d", "", fold(s)).strip())
    autores = set(zip(c["_k"], c["grupo_tcc"]))
    no_corpus = [(fold(n), g) in autores for n, g in zip(d["pessoa_nome"], d["grupo_tcc"])]
    d["situacao"] = [{(True, True): "nas duas bases", (True, False): "só na DTI",
                      (False, True): "só no corpus", (False, False): "em nenhuma"}[(t, n)]
                     for t, n in zip(d["_tit"], no_corpus)]
    d["saida"] = pd.to_numeric(d["afastamento_permanente"], errors="coerce")
    d["ingresso"] = pd.to_numeric(d["matriculas_validas"].map(primeiro_semestre), errors="coerce")
    d["recorte"] = d["saida"].between(INI - 0.01, FIM + 0.01)
    return d, c, arqs[-1].name


def indice(periodo):
    """2019.2 -> número corrido de semestres."""
    ano = (periodo + 1e-6).astype(int)
    return ano * 2 + ((periodo - ano) * 10).round().astype(int)


def agregar_situacao(d):
    v = d[d["saida"].between(1990, 2027)].copy()
    v["ano_saida"] = (v["saida"] + 1e-6).astype(int)
    v["sem_saida"] = ((v["saida"] - v["ano_saida"]) * 10).round().astype(int)
    return (v.groupby(["grupo_tcc", "curso_hab", "ano_saida", "sem_saida", "situacao"])
            .size().reset_index(name="n"))


def agregar_permanencia(d):
    r = d[d["recorte"] & d["ingresso"].notna()].copy()
    r["sem"] = indice(r["saida"]) - indice(r["ingresso"]) + 1
    assert (r["sem"] >= 1).all(), "ingresso posterior à saída no recorte"

    def linha(nome, grupo, s):
        q = s.quantile([.25, .5, .75])
        ok = len(s) >= MIN_PERMANENCIA
        return dict(curso_hab=nome, grupo_tcc=grupo, n=len(s),
                    p25=q[.25] if ok else None, mediana=q[.5] if ok else None,
                    p75=q[.75] if ok else None)
    linhas = [linha("Todas as licenciaturas", "", r["sem"])]
    linhas += [linha(h, g, x["sem"]) for (g, h), x in r.groupby(["grupo_tcc", "curso_hab"])]
    return pd.DataFrame(linhas), r


def agregar_ingresso(r):
    r = r.assign(ano_ingresso=(r["ingresso"] + 1e-6).astype(int))
    tot = r.groupby("ano_ingresso").size().reset_index(name="n")
    tot.insert(0, "grupo_tcc", "Todas as licenciaturas")
    cur = r.groupby(["grupo_tcc", "ano_ingresso"]).size().reset_index(name="n")
    a = pd.concat([tot, cur], ignore_index=True)
    a["suprimido"] = a["n"] < MIN_CELULA
    a["n"] = a["n"].where(~a["suprimido"]).astype("Int64")
    return a


# nome na PROEG -> (rótulo, grupo). Libras, EaD e bacharelados ficam de fora.
# LEDUCARR: os saldos acumulados da fonte não batem entre as abas, mas a soma dos
# semestres (45 e 77) fica próxima da DTI (40 e 75). Aqui só se usam os semestres.
MAPA_PROEG = {
    "ARTES VISUAIS": "Artes Visuais", "CIENCIAS BIOLOGICAS L": "Ciências Biológicas",
    "EDUCACAO DO CAMPO CIENCIAS DA NATUREZA E MATEMATICA": "LEDUCARR — Ciências da Natureza e Matemática",
    "EDUCACAO DO CAMPO CIENCIAS HUMANAS E SOCIAIS": "LEDUCARR — Ciências Humanas e Sociais",
    "FISICA": "Física", "GEOGRAFIA L": "Geografia", "HISTORIA L": "História",
    "COMUNICACAO E ARTES": "Insikiran — Comunicação e Artes",
    "CIENCIAS DA NATUREZA": "Insikiran — Ciências da Natureza",
    "CIENCIAS SOCIAIS@INTERCULTURAL": "Insikiran — Ciências Sociais",
    "LICENCIATURA INTERCULTURAL COMUNICACAO E ARTES": "Insikiran — Comunicação e Artes",
    "LICENCIATURA INTERCULTURAL CIENCIAS DA NATUREZA": "Insikiran — Ciências da Natureza",
    "LICENCIATURA INTERCULTURAL CIENCIAS SOCIAIS": "Insikiran — Ciências Sociais",
    "LETRAS PORTUGUES": "Letras — Português/Literatura", "LETRAS": "Letras — Português/Literatura",
    "LETRAS PORTUGUES ESPANHOL": "Letras — Espanhol", "LETRAS PORTUGUES INGLES": "Letras — Inglês",
    "LETRAS PORTUGUES FRANCES": "Letras — Francês",
    "MATEMATICA L": "Matemática", "MUSICA": "Música", "PEDAGOGIA": "Pedagogia", "QUIMICA": "Química",
}


def ler_sexo():
    soma, avisos = {}, []
    for aba, t in list(pd.read_excel(PROEG, sheet_name=None, header=None).items())[3:]:
        cols, intercultural = {}, False
        num = lambda i, j: pd.to_numeric(t.iat[i, j], errors="coerce")
        for i in range(len(t)):
            celulas = [str(x).strip() for x in t.iloc[i]]
            if "CURSO" in celulas:
                # um cabeçalho da fonte vem sem os semestres: valem as colunas anteriores
                cols = {j: float(x) for j, x in enumerate(celulas)
                        if re.fullmatch(r"20\d\d\.\d", x) and INI <= float(x) <= FIM} or cols
                continue
            nomes = [fold(x).upper() for x in t.iloc[i, :2] if isinstance(x, str) and len(x.strip()) > 3]
            nome = nomes[-1] if nomes else ""
            if nome == "LICENCIATURA INTERCULTURAL":
                intercultural = True
                continue
            if nome == "CIENCIAS SOCIAIS" and intercultural:
                nome += "@INTERCULTURAL"
            if nome not in MAPA_PROEG or not cols:
                continue
            val = [sum(0 if pd.isna(num(i + k, j)) else int(num(i + k, j)) for j in cols) for k in (0, 1, 2)]
            if val[1] + val[2] != val[0]:
                avisos.append(f"{aba.strip()} | {nome}: total {val[0]}, F+M {val[1] + val[2]}")
            s = soma.setdefault(MAPA_PROEG[nome], [0, 0, 0, 0])
            for k in range(3):
                s[k] += val[k]
            s[3] += 1
    x = pd.DataFrame([dict(curso_hab=c, total_fonte=v[0], feminino=v[1], masculino=v[2], linhas_fonte=v[3])
                      for c, v in soma.items()]).sort_values("curso_hab")
    return x, avisos


def main():
    d, c, fonte = preparar()
    sit = agregar_situacao(d)
    perm, r = agregar_permanencia(d)
    ing = agregar_ingresso(r)
    sexo, avisos = ler_sexo()
    print(sexo.to_string(index=False), "\nSomas:", sexo[["total_fonte", "feminino", "masculino"]].sum().to_dict())
    print("Fonte não fecha:", avisos or "nenhum caso")
    sexo["suprimido"] = sexo[["feminino", "masculino"]].min(axis=1) < MIN_CELULA
    sexo.loc[sexo["suprimido"], ["feminino", "masculino"]] = None
    sexo[["feminino", "masculino"]] = sexo[["feminino", "masculino"]].astype("Int64")
    sexo = sexo.drop(columns="linhas_fonte")

    c["ano"] = pd.to_numeric(c["ano_defesa"], errors="coerce")
    c["curso_hab"] = c.apply(habilitacao_corpus, axis=1)
    orfaos = set(c["curso_hab"]) - set(d["curso_hab"])
    assert not orfaos, f"rótulo do corpus sem par na DTI: {orfaos}"
    assert sit["n"].sum() == d["saida"].between(1990, 2027).sum()

    meta = dict(gerado_em=date.today().isoformat(), fonte_dti=fonte, n_corpus=len(c),
                egressos_base=len(d), egressos_com_saida=int(sit["n"].sum()),
                egressos_recorte=int(d["recorte"].sum()))
    saidas = {"egressos_agregado.csv": sit, "permanencia_agregado.csv": perm,
              "ingresso_agregado.csv": ing, "sexo_proeg.csv": sexo}
    nomes = set(d["pessoa_nome"].map(fold)) | set(d["discente_matricula"])
    for arq, t in saidas.items():
        assert not any(fold(v) in nomes for v in t.astype(str).values.ravel()), f"dado pessoal em {arq}"
        t.to_csv(CANON / arq, index=False)
    (CANON / "agregados_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(meta, ensure_ascii=False))
    print("Recorte:", d[d["recorte"]]["situacao"].value_counts().to_dict())
    print(perm.to_string(index=False))
    print("permanência, extremos:", r["sem"].min(), r["sem"].max())
    print("ingresso por curso suprimido:", int(ing["suprimido"].sum()), "de", len(ing))


if __name__ == "__main__":
    main()
