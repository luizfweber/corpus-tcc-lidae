# Mapa do fluxo de dados (corpus_v2): LIDAE/NECPF

Onde cada arquivo vive, quem o gera e quem o lê. Regra de ouro: **fonte** é
editável e versionada; **derivado** nunca é editado à mão, sempre regenerado.

## Camadas

```
dados/
  _pessoais/    FONTE SENSÍVEL (LGPD)  -> pasta inteira gitignorada, nunca publicar
  canonico/     FONTE canônica         -> editável à mão, versionada
outputs/        DERIVADO               -> gerado por script, reproduzível
outputs/backups/  snapshots de rollback (retenção: ~5 mais recentes)
```

Não há pasta `derivado/` dentro de `dados/`: **o derivado é a `outputs/`**.
Nada em `dados/` é gerado por script; tudo ali é fonte.

## dados/_pessoais/ (sensível, fora do git)

| Arquivo | Conteúdo | Origem |
|---|---|---|
| `egressos_dti_2026-07-10.csv` | base completa DTI (48 cursos, nome+matrícula) | DTI/UFRR |
| `egressos_dti_licenciaturas_2026-07-10.csv` | recorte das licenciaturas + grupo_tcc | filtro da anterior |
| `matriculas_por_id.csv` | de-para id do TCC -> matrícula (145) | cruzamento corpus × DTI |
| `CONFERENCIA_DTI_2026-07-10.csv` | listas de conferência (matrícula/orientador/autor) | cruzamento corpus × DTI |

## dados/canonico/ (fonte, versionada)

| Arquivo | Conteúdo | Quem lê |
|---|---|---|
| `egressos_agregado.csv` | totais por habilitação, semestre de saída e situação do TCC | `dashboard.py` (Distribuição, Cobertura, Registros faltantes) |
| `permanencia_agregado.csv` | permanência por habilitação, saídas 2015.1 a 2025.1 | `dashboard.py` (Perfil dos egressos) |
| `ingresso_agregado.csv` | egressos por ano de ingresso, mesmo recorte | `dashboard.py` (Perfil dos egressos) |
| `sexo_proeg.csv` | formados por sexo e curso (PROEG) | `dashboard.py` (Perfil dos egressos) |
| `agregados_meta.json` | data e totais da geração | `dashboard.py` (rodapé e avisos) |
| `egressos_serie_historica.csv` | egressos acumulados por período/curso; col. `fonte` (PROEG / DTI 2025.2) | referência (PROEG); não lido pelo dashboard desde a migração p/ DTI (10/07/2026) |
| `egressos_por_curso.csv` | total de egressos por curso | referência (PROEG); não lido pelo dashboard |
| `egressos_por_ano.csv` | egressos por curso e ano | referência (PROEG); não lido pelo dashboard |
| `de_para_cursos_proeg.csv` | mapa nome PROEG -> curso_det -> grupo_tcc (escopo do estudo) | referência de normalização |

Os cinco arquivos de totais são **gerados** por `gerar_agregados_dti.py`. Nenhuma
linha é uma pessoa (decisão do coordenador, 17/12/2026). Rode de novo a cada
importação do corpus ou base nova da DTI.

Permanência e sexo são publicados, só em totais (decisão do coordenador, 17/12/2026).
O ano de ingresso (`ingresso_agregado.csv`) não é versionado: fica só no Drive.

O painel lê `outputs/publico/corpus_painel.csv`, com o autor por sigla, gerado por
`gerar_corpus_publico.py` depois de `analise_corpus.py`. O corpus com nomes, os
backups e os relatórios ficam só no Drive (ver `.gitignore`).

A lista com nomes virou `_pessoais/egressos_interno.csv`, gerada por
`gerar_egressos_publico.py`. É de uso interno e alimenta a planilha da equipe
(`gerar_base_aluno.py`). **Nunca publicar.**

## Corpus de TCCs (fonte + derivado)

| Arquivo | Camada | Quem gera | Quem lê |
|---|---|---|---|
| `outputs/corpus_tccs_consolidado.csv` | fonte (montada) | `importar_catalogacao.py` | `analise_corpus.py` |
| `outputs/analise/corpus_tccs_analisado.csv` | DERIVADO | `analise_corpus.py` | `dashboard.py`, `analise_por_curso.py` |
| `outputs/analise/cobertura_por_curso.csv` | DERIVADO | cálculo de cobertura | relatório |
| `outputs/analise/*.png`, `*.md`, `*.txt` | DERIVADO | pipeline | relatórios |

## Pipeline vivo (ordem de execução)

```
nova catalogação (CSV do formulário)
        │  importar_catalogacao.py   (limpa nomes/banca, dedup, anexa)
        ▼
outputs/corpus_tccs_consolidado.csv
        │  analise_corpus.py          (tópicos LDA, clusters, indígena; descarta matricula)
        ▼
outputs/analise/corpus_tccs_analisado.csv ──> dashboard.py (Streamlit / nuvem)
        │  analise_por_curso.py       (sub-temas por curso)
        ▼
outputs/analise/analise_por_curso.{md,json}
```

QA: `verifica_inconsistencias.py`. Scripts one-off já cumpridos: `scripts/legado/`.

## LGPD em uma linha

Dado pessoal (nome, matrícula) só em `dados/_pessoais/` (gitignorado). O
consolidado e o analisado são limpos; `analise_corpus.py` tem filtro que
descarta `matricula` caso ela reapareça por engano. Nada com dado pessoal vai
para o GitHub nem para o dashboard.
