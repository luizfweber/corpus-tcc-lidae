#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gera a versão PÚBLICA do corpus, a única que o dashboard lê e que vai ao GitHub.

Decisão do coordenador (17/12/2026): nomes de alunos não são publicados. O autor
do TCC aparece por sigla (iniciais, sem "de", "da", "dos", "e"). O corpus
completo continua só no Drive da equipe (ver .gitignore).

Siglas podem se repetir: o identificador do TCC é sempre a coluna `id`.

Entrada: outputs/analise/corpus_tccs_analisado.csv (com nomes, não versionado)
Saída:   outputs/publico/corpus_painel.csv

Uso: python3 gerar_corpus_publico.py   (rodar após analise_corpus.py)
"""
from pathlib import Path
import re
import unicodedata

import pandas as pd

BASE = Path(__file__).parent
ENTRADA = BASE / "outputs" / "analise" / "corpus_tccs_analisado.csv"
SAIDA = BASE / "outputs" / "publico" / "corpus_painel.csv"
CONECTIVOS = {"de", "da", "do", "das", "dos", "e"}

# só o que o painel usa; conflitos, carimbo e observações ficam de fora
COLUNAS = ["id", "grupo_tcc", "curso_fonte", "titulo", "tipo_tcc", "autor", "orientador",
           "banca_examinadora", "banca_membro_1", "banca_membro_2", "banca_membro_3",
           "banca_membro_4", "ano_defesa", "semestre_defesa", "paginas", "palavras_chave",
           "resumo", "formato", "arquivo", "pesquisador", "ano_num", "pag_num",
           "topico_dom", "topico_prob", "cluster", "tem_indigena"]


def fold(s):
    s = unicodedata.normalize("NFKD", str(s).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", " ", s)).strip()


def sigla(nome):
    """Maria de Souza Lima -> M.S.L."""
    if pd.isna(nome) or fold(nome) in ("", "nao informado"):
        return "Não informado"
    partes = [p for p in fold(nome).split() if p not in CONECTIVOS]
    return "".join(p[0].upper() + "." for p in partes)


def main():
    c = pd.read_csv(ENTRADA)
    pub = c[COLUNAS].copy()
    pub["autor"] = c["autor"].map(sigla)
    # o nome do autor não pode sobrar em nenhum outro campo do próprio TCC
    for nome, (_, linha) in zip(c["autor"], pub.iterrows()):
        n = fold(nome)
        if len(n.split()) > 1:
            texto = " | ".join(fold(v) for v in linha)
            assert f" {n} " not in f" {texto} ", f"nome do autor em outro campo, id {linha['id']}"
    SAIDA.parent.mkdir(exist_ok=True)
    pub.to_csv(SAIDA, index=False)
    print(f"[OK] {SAIDA.relative_to(BASE)}: {len(pub)} TCCs, "
          f"{pub['autor'].nunique()} siglas distintas")


if __name__ == "__main__":
    main()
