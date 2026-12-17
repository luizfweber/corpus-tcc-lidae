# Registro: base de egressos UFRR (DTI, 10/07/2026)

## Identificação da fonte

- **Arquivo:** `_pessoais/egressos_dti_2026-07-10.csv` (todos os arquivos com
  dado pessoal ficam em `dados/_pessoais/`, pasta inteira gitignorada; cópia do
  original em `[Projeto de pesquisa] UFRR - TCCs/Dados da pesquisa inicial - PROEG/`)
- **Origem:** DTI/UFRR, atendendo solicitação da pesquisa LIDAE/NECPF
- **Data de recebimento:** 10/07/2026
- **Abrangência:** todos os cursos de graduação da UFRR (48 cursos), não apenas
  as licenciaturas

## ⚠️ Dados pessoais (LGPD)

O arquivo contém **nome completo e matrícula** de estudantes. Por isso ele está
no `.gitignore` e **não pode ser versionado no repositório público** nem usado
diretamente no dashboard sem agregação/anonimização. Apenas este Leia-me (sem
dados pessoais) é versionado.

## Estrutura (9 colunas)

| Coluna | Conteúdo |
|---|---|
| `#` | número sequencial da linha |
| `curso_nome` | curso (48 valores; ver observações) |
| `curso_habilitacao` | habilitação, quando houver (ex.: `INGLÊS v. I`, `INTERCULTURAL INDÍGENA - HAB. CIÊNCIAS DA NATUREZA`, `QUÍMICA v. II`); `v. I/II/III` parecem indicar versões de currículo |
| `pessoa_nome` | nome completo do egresso (dado pessoal) |
| `discente_matricula` | matrícula (dado pessoal; chave para deduplicar) |
| `titulo` | título do TCC, quando registrado no sistema |
| `orientador` | orientador do TCC, quando registrado |
| `afastamento_permanente` | período de saída definitiva (formato `AAAA.S`) |
| `matriculas_validas` | conjunto de períodos com matrícula ativa (formato `{2024.2,2024.1,...}`) |

## Números gerais (como foram obtidos: contagem direta no CSV, sem filtro)

- **15.428 linhas** | **14.244 matrículas distintas** | 13.933 nomes distintos
  (linhas > matrículas porque há estudantes com **2 registros de TCC**; 116
  casos nas licenciaturas)
- **Com título de TCC:** 6.304 linhas | com orientador: 6.285
- **Período de saída:** 1984 a 2099 (ver artefatos) | 670 linhas sem valor
- **Licenciaturas do corpus TCC:** 5.587 linhas | 5.465 matrículas distintas |
  1.166 com título de TCC (21%)

## Artefatos e pendências da fonte (preservar, não corrigir em silêncio)

1. **`afastamento_permanente = 2099`** em alguns registros: valor sentinela do
   sistema, não é ano real. Tratar como ausente na análise, preservar no dado.
2. **670 linhas sem `afastamento_permanente`**: não imputar; excluir das
   estatísticas por ano (CLAUDE.md §2).
3. **A definição de "egresso" usada pela DTI não veio explicitada.** Não se sabe
   ainda se a extração inclui apenas formados (colação de grau) ou também outras
   formas de saída. **Confirmar com a DTI/PROEG antes de usar como denominador
   de cobertura.**
4. **Duplicidade por matrícula** (mesma pessoa com 2 títulos de TCC): decidir
   regra de contagem, egresso conta 1 vez; TCC pode contar 2.
5. **Granularidade de curso difere da série histórica PROEG** (`canonico/egressos_serie_historica.csv`):
   ex. aqui `LICENCIATURA INTERCULTURAL` aparece como curso + 3 habilitações e
   também como 3 cursos separados; Letras tem habilitações com sufixo `v. I/II`.
   Será preciso um **de/para** novo (análogo ao `canonico/de_para_cursos_proeg.csv`).
6. **Reconciliação com a série histórica (4.544) ainda não feita**, os totais
   desta base individual devem ser confrontados com os acumulados da PROEG antes
   de substituir qualquer número canônico (CLAUDE.md §5, §6).

## Valor para a pesquisa

- Base **individual** (um egresso por linha): permite recompor qualquer janela
  temporal sem depender de acumulados.
- `titulo` + `orientador` permitem **casar egresso ↔ TCC coletado** (validação
  da coleta NECPF e detecção de TCCs existentes ainda não coletados).
- `curso_habilitacao` destrava a cobertura **por habilitação** (Letras,
  Insikiran, LEDUCARR, Química).

## Recorte das licenciaturas do estudo (10/07/2026)

