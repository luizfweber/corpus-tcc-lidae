# Roteiro de verificação do dashboard (equipe LIDAE/NECPF)

> Checklist rápido para conferir as abas que usam dados de egressos, depois de
> qualquer atualização. Feito em 10/07/2026. Os números de referência valem para
> o corpus de 321 TCCs e a base de egressos da DTI de 10/07/2026; se o corpus
> mudou, os valores mudam junto (confira a tendência, não o número exato).

**App público:** https://corpus-tcc-lidae.streamlit.app
**Fonte de egressos (todas as abas):** base individual da DTI, deduplicada por
matrícula, sem matrícula publicada.

## 0. Antes de começar

- [ ] O app abre e mostra o cabeçalho "Corpus de TCCs, Licenciaturas UFRR" com
      os KPIs no topo (TCCs, Grupos, Mediana de páginas, etc.).
- [ ] O menu lateral "Navegação" lista as três abas de egressos:
      **Distribuição**, **Cobertura de Coleta** e **Registros faltantes**.

## 1. Aba "Distribuição"

Rolar até a seção **"Egressos × TCCs cadastrados, por curso (ano a ano)"**.

- [ ] A legenda diz "egressos (**base DTI**, por ano de saída/colação)".
- [ ] Ao escolher um **Curso** e uma **Faixa de anos**, o gráfico mostra duas
      barras por ano: **Egressos (DTI)** e **TCCs cadastrados**.
- [ ] A tabela abaixo tem colunas Ano, Egressos, TCCs cadastrados, Cobertura.
- [ ] Conferência pontual: em **Insikiran**, ano **2022**, deve haver
      ~51 egressos e ~25 TCCs.

## 2. Aba "Cobertura de Coleta"

- [ ] A legenda diz "Cobertura = TCCs coletados ÷ **egressos da DTI**".
- [ ] Existe o seletor **Período**: "Janela 2015–2025" (padrão) e "Todos os anos".
- [ ] Na janela 2015–2025, a **Cobertura global** é ~**18,6%**.
- [ ] A tabela por curso, do maior para o menor, começa por
      **História (~56%)** e **Música (~48%)**; termina com
      **Geografia, Química, Física e Artes Visuais em 0%** (ainda sem coleta).
- [ ] O gráfico "Egressos (DTI) e TCCs coletados, por ano" mostra duas linhas.

## 3. Aba "Registros faltantes" (só totais desde 17/12/2026)

- [ ] **NÃO deve existir nome nem matrícula de egresso.** Se aparecer, PARE e avise.
- [ ] Filtros: **Período**, **Curso ou habilitação**, **Ano** e **Semestre**.
- [ ] No recorte do projeto, sem outros filtros: 1.428 egressos, 248 catalogados,
      629 só com título na DTI e 551 sem título.
- [ ] Não aparece o aviso de totais gerados com outro número de TCCs. Se aparecer,
      rodar `gerar_agregados_dti.py`.

## 3b. Nomes de alunos (desde 17/12/2026)

- [ ] Em todas as abas, o autor do TCC aparece **por sigla** (ex.: M.S.L.).
- [ ] A aba "Perfil dos egressos" **não aparece** no app público. Ela existe só no
      computador da equipe, até a consulta ao Comitê de Ética.

## 4. O que fazer se algo estiver errado

- **Matrícula aparecendo em qualquer aba:** falha grave de LGPD. Avisar
      imediatamente e não compartilhar a tela/print.
- **Aviso "Totais de egressos não encontrados":** rodar `gerar_agregados_dti.py`
      e publicar os arquivos de `dados/canonico/`.
- **Números muito diferentes do esperado:** provável atualização do corpus ou da
      base de egressos. Conferir a data no rodapé dos registros e no Leia-me
      (`dados/LEIA-ME_egressos_DTI.md`).
- **Curva de TCCs por ano:** nunca ler como "aumento de produção docente"; ela
      reflete disponibilidade do acervo coletado (CLAUDE.md §4).

## Lembretes de método (indício, não veredito)

- Egresso da DTI = **saída/colação**, evento distinto da **defesa** do TCC.
- "Faltante" casa egresso e TCC **por nome**: pode haver homônimo ou grafia
      diferente. É indício para orientar a coleta, não prova de ausência.
- Tudo é exploratório, não censitário; o corpus é um piloto desbalanceado.
