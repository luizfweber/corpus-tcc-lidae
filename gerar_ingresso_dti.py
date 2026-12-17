#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Deriva o SEMESTRE DE INGRESSO dos egressos das licenciaturas (base da DTI).

Regra (decisão do coordenador, 17/12/2026): o ingresso é o PRIMEIRO semestre
listado em `matriculas_validas`. Vale até a DTI enviar o campo oficial.
Lista vazia ("{}") fica sem ingresso: nunca imputar.

Verificação posterior (pedido do coordenador, 17/12/2026):
  situacao_ingresso   provisório | conferir | ausente
  verificar_motivos   o que conferir naquela linha, separado por "; "
Todo ingresso derivado é no mínimo "provisório", até a DTI confirmar.

Entrada e saída ficam em dados/_pessoais/ (gitignorada). A saída traz matrícula:
NUNCA publicar. O arquivo original da DTI não é alterado.

Uso: python3 gerar_ingresso_dti.py   (idempotente)
"""
from pathlib import Path
import re
import pandas as pd

PESSOAIS = Path(__file__).parent / "dados" / "_pessoais"
SAIDA = PESSOAIS / "ingresso_derivado_licenciaturas.csv"


def primeiro_semestre(lista):
    return min(re.findall(r"\d{4}\.\d", str(lista)), default="")


def ano_da_matricula(m):
    """Ano no início da matrícula, quando o formato permite ler."""
    return int(m[:4]) if re.fullmatch(r"(19[6-9]|20[012])\d{4,}", str(m)) else None


def motivos(r):
    ing, sai, ano = r["semestre_ingresso"], r["semestre_saida"], ano_da_matricula(r["discente_matricula"])
    hab = r["curso_habilitacao"] if isinstance(r["curso_habilitacao"], str) else ""
    sem_saida = not isinstance(sai, str)
    sentinela = not sem_saida and sai.startswith("2099")
    m = []
    if not ing:
        m.append("ingresso ausente na fonte")
    elif not sem_saida and not sentinela and float(ing) > float(sai):
        m.append("ingresso posterior à saída")
    if ing and ano and int(ing[:4]) != ano:
        m.append("ingresso difere do ano da matrícula")
    if sem_saida:
        m.append("saída ausente na fonte")
    if sentinela:
        m.append("saída com código 2099")
    if r["curso_nome"] in ("LETRAS", "LICENCIATURA INTERCULTURAL") and (not hab or "CICLO" in hab):
        m.append("habilitação ausente")
    # só nos dois cursos em que a própria fonte distingue (L) de (B)
    if r["curso_nome"] in ("CIÊNCIAS BIOLÓGICAS", "GEOGRAFIA") and "(L)" not in hab:
        m.append("licenciatura ou bacharelado não informado")
    return "; ".join(m)


def situacao(r):
    if not r["semestre_ingresso"]:
        return "ausente"
    return "conferir" if "ingresso" in r["verificar_motivos"] else "provisório"


def main():
    arqs = sorted(PESSOAIS.glob("egressos_dti_licenciaturas_*.csv"))
    if not arqs:
        raise SystemExit(f"[ERRO] Nenhuma base em {PESSOAIS}/")
    d = pd.read_csv(arqs[-1], dtype=str)
    # bacharelado explícito não é egresso de licenciatura
    d = d[~d["curso_habilitacao"].astype(str).str.contains(r"\(B\)", na=False)].copy()
    d["semestre_ingresso"] = d["matriculas_validas"].map(primeiro_semestre)
    # quem tem 2 linhas de TCC conta uma vez
    assert (d.groupby("discente_matricula")["semestre_ingresso"].nunique() == 1).all(), \
        "mesma matrícula com ingressos diferentes"
    d = d.drop_duplicates("discente_matricula")
    d = d.rename(columns={"afastamento_permanente": "semestre_saida"})
    d["ingresso_origem"] = d["semestre_ingresso"].map(
        lambda s: "derivado: primeira matrícula" if s else "sem dado na fonte")
    d["verificar_motivos"] = d.apply(motivos, axis=1)
    d["situacao_ingresso"] = d.apply(situacao, axis=1)
    d[["discente_matricula", "grupo_tcc", "curso_nome", "curso_habilitacao",
       "semestre_ingresso", "semestre_saida", "ingresso_origem",
       "situacao_ingresso", "verificar_motivos"]].to_csv(SAIDA, index=False)
    print(f"[OK] {SAIDA.name}: {len(d)} matrículas, "
          f"{(d['semestre_ingresso'] != '').sum()} com ingresso")
    rec = d[pd.to_numeric(d["semestre_saida"]).between(2015.05, 2025.15)]
    for nome, x in (("todas", d), ("saída 2015.1 a 2025.1", rec)):
        print(f"\n{nome} ({len(x)}):", x["situacao_ingresso"].value_counts().to_dict())
        print(x["verificar_motivos"].str.split("; ").explode().replace("", "(sem motivo específico)")
              .value_counts().to_string())


if __name__ == "__main__":
    main()