`_pessoais/egressos_dti_licenciaturas_2026-07-10.csv` (na pasta vedada): filtro da
base completa contendo só os cursos da pesquisa, com coluna `grupo_tcc`
adicionada. Regras de escopo idênticas ao `canonico/de_para_cursos_proeg.csv`:
EaD excluído (Matemática EAD, Geografia EAD, Informática EAD);
LETRAS - LIBRAS excluído (bacharelado). **5.514 linhas, 5.393 matrículas,
1.093 com título de TCC.** Por grupo (linhas/matrículas/com TCC):
Pedagogia 1294/1294/99 · Letras 872/818/212 · História 600/600/23 ·
Insikiran 586/578/258 · Geografia 524/516/97 · Cs. Biológicas 516/515/156 ·
Química 338/337/62 · Matemática 326/322/56 · LEDUCARR 160/160/8 ·
Física 151/126/52 · Artes Visuais 81/81/5 · Música 66/46/65.

Nota: em Música há mais títulos de TCC (65) do que matrículas (46), parte dos
egressos tem 2 registros de TCC (ver artefato 4).

## Vínculo TCC ↔ matrícula (crosswalk, 10/07/2026)

`_pessoais/matriculas_por_id.csv` (gitignorado): de-para `id` (do corpus de TCCs) →
`matricula` (RA oficial da DTI), para os **145 TCCs** confirmados por autor +
título. Fica **fora** do consolidado justamente para não expor dado pessoal no
dashboard/GitHub. Para análises que precisem da matrícula, faça o merge local
por `id`. O consolidado permanece limpo (sem coluna de matrícula), e
`analise_corpus.py` tem filtro de defesa que descarta `matricula` caso ela
reapareça por engano.

## Série histórica estendida até 2025.2 (10/07/2026)

A `canonico/egressos_serie_historica.csv` ganhou o **período 6 = "2025.2"** e uma coluna
`fonte`. Os 81 egressos de 2025.2 das licenciaturas (que a PROEG, parando em
2025.1, não tinha) foram incorporados a partir da DTI, marcados como
`fonte = DTI 2026-07-10`; as linhas anteriores seguem `fonte = PROEG`. Os 2
egressos de Letras "Português/Inglês" (habilitação sem correspondência na série)
entraram como **linha nova** marcada, sem forçar numa habilitação existente (§2).
Backup em `outputs/backups/egressos_serie_historica_pre_2025.2_*.csv`.

## Semestre de ingresso derivado (17/12/2026)

**Regra (decisão do coordenador):** o ingresso é o primeiro semestre listado em
`matriculas_validas`. É provisória, até a DTI enviar o campo oficial. Script:
`gerar_ingresso_dti.py`. Saída: `_pessoais/ingresso_derivado_licenciaturas.csv`.

| Conferência (por matrícula) | Todas | Saída de 2015.1 a 2025.1 |
|---|--:|--:|
| Egressos | 5.273 | 1.428 |
| Com ingresso derivado | 4.492 | 1.428 |
| Ingresso posterior à saída | 38 | 0 |
| Comparáveis com o ano no início da matrícula | 3.947 | 927 |
| Mesmo ano | 3.335 (84,5%) | 892 (96,2%) |

No recorte, as 35 diferenças são de um ano. Os 781 sem ingresso têm lista vazia na
fonte e não foram imputados. Fora do recorte, usar com cautela. Quem reingressou
com nova matrícula pode aparecer com a entrada mais recente.

### Marcação do que precisa de verificação posterior

| `situacao_ingresso` | Significado | Todas | Recorte |
|---|---|--:|--:|
| `provisório` | Regra aplicada, sem conflito. Falta a confirmação da DTI | 3.854 | 1.393 |
| `conferir` | Conflito com a saída ou com o ano da matrícula | 638 | 35 |
| `ausente` | Lista vazia na fonte | 781 | 0 |

`verificar_motivos` diz o que conferir em cada linha, inclusive saída, habilitação e
grau do curso. Vazio não significa dado confirmado: o ingresso segue provisório.
A lista geral de pendências está em `DIAGNOSTICO_ACERVO_TCC.md`, seção 6.

## Próximos passos (combinados em 10/07/2026)

- [ ] Ajustar/normalizar os dados com o pesquisador (nomes de curso, de/para)
- [ ] Confirmar com DTI/PROEG a definição de egresso da extração
- [x] Estender a série histórica com 2025.2 (feito, fonte marcada)
- [ ] Reconciliar totais com `canonico/egressos_serie_historica.csv`
- [ ] Gerar agregados anonimizados (por curso × ano) para uso no dashboard
