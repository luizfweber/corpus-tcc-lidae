#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Dashboard interativo do corpus de TCCs das Licenciaturas UFRR (LIDAE)
Executar:  streamlit run dashboard.py

Princípios do projeto: exploratório (não censitário), mediana p/ páginas,
nunca imputar, sempre declarar denominador e exclusões, indício ≠ conclusão.
"""
from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from rapidfuzz import fuzz  # wheels pré-compilados (substitui fuzzywuzzy+Levenshtein)
import re, unicodedata, json
from streamlit_option_menu import option_menu
import plotly.io as pio
import networkx as nx
from collections import Counter

# ─────────────────────────────────────────────────────────────────────────────
# FONTE PADRÃO: Source Sans Pro (padrão do Streamlit), aplicada à interface
# (CSS) e aos gráficos (Plotly). Mantém o mesmo tipo em todo o dashboard.
# (No Google Fonts a família atual chama-se "Source Sans 3".)
# ─────────────────────────────────────────────────────────────────────────────
FONTE = "'Source Sans Pro', 'Source Sans 3', system-ui, -apple-system, 'Segoe UI', sans-serif"
# (o template "necpf" definido após a PALETA aplica a fonte aos gráficos)

# ─────────────────────────────────────────────────────────────────────────────
BASE = Path(__file__).parent
# versão pública: autor por sigla (gerar_corpus_publico.py)
CSV = BASE / "outputs" / "publico" / "corpus_painel.csv"

# ─────────────────────────────────────────────────────────────────────────────
# PALETA DE CORES: Identidade Visual NECPF
# ─────────────────────────────────────────────────────────────────────────────
# Verde-floresta (institucional), Azul-teal, Âmbar, Terracota
PALETA = ["#1B5E3B",   # Verde-floresta (1)
          "#1A7A8A",   # Azul-teal (2)
          "#D4A017",   # Âmbar (3)
          "#C1440E",   # Terracota (4)
          "#468A66",   # Verde médio (5)
          "#5FA9B5",   # Teal claro (6)
          "#88660E",   # Âmbar profundo (7)
          "#DF7B53"]   # Terracota clara (8)

# ─────────────────────────────────────────────────────────────────────────────
# TEMPLATE PLOTLY "NECPF": aplica a identidade visual aos gráficos:
# paleta categórica (§5.1), escala sequencial verde (§5.2), divergente (§5.3),
# fundo transparente, grades/eixos em neutros, títulos em verde-floresta, fonte.
# Combinado com o template base ("plotly+necpf") p/ herdar bons padrões.
# ─────────────────────────────────────────────────────────────────────────────
SEQ_NECPF = ["#E8F1EC", "#9FC6AE", "#468A66", "#1B5E3B", "#103A25"]   # sequencial §5.2
DIV_NECPF = ["#7C2C09", "#D45D2E", "#FBEAE3", "#93C6CE", "#114E5A"]   # divergente §5.3
CINZA_NEUTRO = "#DEE1DB"   # neutro-200 (ex.: categoria "sem menção")

def _escala(cores):
    n = len(cores)
    return [[i / (n - 1), c] for i, c in enumerate(cores)]

_necpf = go.layout.Template()
_necpf.layout = go.Layout(
    font=dict(family=FONTE, color="#363A33", size=13),       # neutro-700
    title=dict(font=dict(family=FONTE, color="#1B5E3B")),    # verde-floresta
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    colorway=PALETA,                                         # categórica §5.1
    xaxis=dict(gridcolor=CINZA_NEUTRO, linecolor="#C2C7BE",
               zerolinecolor=CINZA_NEUTRO, tickfont=dict(color="#4E534A")),
    yaxis=dict(gridcolor=CINZA_NEUTRO, linecolor="#C2C7BE",
               zerolinecolor=CINZA_NEUTRO, tickfont=dict(color="#4E534A")),
    legend=dict(font=dict(family=FONTE, color="#363A33")),
    colorscale=dict(sequential=_escala(SEQ_NECPF),
                    diverging=_escala(DIV_NECPF)),
)
pio.templates["necpf"] = _necpf
pio.templates.default = "plotly+necpf"

# ─────────────────────────────────────────────────────────────────────────────
# HABILITAÇÕES: cursos AGREGADOS em grupo_tcc (Insikiran, LEDUCARR, Letras) têm
# sub-habilitação distinta. Mapeia curso_fonte → rótulo;
# os demais cursos permanecem pelo grupo_tcc.
# ─────────────────────────────────────────────────────────────────────────────
SPLIT_HABILITACAO = {
    "Insikiran – Ciências da Natureza": "Insikiran — Ciências da Natureza",
    "Insikiran – Ciências Sociais":     "Insikiran — Ciências Sociais",
    "Insikiran – Comunicação e Artes":  "Insikiran — Comunicação e Artes",
    "LEDUCARR – Ciências Humanas e Sociais":        "LEDUCARR — Ciências Humanas e Sociais",
    "LEDUCARR – Ciências da Natureza e Matemática": "LEDUCARR — Ciências da Natureza e Matemática",
    "Letras – Inglês":                  "Letras — Inglês (nova estrutura)",
    "Letras – Português":               "Letras — Português (nova estrutura)",
    "Letras – Curso anterior":          "Letras — Hab. Literatura/Português (antiga)",
}

def curso_habilitacao(row):
    """Rótulo de curso desagregado por habilitação (Insikiran, LEDUCARR e Letras)."""
    if row["grupo_tcc"] in ("Insikiran", "LEDUCARR", "Letras"):
        return SPLIT_HABILITACAO.get(row["curso_fonte"], row["grupo_tcc"])
    return row["grupo_tcc"]

# ─────────────────────────────────────────────────────────────────────────────
# NORMALIZAÇÃO DE NOMES (orientadores e pesquisadores)
# ─────────────────────────────────────────────────────────────────────────────
def limpa_nome(s):
    """Remove títulos, diacríticos, pontuação; retorna nome limpo (title case)."""
    s = str(s or "").strip()
    # remove pontuação no final
    s = s.rstrip(".,;:")
    # remove parênteses e conteúdo
    s = re.sub(r"\([^)]*\)", "", s)
    # remove sequências de instituições (Universidade..., UFRR, UFAM, etc. no final com vírgula antes)
    s = re.sub(r",\s*(?:Universidade|Federal|Instituto|UFRR|UFAM|SEED|Curso|Departamento).*$", "", s, flags=re.I)
    # remove títulos académicos
    s = re.sub(r"\b(Prof|Profa|Professor|Professora|Dr|Dra|Doutor|Doutora|"
                r"Me|Msc|Mestrado|Ms|Mestre|Esp|Ph\.?D|PhD|MSc|Ma|Pós-doutor)\b\.?\s*",
                "", s, flags=re.I)
    # remove "em Educação" e similares no final
    s = re.sub(r"\s+(?:em|de Educação|de Educación|de Estudo).*$", "", s, flags=re.I)
    # PRESERVA acentos na exibição (a grafia da fonte é mantida).
    # A remoção de diacríticos ocorre apenas em norm_nome_agressiva (fuzzy matching).
    # remove TODOS os pontos (incluindo iniciais de nomes: J.C. → JC)
    s = s.replace(".", " ")
    # remove pontuação exceto espaço e apóstrofo (preserva d'Acampora, d'Ávila)
    s = re.sub(r"[^\w\s'’]", " ", s)
    # colapsa espaços
    s = re.sub(r"\s+", " ", s).strip()
    # Title Case com conectivos em minúscula (de, da, dos…) e apóstrofo correto
    s = " ".join(_title_palavra(w, i == 0) for i, w in enumerate(s.split()) if w)
    return s

# conectivos de nomes próprios em português: minúsculos (exceto se 1ª palavra)
_CONECTIVOS_NOME = {"de", "da", "do", "das", "dos", "e"}

def _title_palavra(w, primeira):
    """Capitaliza uma palavra de nome; conectivos em minúscula; trata d'Acampora."""
    wl = w.lower()
    if not primeira and wl in _CONECTIVOS_NOME:
        return wl
    for ap in ("'", "’"):
        if ap in w:
            a, b = w.split(ap, 1)
            return a.lower() + ap + (b[:1].upper() + b[1:].lower() if b else "")
    return w[:1].upper() + w[1:].lower()

def norm_nome_agressiva(s):
    """Normaliza para fuzzy matching (uppercase, sem diacríticos)."""
    s = limpa_nome(s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.upper()

def consolida_nomes(nomes_list, threshold=85):
    """Agrupa nomes semelhantes (fuzzy matching) e retorna mapa original→canônico."""
    nomes = [n for n in nomes_list if n and len(str(n).strip()) > 3]
    nomes = list(set(nomes))  # únicos
    nomes.sort(key=len, reverse=True)  # maiores primeiro (nomes mais completos)

    mapa = {}
    usados = set()

    for n in nomes:
        if n in usados:
            continue
        nor = norm_nome_agressiva(n)
        if nor in usados:
            continue
        grupo = [n]
        usados.add(n)
        # procura outros nomes similares
        for m in nomes:
            if m in usados or m == n:
                continue
            nor_m = norm_nome_agressiva(m)
            if fuzz.token_sort_ratio(nor, nor_m) >= threshold:
                grupo.append(m)
                usados.add(m)
        # usa o primeiro (mais completo) como canônico
        canonico = grupo[0]
        for nm in grupo:
            mapa[nm] = canonico

    return mapa

# Rótulos LDA: APROXIMADOS, derivados dos 10 termos mais prováveis.
# Edite as leituras conforme revisão qualitativa.
# Atualizado com K=8 (319 TCCs, re-treino 2026-07-07 após inclusão da catalogação
# de 07/07; K fixado por leitura): rótulos PROVISÓRIOS.
TOPICOS = {
    0: {"rotulo": "Formação docente, estágio e prática pedagógica (provisório)",
        "leitura": "estágio e formação de professores, prática pedagógica na UFRR",
        "termos": "educacao, formacao, estagio, pedagogica, roraima, ufrr, experiencia, docente, processo, projeto"},
    1: {"rotulo": "Saberes tradicionais, saúde e plantas medicinais na comunidade indígena (provisório)",
        "leitura": "conhecimentos tradicionais, saúde e plantas medicinais",
        "termos": "indigena, comunidade, indigenas, educacao, conhecimentos, tradicional, saude, estadual, tambem, plantas"},
    2: {"rotulo": "Educação musical e práticas nas escolas (provisório)",
        "leitura": "ensino de música, contexto escolar e práticas em Boa Vista",
        "termos": "educacao, musica, musical, escolas, vista, contexto, pratica, alem, tambem, praticas"},
    3: {"rotulo": "Artes visuais, performance e temas diversos (difuso, n pequeno) (provisório)",
        "leitura": "tópico pequeno e heterogêneo: performance e cenário artístico, guerra, suicídio",
        "termos": "decada, artes, analise, guerra, suicidio, artistico, performance, visuais, vista, cenario"},
    4: {"rotulo": "Situações-problema e território regional (misto) (provisório)",
        "leitura": "mistura situações-problema (Matemática) com território e desenvolvimento regional",
        "termos": "roraima, atividade, problema, territorio, situacoes, acoes, federal, regiao, vista, desenvolvimento"},
    5: {"rotulo": "História regional de Roraima: Rio Branco, mulheres e povos indígenas (provisório)",
        "leitura": "história de Roraima e do Rio Branco, mulheres, povos indígenas, séculos",
        "termos": "historia, analise, roraima, vista, branco, processo, mulheres, indigenas, social, seculo"},
    6: {"rotulo": "Matemática, língua e leitura na escola indígena (provisório)",
        "leitura": "matemática, língua e leitura no fundamental, jogos e material didático",
        "termos": "indigena, matematica, lingua, jogos, estadual, leitura, comunidade, fundamental, proposta, didatico"},
    7: {"rotulo": "Cultura, artesanato e educação escolar indígena (provisório)",
        "leitura": "cultura e artesanato na escola indígena, cultura local",
        "termos": "educacao, cultura, indigena, escolar, indigenas, comunidade, cultural, roraima, local, artesanato"},
}

# ─────────────────────────────────────────────────────────────────────────────
# GAZETTEER REGIONAL (povos e territórios indígenas de Roraima) + utilitários
# de texto/rede usados pelos relatórios novos. Variantes ortográficas agrupadas
# sob um nome canônico (exibição). Detecção = MENÇÃO, não centralidade.
# ─────────────────────────────────────────────────────────────────────────────
GZ_POVOS = {
    "Macuxi": ["macuxi", "makuxi"],
    "Wapichana": ["wapichana", "wapixana"],
    "Taurepang": ["taurepang", "taulipang"],
    "Ingarikó": ["ingariko", "ingarico"],
    "Patamona": ["patamona"],
    "Yanomami": ["yanomami", "yanomame", "yanomam"],
    "Ye'kwana": ["yekwana", "ye'kwana", "yekuana", "maiongong"],
    "Wai-Wai": ["waiwai", "wai-wai", "wai wai"],
    "Sapará": ["sapara", "zapara"],
    "Pirititi": ["pirititi"],
    "Waimiri-Atroari": ["waimiri", "atroari"],
    "Warao": ["warao"],
    # Pemon e Akawaio: macro-grupos aparentados de Taurepang e Ingarikó,
    # citados nominalmente em TCCs do corpus.
    "Pemon": ["pemon", "pemom"],
    "Akawaio": ["akawaio"],
}
GZ_TERRITORIOS = {
    "Raposa Serra do Sol": ["raposa serra do sol", "raposa-serra do sol",
                            "comunidade raposa"],
    "São Marcos": ["sao marcos"],
    "Terra Indígena Yanomami": ["terra indigena yanomami"],
    "Malacacheta": ["malacacheta"],
    "Tabalascada": ["tabalascada"],
    "Serra da Moça": ["serra da moca"],
    "Waimiri-Atroari (TI)": ["waimiri-atroari"],
    "Ananás": ["ananas"],
        # "Manoá-Pium" aparece no corpus sem hífen; sem a variante com espaço a
    # entrada não casava nenhum TCC. "manoa" cobre as citações à comunidade.
    "Manoá-Pium": ["manoa-pium", "manoa pium", "manoa"],
    "Maturuca": ["maturuca"],
    "Serra da Lua": ["serra da lua"],
    "Jacamim": ["jacamim"],
    "Trombetas-Mapuera": ["trombetas-mapuera", "trombetas mapuera", "mapuera"],
    "Barata/Livramento": ["barata-livramento", "barata livramento", "barata"],
    "Muriru": ["muriru"],
    "Raimundão": ["raimundao"],
    "Canavial": ["canavial"],
    "Olho d'Água": ["olho d'agua", "olho d agua", "olho dagua"],
    "Anta": ["comunidade anta", "anta i", "anta ii"],
    "Laje": ["comunidade laje"],
    "Jatapuzinho": ["jatapuzinho"],
    "Alto Arraia": ["alto arraia"],
    "Boca da Mata": ["boca da mata"],
    "Vila Nova Esperança": ["vila nova esperanca", "vila nova esperança"],
    "Ponta da Serra": ["ponta da serra"],
    "Boqueirão": ["boqueirao"],
}

def _fold_gz(s):
    """minúsculas, sem acento, só [a-z0-9'- ], para casar termos do gazetteer."""
    s = unicodedata.normalize("NFKD", str(s).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9'\- ]", " ", s)).strip()

def _pat_gz(variantes):
    alt = "|".join(re.escape(_fold_gz(v)) for v in variantes)
    return r"(?<![a-z0-9])(?:" + alt + r")(?![a-z0-9])"

def conta_gazetteer(txt_serie, grupos):
    rows = []
    for nome, variantes in grupos.items():
        n = int(txt_serie.str.contains(_pat_gz(variantes), regex=True).sum())
        if n:
            rows.append({"nome": nome, "n": n})
    return (pd.DataFrame(rows).sort_values("n", ascending=False)
            if rows else pd.DataFrame(columns=["nome", "n"]))

def _tem_valor(x):
    s = str(x).strip().lower()
    return s not in ("", "nan", "não informado", "nao informado", "não se aplica",
                     "nao se aplica", "não", "-", "—", "none")

_STOP_KW = {"de", "da", "do", "e", "a", "o", "em", "na", "no", "para", "com",
            "dos", "das", "as", "os"}

def parse_keywords(s):
    """Divide o campo palavras-chave em (grafia_original, chave_normalizada)."""
    out = []
    for p in re.split(r"[.;,\n/]| - ", str(s)):
        original = p.strip(" .;,-")
        if len(original) < 3:
            continue
        chave = unicodedata.normalize("NFKD", original.lower())
        chave = "".join(c for c in chave if not unicodedata.combining(c)).strip()
        if not chave or chave in _STOP_KW:
            continue
        out.append((original, chave))
    return out

_NAO_KW = re.compile(r'^\s*n[ãa]o\s*(info|se aplica)', re.I)

def split_palavras_chave(val):
    """Separa as palavras-chave preservando a grafia, detectando o separador por
    entrada (; , quebra de linha ou ponto). Espelha o relatorio_palavras_chave.xlsx."""
    if not _tem_valor(val):
        return []
    s = str(val).strip()
    if _NAO_KW.match(s):
        return []
    s = re.sub(r'^\s*palavras?[\s-]*chave[\s]*[:\-–]?\s*', '', s, flags=re.I)
    if ";" in s:
        partes = re.split(r"[;\n]", s)
    elif "\n" in s:
        partes = s.split("\n")
    elif "," in s:
        partes = s.split(",")
    else:
        partes = s.split(".")
    return [t for t in (p.strip().strip(".;,").strip() for p in partes) if t]

_INST_KW = ("universidade", "federal", "instituto", "faculdade", "campus",
            "departamento", "ufrr", "uerr", "ifrr", "secretaria", "colegiado")

_TITULO_BANCA = re.compile(
    r'^[\s,;\.ª°]*(?:Professor[a]?\s*(?:Dr\.?a?\.?\s*|Me\.?\s*|M\.?Sc\.?\s*)?'
    r'|Prof\.?[ao]?\.?\s*(?:Dr\.?a?\.?\s*|Me\.?\s*|M\.?Sc\.?\s*|MSc\.?\s*|Mcs\.?\s*|Mc\.?\s*)?'
    r'|Dr\.?[ao]?\.?\s*|Me\.?\s*|M\.?Sc\.?\s*|MSc\.?\s*|Mcs\.?\s*|Mc\.?\s*'
    r'|Esp(?:ecialista)?\.?\s*|Mestre\s*|Doutor[a]?\s*)+',
    re.IGNORECASE
)
_NAO_INFO = re.compile(r'^n[ãa]o\s*inform', re.IGNORECASE)

def parse_banca(val):
    """Extrai nomes de examinadores do campo de banca (texto livre)."""
    if not _tem_valor(val):
        return []
    seen, out = set(), []
    for p in re.split(r"[;\n|]|,| e ", str(val)):
        p = p.strip()
        if not p or _NAO_INFO.match(p):
            continue
        nm = _TITULO_BANCA.sub('', p).strip()
        nm = limpa_nome(nm)
        if not nm:
            continue
        low = _fold_gz(nm)
        if any(w in low for w in _INST_KW):
            continue
        if len(nm.split()) >= 2 and len(nm) > 5 and nm not in seen:
            seen.add(nm)
            out.append(nm)
    return out

def fig_rede(G, cor_no=PALETA[1]):
    """Grafo de rede em Plotly (layout spring). Nós dimensionados por 'size'."""
    if G.number_of_nodes() == 0:
        return None
    pos = nx.spring_layout(G, seed=42, k=0.7)
    ex, ey = [], []
    for a, b in G.edges():
        x0, y0 = pos[a]; x1, y1 = pos[b]
        ex += [x0, x1, None]; ey += [y0, y1, None]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=ex, y=ey, mode="lines",
                             line=dict(width=0.6, color="#C2C7BE"), hoverinfo="none"))
    xs, ys, sizes, hov = [], [], [], []
    for n in G.nodes():
        x, y = pos[n]; xs.append(x); ys.append(y)
        s = G.nodes[n].get("size", 1); sizes.append(s)
        hov.append(f"{n} ({s})")
    # cor por nó (atributo 'cor') ou cor única de fallback
    cores = [G.nodes[n].get("cor", cor_no) for n in G.nodes()]
    fig.add_trace(go.Scatter(
        x=xs, y=ys, mode="markers+text", text=list(G.nodes()),
        textposition="top center", textfont=dict(size=10),
        marker=dict(size=[9 + 3 * s for s in sizes], color=cores,
                    line=dict(width=1, color="white")),
        hovertext=hov, hoverinfo="text"))
    fig.update_layout(showlegend=False, height=520,
                      xaxis=dict(visible=False), yaxis=dict(visible=False),
                      margin=dict(l=10, r=10, t=10, b=10))
    return fig

# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(page_title="TCCs Licenciaturas UFRR (LIDAE)",
                   page_icon="📚", layout="wide")

# Fonte única (Source Sans Pro) em toda a interface: títulos, textos, tabelas,
# sidebar, menu de navegação, widgets. Os gráficos Plotly usam a mesma via template.
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Sans+3:wght@400;600;700&display=swap');
html, body, [class*="css"], [class*="st-"], .stApp, .stMarkdown,
.stDataFrame, .stMetric, button, input, select, textarea,
[data-testid="stSidebar"], [data-testid="stMetricValue"],
[data-testid="stMetricLabel"] {
    font-family: 'Source Sans Pro', 'Source Sans 3', system-ui, -apple-system, 'Segoe UI', sans-serif !important;
}
</style>
""", unsafe_allow_html=True)


@st.cache_data
def carregar(mtime: float = 0.0):
    # 'mtime' SEM underscore: entra na chave do cache (com underscore o Streamlit
    # ignora o argumento e o cache nunca invalida → dados velhos na nuvem).
    df = pd.read_csv(CSV)
    df["ano_num"] = pd.to_numeric(df["ano_num"], errors="coerce")
    df["pag_num"] = pd.to_numeric(df["pag_num"], errors="coerce")
    df["tem_indigena"] = df["tem_indigena"].astype(str).str.lower().isin(
        ["true", "1", "sim", "verdadeiro"])
    df["topico_dom"] = pd.to_numeric(df["topico_dom"], errors="coerce")

    # LIMPA orientadores: remove títulos (Prof., Dr., etc.) e pontos
    df["orientador"] = df["orientador"].apply(lambda x: limpa_nome(x) if pd.notna(x) else x)
    # consolida nomes de orientadores (threshold mais alto = mais conservador)
    mapa_orient = consolida_nomes(df["orientador"].dropna().unique(), threshold=85)
    df["orientador"] = df["orientador"].map(lambda x: mapa_orient.get(x, x) if pd.notna(x) else x)

    # LIMPA pesquisadores: remove pontos e variações
    df["pesquisador"] = df["pesquisador"].apply(lambda x: limpa_nome(x) if pd.notna(x) else x)
    # consolida nomes de pesquisadores (threshold mais baixo = mais permissivo para variações)
    mapa_pesq = consolida_nomes(df["pesquisador"].dropna().unique(), threshold=78)
    df["pesquisador"] = df["pesquisador"].map(lambda x: mapa_pesq.get(x, x) if pd.notna(x) else x)

    return df


@st.cache_data
def carregar_por_curso(mtime: float = 0.0):
    """Lê o JSON gerado por analise_por_curso.py (fonte única). None se ausente.
    'mtime' (sem underscore) entra na chave do cache para invalidar quando o
    JSON muda."""
    p = BASE / "outputs" / "analise" / "analise_por_curso.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


_PC_JSON = BASE / "outputs" / "analise" / "analise_por_curso.json"


def _fold_nome(s):
    """Chave de nome sem acento/caixa/pontuação, só para casar egresso × autor."""
    s = unicodedata.normalize("NFKD", str(s).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s)).strip()


CANON = BASE / "dados" / "canonico"
AGREGADOS_META = CANON / "agregados_meta.json"


@st.cache_data
def carregar_agregados(chave: str = ""):
    """TOTAIS de egressos gerados por gerar_agregados_dti.py. Nenhuma linha é uma
    pessoa: nomes e matrículas ficam só em dados/_pessoais/, fora do repositório.
    Devolve None se os arquivos não existem. 'chave' invalida o cache."""
    if not AGREGADOS_META.exists() or not (CANON / "egressos_agregado.csv").exists():
        return None
    out = {"situacao": pd.read_csv(CANON / "egressos_agregado.csv")}
    # perfil: permanência e sexo são públicos, só em totais (decisão do coordenador,
    # 17/12/2026). O ano de ingresso fica só no computador da equipe
    for k, a in (("permanencia", "permanencia_agregado.csv"),
                 ("ingresso", "ingresso_agregado.csv"), ("sexo", "sexo_proeg.csv"),
                 ("area", "perfil_area.csv")):
        if (CANON / a).exists():
            out[k] = pd.read_csv(CANON / a)
    out["meta"] = json.loads(AGREGADOS_META.read_text(encoding="utf-8"))
    return out


AGREG = carregar_agregados(
    chave=str(AGREGADOS_META.stat().st_mtime) if AGREGADOS_META.exists() else "ausente")
AVISO_SEM_AGREGADOS = ("Totais de egressos não encontrados em dados/canonico/. "
                       "Rode `python3 gerar_agregados_dti.py`.")
NOTA_HABILITACAO = (
    "Habilitação conforme a base da DTI (10/07/2026). Em Letras, os cursos duplos "
    "contam na língua estrangeira. **Dados em verificação:** em Ciências Biológicas e "
    "Geografia, parte dos registros não informa se é licenciatura ou bacharelado, "
    "o que pode aumentar o número de egressos.")


def curso_hab(row):
    """Habilitação no mesmo rótulo dos totais da DTI."""
    g, c = row["grupo_tcc"], str(row["curso_fonte"])
    if g in ("Insikiran", "LEDUCARR"):
        return c.replace(" – ", " — ")
    if g == "Letras":
        return "Letras — Inglês" if "Inglês" in c else "Letras — Português/Literatura"
    return g


df = carregar(mtime=CSV.stat().st_mtime)
N_TOTAL = len(df)

# curso desagregado por habilitação (Insikiran, LEDUCARR e Letras); usado em filtros e gráficos
df["curso_det"] = df.apply(curso_habilitacao, axis=1)
df["curso_hab"] = df.apply(curso_hab, axis=1)


# ─────────────────────────────────────────────────────────────────────────────
# MANUTENÇÃO DO GAZETTEER
# O dicionário de povos e territórios é curado à mão, mas o corpus cresce. Esta
# verificação varre o texto atrás de nomes próprios introduzidos pelas fórmulas
# usuais ("comunidade indígena X", "Terra Indígena X", "povo X") e sinaliza os
# que ainda não constam do dicionário. É um alerta de manutenção, não uma
# detecção automática de etnônimo: o que ela aponta precisa de conferência.
# ─────────────────────────────────────────────────────────────────────────────
_GZ_MAI = r"[A-ZÁÂÃÀÉÊÍÓÔÕÚÜÇ][a-zá-úâêôãõç'’-]{2,}"
_GZ_CON = r"(?:\s+(?:d[aeo]s?|e)\b)?"
_GZ_NOME = _GZ_MAI + r"(?:" + _GZ_CON + r"\s+" + _GZ_MAI + r"){0,2}"
_GZ_PADROES = [
    (r"(?i:comunidades?)\s+(?i:ind[íi]gena\s+)?(" + _GZ_NOME + r")", "comunidade"),
    (r"(?i:terra\s+ind[íi]gena)\s+(" + _GZ_NOME + r")", "terra indígena"),
    (r"(?i:maloca)\s+(" + _GZ_NOME + r")", "maloca"),
    (r"(?i:aldeia)\s+(" + _GZ_NOME + r")", "aldeia"),
    (r"(?i:povos?|etnia)\s+(" + _GZ_MAI + r")", "povo/etnia"),
    (r"(?i:regi[ãa]o)\s+(?:d[aeo]\s+)?(" + _GZ_NOME + r")", "região"),
]
_GZ_GENERICO = {
    "indigena", "indigenas", "amazonica", "amazonia", "norte", "sul", "leste",
    "oeste", "brasil", "roraima", "boa vista", "serras", "serra", "escolar",
    "estadual", "escola", "local", "rural", "urbana", "brasileira", "brasileiro",
    "nacional", "municipio", "terra", "terras", "povo", "povos",
}


@st.cache_data
def candidatos_gazetteer(chave: str = "", minimo: int = 2):
    """Nomes citados no corpus que ainda não estão no gazetteer, com o nº de TCCs
    em que aparecem. 'chave' (sem underscore) invalida o cache quando o CSV muda."""
    cobertos = set()
    for grupo in (GZ_POVOS, GZ_TERRITORIOS):
        for nome, variantes in grupo.items():
            cobertos.add(_fold_gz(nome))
            cobertos |= {_fold_gz(v) for v in variantes}
    achados = {}
    for r in df.itertuples():
        txt = re.sub(r"\s+", " ", f"{r.titulo} {r.resumo} {r.palavras_chave}")
        for padrao, tipo in _GZ_PADROES:
            for m in re.finditer(padrao, txt):
                nome = _fold_gz(m.group(1))
                # remove prefixos repetidos ("Indígena de Alto Arraia" -> "alto arraia")
                nome = re.sub(r"^(?:(?:indigena|indigenas|d[aeo]s?|e)\s+)+", "", nome)
                if not nome or nome in cobertos or nome in _GZ_GENERICO:
                    continue
                # descarta recorte geográfico genérico ("Norte do Brasil")
                if nome.split()[0] in _GZ_GENERICO:
                    continue
                # descarta pedaço de nome já coberto (ex.: "Serra do Sol" de
                # "Raposa Serra do Sol", ou "Olho" de "Olho d'Água")
                if any(nome in c or c.startswith(nome + " ") for c in cobertos):
                    continue
                achados.setdefault((nome, tipo), set()).add(r.id)
    linhas = [{"nome": n, "tipo": t, "n": len(ids)}
              for (n, t), ids in achados.items() if len(ids) >= minimo]
    return (pd.DataFrame(linhas).sort_values("n", ascending=False)
            if linhas else pd.DataFrame(columns=["nome", "tipo", "n"]))

# ─────────────────────────────────────────────────────────────────────────────
# ORDEM CANÔNICA DE CURSOS: fixa em TODO o dashboard: por nº de TCCs (desc).
# Evita que cada gráfico/lista organize os cursos de forma diferente.
# ─────────────────────────────────────────────────────────────────────────────
ORDEM_CURSOS = df["grupo_tcc"].value_counts().index.tolist()
ORDEM_CURSOS_DET = df["curso_det"].value_counts().index.tolist()  # nível habilitação

# rótulos de coluna para as listagens
ROTULOS_COLS = {
    "id": "id", "grupo_tcc": "Curso", "curso_det": "Curso",
    "titulo": "Título", "autor": "Autor (sigla)",
    "orientador": "Orientador", "pesquisador": "Pesquisador",
    "ano_num": "Ano", "pag_num": "Páginas", "topico_rotulo": "Tópico",
    "tem_indigena": "Menção indígena", "situacao_banca": "Situação banca",
    "n_membros_banca": "Nº membros",
}


def lista_tccs(dados, key, cols):
    """Lista de TCCs com controles de ORDENAÇÃO e seleção de colunas.
    Ordenar por 'Curso' respeita a ordem canônica (nº de TCCs desc)."""
    if dados.empty:
        st.info("Nenhum TCC para listar com os filtros atuais.")
        return
    cset = [c for c in cols if c in dados.columns]
    c1, c2, c3 = st.columns([2, 1, 3])
    ordenar = c1.selectbox("Ordenar por", cset, key=f"{key}_s",
                           format_func=lambda c: ROTULOS_COLS.get(c, c))
    asc = c2.radio("Direção", ["crescente", "decrescente"], key=f"{key}_d",
                   horizontal=True) == "crescente"
    mostrar = c3.multiselect("Colunas exibidas", cset, default=cset,
                             key=f"{key}_c",
                             format_func=lambda c: ROTULOS_COLS.get(c, c)) or cset

    d = dados.copy()
    if ordenar in ("grupo_tcc", "curso_det"):
        ordem = ORDEM_CURSOS_DET if ordenar == "curso_det" else ORDEM_CURSOS
        d["_o"] = pd.Categorical(d[ordenar], categories=ordem, ordered=True)
        d = d.sort_values(["_o", "id"], ascending=[asc, True]).drop(columns="_o")
    else:
        d = d.sort_values(ordenar, ascending=asc, na_position="last")

    # Ano/páginas como texto puro → sem separador de milhar (ex.: 2023, não 2.023)
    for c in ("ano_num", "pag_num"):
        if c in d.columns:
            d[c] = d[c].apply(lambda x: "" if pd.isna(x) else str(int(x)))
    st.caption(f"{len(d)} TCCs.")
    st.dataframe(d[mostrar].rename(columns=ROTULOS_COLS),
                 use_container_width=True, hide_index=True, height=340)


def lista_faltando(dados, col, rotulo, key):
    """Expander com os TCCs sem o campo `col` no cadastro do NECPF.
    Ausência = lacuna de coleta, não inexistência (não imputar)."""
    if col in ("ano_num", "pag_num"):
        falta = dados[dados[col].isna()]
    else:
        falta = dados[~dados[col].apply(_tem_valor)]
    n = len(falta)
    with st.expander(f"🔎 TCCs sem {rotulo} cadastrado, {n}", expanded=False):
        if n == 0:
            st.success(f"Todos os TCCs do filtro têm {rotulo} cadastrado.")
            return
        st.caption("Lacuna no cadastro do NECPF, não inexistência. "
                   "Excluídos das estatísticas do campo (não são imputados).")
        cols = [c for c in ["id", "curso_det", "titulo", "autor", "ano_num",
                            "orientador"] if c in falta.columns]
        d = falta[cols].copy()
        if "ano_num" in d.columns:
            d["ano_num"] = d["ano_num"].apply(lambda x: "" if pd.isna(x) else str(int(x)))
        st.dataframe(d.rename(columns=ROTULOS_COLS),
                     use_container_width=True, hide_index=True)


# ── Marca d'água (logo LIDAE ao fundo, centralizada e transparente) ──────────
_wm = BASE / "assets" / "lidae_wm.png"
if _wm.exists():
    import base64 as _b64
    _wm_uri = _b64.b64encode(_wm.read_bytes()).decode()
    st.markdown(f"""
    <style>
    .stApp::before {{
      content:""; position:fixed; inset:0; z-index:0; pointer-events:none;
      background-image:url("data:image/png;base64,{_wm_uri}");
      background-repeat:no-repeat; background-position:center 42%;
      background-size:min(540px,52vw); opacity:.06;
    }}
    </style>
    """, unsafe_allow_html=True)

# ── Cabeçalho ────────────────────────────────────────────────────────────────
st.title("📚 Corpus de TCCs das Licenciaturas UFRR")
st.caption("Laboratório de Indicadores, Dados e Analítica Educacional · LIDAE/NECPF · "
           "Piloto exploratório")
st.info("**Análise exploratória, não censitária.** Cada número é indício a "
        "interpretar, não conclusão. Corpus-piloto desbalanceado, grupos com "
        "poucos TCCs (LEDUCARR, Letras) têm estatísticas instáveis.")

# ── Navegação (menu lateral agrupado, com ícones) ──
# LDA SUSPENSO (decisão de 09/10/2026): o projeto concentra a leitura temática
# por curso. As abas que dependem dos tópicos do LDA saem do menu, mas o código
# fica preservado; para reativar, basta LDA_ATIVO = True.
LDA_ATIVO = False
_ABAS_LDA = {"Tópicos (LDA)", "Sub-temas por curso (LDA)", "Orientador × tema"}

# (rótulo, ícone); "---" separa os grupos temáticos do menu
_MENU = [("Distribuição", "bar-chart-line"), ("Cobertura de Coleta", "graph-up-arrow"),
         ("Registros faltantes", "person-x"),
         ("Perfil dos egressos", "mortarboard-fill"), ("Explorar TCCs", "search"), ("---", ""),
         ("Análise temática por curso", "journal-text"),
         ("Tópicos (LDA)", "diagram-3"), ("Sub-temas por curso (LDA)", "mortarboard"),
         ("Palavras-chave", "tags"), ("---", ""),
         ("Menção indígena", "feather"), ("Povos & territórios", "geo-alt"), ("---", ""),
         ("Orientadores", "people"), ("Bancas", "people-fill"),
         ("Orientador × tema", "grid-3x3-gap")]
if not LDA_ATIVO:
    _MENU = [(r, i) for r, i in _MENU if r not in _ABAS_LDA]
if not (AGREG and {"permanencia", "sexo", "area"} <= set(AGREG)):
    _MENU = [(r, i) for r, i in _MENU if r != "Perfil dos egressos"]
_MENU_ITENS = [r for r, _ in _MENU]
_MENU_ICONS = [i for _, i in _MENU]
# seções reais, referenciadas por NOME nas abas
SECOES = [r for r in _MENU_ITENS if r != "---"]
with st.sidebar:
    secao = option_menu(
        "Navegação", _MENU_ITENS,
        icons=_MENU_ICONS,
        menu_icon="compass", default_index=0,
        styles={
            # Identidade NECPF: fundo neutro, ícone âmbar (contrasta no claro e no
            # verde selecionado), item selecionado verde-floresta c/ texto branco.
            "container": {"padding": "5px", "background-color": "#F7F8F6"},
            "icon": {"color": "#D4A017", "font-size": "16px"},
            "menu-title": {"color": "#1B5E3B", "font-weight": "600"},
            "nav-link": {"font-size": "14px", "color": "#363A33",
                         "text-align": "left", "--hover-color": "#E3ECE6"},
            "nav-link-selected": {"background-color": "#1B5E3B", "color": "white"},
        })
# guarda: clique acidental num separador cai na primeira aba
if secao not in SECOES:
    secao = SECOES[0]

# ── Sidebar: filtros ─────────────────────────────────────────────────────────
st.sidebar.header("Filtros")
sel_grupos = st.sidebar.multiselect("Curso (com habilitações)", ORDEM_CURSOS_DET,
                                    default=ORDEM_CURSOS_DET)

# anos plausíveis (1990–2030); valores fora são erro de digitação da fonte e
# ficam de fora do filtro, tratados como ausentes (não imputar)
anos_validos = df["ano_num"].dropna()
anos_validos = anos_validos[anos_validos.between(1990, 2030)]
if not anos_validos.empty:
    amin, amax = int(anos_validos.min()), int(anos_validos.max())
    sel_anos = st.sidebar.slider("Ano de defesa", amin, amax, (amin, amax))
else:
    sel_anos = None

so_indigena = st.sidebar.checkbox("Apenas com menção indígena")
so_com_banca = st.sidebar.checkbox("Apenas com banca cadastrada",
                                   help="Mostra só TCCs cuja banca examinadora "
                                        "foi registrada no cadastro do NECPF (exclui "
                                        "vazios e 'não informado').")
incluir_sem_ano = st.sidebar.checkbox("Incluir TCCs sem ano informado",
                                      value=True)

# aplica filtros (curso desagregado por habilitação)
f = df[df["curso_det"].isin(sel_grupos)].copy()
if sel_anos:
    mask_ano = f["ano_num"].between(*sel_anos)
    if incluir_sem_ano:
        mask_ano = mask_ano | f["ano_num"].isna()
    f = f[mask_ano]
if so_indigena:
    f = f[f["tem_indigena"]]
if so_com_banca:
    f = f[f["banca_examinadora"].apply(_tem_valor)]

st.sidebar.markdown("---")
st.sidebar.metric("TCCs no filtro", f"{len(f)} / {N_TOTAL}")
st.sidebar.caption("Os números abaixo recalculam conforme o filtro. "
                   "Denominador = TCCs selecionados.")

if f.empty:
    st.warning("Nenhum TCC com os filtros atuais.")
    st.stop()

# ── KPIs ─────────────────────────────────────────────────────────────────────
c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("TCCs", len(f))
c2.metric("Grupos", f["grupo_tcc"].nunique())
med_pag = f["pag_num"].median()
c3.metric("Mediana de páginas", f"{med_pag:.0f}" if pd.notna(med_pag) else "—",
          help="Mediana (não média), distribuição assimétrica. "
               f"Exclui {f['pag_num'].isna().sum()} sem dado.")
pct_ind = f["tem_indigena"].mean() * 100
c4.metric("Menção indígena", f"{pct_ind:.0f}%",
          help="Menção em título, resumo ou palavras-chave. Capta MENÇÃO, "
               "não centralidade do tema.")
def tem_banca(s):
    s = str(s).strip()
    return s not in ("", "nan", "Não informado", "Não se aplica", "Não")
pct_banca = f["banca_examinadora"].apply(tem_banca).mean() * 100
c5.metric("Com banca registrada", f"{pct_banca:.0f}%",
          help="Campo do cadastro do NECPF; ausência = lacuna de coleta, "
               "não inexistência de banca.")
n_pesq = f["pesquisador"].nunique()
c6.metric("Pesquisadores", n_pesq,
          help="Nº de pessoas que catalogaram os TCCs neste filtro.")

st.markdown("---")

# ── Abas ─────────────────────────────────────────────────────────────────────
# Conteúdo de cada seção é escolhido pelo menu lateral (secao)

# Aba 1: Distribuição
if secao == "Distribuição":
    st.subheader("TCCs por curso (com habilitações)")
    st.caption("Insikiran, LEDUCARR e Letras aparecem desagregados por habilitação; "
               "os demais cursos não têm sub-habilitação no corpus.")
    fcd = f.copy()
    fcd["curso_det"] = fcd.apply(curso_habilitacao, axis=1)
    vc = fcd["curso_det"].value_counts().reset_index()
    vc.columns = ["grupo", "n"]
    fig = px.bar(vc, x="n", y="grupo", orientation="h",
                 text="n", color="grupo",
                 color_discrete_sequence=PALETA)
    fig.update_layout(showlegend=False, yaxis={"categoryorder": "total ascending"},
                      xaxis_title="Nº de TCCs", yaxis_title="",
                      height=max(380, len(vc) * 36))
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("TCCs por ano de defesa")
    anos = f.dropna(subset=["ano_num"])
    n_sem = f["ano_num"].isna().sum()
    if not anos.empty:
        ano_ini = 2015                       # piso do eixo (janela 2015–atual)
        ano_atual = pd.Timestamp.now().year
        anos_int = anos["ano_num"].astype(int)
        n_antes = int((anos_int < ano_ini).sum())     # válidos, só fora da janela
        n_futuro = int((anos_int > ano_atual).sum())  # ano posterior ao atual: suspeito
        # eixo FIXO de ano_ini ao ano atual; anos sem TCC = 0
        serie = (anos_int[(anos_int >= ano_ini) & (anos_int <= ano_atual)]
                 .value_counts().sort_index()
                 .reindex(range(ano_ini, ano_atual + 1), fill_value=0))
        va = serie.reset_index()
        va.columns = ["ano", "n"]
        va["rotulo"] = va["n"].apply(lambda x: str(int(x)) if x > 0 else "")
        fig = px.bar(va, x="ano", y="n", text="rotulo",
                     color_discrete_sequence=[PALETA[0]])
        fig.update_layout(xaxis_title="Ano", yaxis_title="Nº de TCCs",
                          height=380)
        fig.update_xaxes(tickmode="linear", tick0=ano_ini, dtick=1, tickangle=-45)
        st.plotly_chart(fig, use_container_width=True)
        if n_antes:
            st.caption(f"{n_antes} TCC(s) defendido(s) antes de {ano_ini} ficam fora "
                       f"deste gráfico, que mostra a janela {ano_ini}–{ano_atual}. "
                       "Os anos são válidos e os TCCs seguem nas demais análises.")
        if n_futuro:
            st.caption(f"⚠️ {n_futuro} TCC(s) com ano posterior a {ano_atual}: "
                       "provável erro de registro, excluído(s) do gráfico; verificar.")
    st.caption(f"⚠️ {n_sem} TCCs sem ano informado, excluídos deste gráfico "
               "(não imputados).")
    st.caption("A curva NÃO deve ser lida como 'aumento de produção docente', "
               "reflete disponibilidade do acervo digitalizado.")

    st.subheader("Egressos × TCCs cadastrados por curso (ano a ano)")
    st.caption("Selecione um curso. Para cada ANO: egressos (base DTI, por ano de "
               "saída/colação) e quantos TCCs desse curso já foram cadastrados "
               "(por ano de defesa), com a cobertura %. Independe dos filtros da "
               "barra lateral.")
    if AGREG is None:
        st.warning(AVISO_SEM_AGREGADOS)
    else:
        _sit = AGREG["situacao"]
        # grupos com habilitação aparecem inteiros e também por habilitação
        _cursos = []
        for _g in sorted(_sit["grupo_tcc"].unique()):
            _habs = sorted(_sit.loc[_sit["grupo_tcc"] == _g, "curso_hab"].unique())
            _cursos += [_g] + (_habs if _habs != [_g] else [])
        sel_curso = st.selectbox("Curso ou habilitação", _cursos, key="cob_curso_ano")
        st.caption(NOTA_HABILITACAO)
        _col = "grupo_tcc" if sel_curso in set(_sit["grupo_tcc"]) else "curso_hab"

        egr = _sit[_sit[_col] == sel_curso].groupby("ano_saida")["n"].sum()
        tcc = (df[df[_col] == sel_curso].dropna(subset=["ano_num"])
               .assign(_a=lambda d: d["ano_num"].astype(int)).groupby("_a").size())

        anos_todos = sorted(set(egr.index) | set(tcc.index))
        if not anos_todos:
            st.info("Sem dados para este curso.")
        else:
            amin, amax = int(min(anos_todos)), int(max(anos_todos))
            d0 = min(max(amin, 2015), amax)
            faixa = st.slider("Faixa de anos", amin, amax, (d0, amax), key="cob_anos")
            anos = list(range(faixa[0], faixa[1] + 1))
            cob = pd.DataFrame({"ano": anos})
            cob["egressos"] = cob["ano"].map(egr).fillna(0).astype(int)
            cob["tccs"] = cob["ano"].map(tcc).fillna(0).astype(int)
            cob["cob"] = (cob["tccs"] / cob["egressos"] * 100).where(cob["egressos"] > 0, 0)

            fig = go.Figure()
            fig.add_bar(x=cob["ano"], y=cob["egressos"], name="Egressos (DTI)",
                        marker_color=PALETA[1], text=cob["egressos"])
            fig.add_bar(x=cob["ano"], y=cob["tccs"], name="TCCs cadastrados",
                        marker_color=PALETA[0], text=cob["tccs"])
            fig.update_layout(barmode="group", height=440, xaxis_title="Ano",
                              yaxis_title="Quantidade", legend_title="")
            fig.update_xaxes(tickmode="linear", dtick=1, tickangle=-45, tickformat="d")
            st.plotly_chart(fig, use_container_width=True)

            cob["Cobertura"] = cob["cob"].apply(lambda x: f"{x:.1f}".replace(".", ",") + "%")
            cob_disp = cob[["ano", "egressos", "tccs", "Cobertura"]].copy()
            cob_disp["ano"] = cob_disp["ano"].astype(str)   # ano como texto, sem separador
            st.dataframe(cob_disp.rename(
                columns={"ano": "Ano", "egressos": "Egressos", "tccs": "TCCs cadastrados"}),
                use_container_width=True, hide_index=True)
            tot_e, tot_t = int(cob["egressos"].sum()), int(cob["tccs"].sum())
            cobg = (tot_t / tot_e * 100) if tot_e else 0
            st.caption(f"Curso: **{sel_curso}**. Em {faixa[0]}–{faixa[1]}: {tot_t} TCCs "
                       f"cadastrados / {tot_e} egressos = "
                       + f"{cobg:.1f}".replace('.', ',') + "% de cobertura. "
                       "Egressos: base DTI (por ano de saída/colação). "
                       "Cobertura = TCCs ÷ egressos.")

    st.subheader("Páginas por curso (mediana)")
    st.caption("Agrupado por curso/habilitação, fonte: coluna `curso_fonte` "
               "(Insikiran, LEDUCARR e Letras desagregados). Mediana, não média "
               "(distribuição assimétrica).")
    pgd = fcd.dropna(subset=["pag_num"])
    if not pgd.empty:
        ordem_det = pgd["curso_det"].value_counts().index.tolist()
        fig = px.box(pgd, x="pag_num", y="curso_det", color="curso_det",
                     color_discrete_sequence=PALETA, points="all",
                     category_orders={"curso_det": ordem_det[::-1]})
        fig.update_layout(showlegend=False, xaxis_title="Páginas", yaxis_title="",
                          height=max(400, len(ordem_det) * 42))
        st.plotly_chart(fig, use_container_width=True)
        st.caption(f"Exclui {f['pag_num'].isna().sum()} TCCs sem nº de páginas. "
                   "Habilitações de Letras têm poucos TCCs (n=1–3), leitura cautelosa.")

    st.markdown("---")
    st.markdown("#### 📋 Lista de TCCs (por curso)")
    lista_tccs(f, key="dist",
               cols=["id", "curso_det", "titulo", "autor", "ano_num",
                     "pag_num", "pesquisador"])

    st.markdown("---")
    lista_faltando(f, "ano_num", "ano de defesa", "falta_ano")
    lista_faltando(f, "pag_num", "nº de páginas", "falta_pag")

# Aba 2: Tópicos LDA
if secao == "Tópicos (LDA)":
    st.subheader("Distribuição de tópicos (modelagem LDA, K=8)")
    st.caption("⚠️ Rótulos APROXIMADOS, derivados dos termos mais prováveis. "
               "Tópico ≠ categoria sociológica; requer revisão qualitativa.")
    fdt = f.dropna(subset=["topico_dom"]).copy()
    fdt["topico_rotulo"] = fdt["topico_dom"].map(
        lambda i: TOPICOS.get(int(i), {}).get("rotulo", f"Tópico {int(i)}"))

    st.markdown("**TCCs por tópico dominante**")
    vt = fdt["topico_rotulo"].value_counts().reset_index()
    vt.columns = ["topico", "n"]
    vt["pct"] = vt["n"] / vt["n"].sum() * 100
    vt["rotulo"] = vt.apply(lambda r: f"{int(r['n'])} ({r['pct']:.0f}%)", axis=1)
    fig = px.bar(vt.sort_values("n"), x="n", y="topico", orientation="h",
                 text="rotulo", color_discrete_sequence=[PALETA[0]])
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_layout(showlegend=False, height=max(340, len(vt) * 42),
                      xaxis_title="Nº de TCCs", yaxis_title="",
                      margin=dict(r=70))
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("**Tópico dominante × curso (com habilitações)**")
    # Desagregado por habilitação: o corpus tem curso_fonte em 100% dos TCCs,
    # então não há motivo para agregar Insikiran, LEDUCARR e Letras aqui.
    ct = pd.crosstab(fdt["topico_rotulo"], fdt["curso_det"])
    ct = ct[[c for c in ORDEM_CURSOS_DET if c in ct.columns]]  # ordem canônica
    ct = ct.loc[ct.sum(axis=1).sort_values(ascending=False).index]  # maiores no topo
    fig = px.imshow(ct, text_auto=True, color_continuous_scale=SEQ_NECPF,
                    aspect="auto")
    fig.update_layout(height=480, xaxis_title="", yaxis_title="",
                      xaxis_tickangle=-35, margin=dict(b=120))
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("**Termos mais prováveis por tópico** (revisar leituras)")
    for i, info in TOPICOS.items():
        st.markdown(f"- **{info['rotulo']}**, _{info['leitura']}_  \n"
                    f"  <span style='color:gray;font-size:0.85em'>{info['termos']}</span>",
                    unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("#### 📋 Lista de TCCs (por tópico)")
    topos = ["(todos)"] + [TOPICOS.get(int(i), {}).get("rotulo", f"Tópico {int(i)}")
                           for i in sorted(fdt["topico_dom"].dropna().unique())]
    sel_topico = st.selectbox("Filtrar por tópico dominante", topos, key="lda_filtro")
    flt = fdt if sel_topico == "(todos)" else fdt[fdt["topico_rotulo"] == sel_topico]
    lista_tccs(flt, key="lda",
               cols=["id", "curso_det", "topico_rotulo", "titulo", "autor", "ano_num"])

    # ── Metodologia (integrada à aba de Tópicos)
    st.markdown("---")
    st.subheader("📖 Como descobrimos os 'assuntos' dos TCCs: a técnica LDA")
    st.markdown("""
    #### A pergunta de partida
    Temos mais de uma centena de trabalhos de conclusão de curso (TCCs) das licenciaturas da UFRR.
    Lê-los um a um, classificando seus temas à mão, seria lento e sujeito ao olhar de quem classifica.
    Existe uma forma de o computador sugerir, sozinho, sobre quais assuntos esses trabalhos falam?
    **Existe, e uma das técnicas mais usadas para isso chama-se LDA.**

    #### A ideia, em uma frase
    A LDA parte de uma suposição simples e intuitiva:
    **todo texto fala de mais de um assunto ao mesmo tempo, em proporções diferentes**.
    Um TCC pode ser, digamos, 70% sobre cultura e saberes tradicionais e 30% sobre material didático;
    outro pode misturar esses mesmos temas em proporção inversa.

    A partir das palavras que efetivamente aparecem nos trabalhos, o algoritmo faz duas coisas ao mesmo tempo:

    - Agrupa palavras que costumam aparecer juntas, formando **temas** (por exemplo, um conjunto onde
    *língua, cultura, comunidade e escola* têm peso alto).
    - Estima a **proporção de cada tema** dentro de cada TCC.

    É como observar muitas receitas sem conhecer os pratos e, só pelos ingredientes que se repetem,
    deduzir que existem "receitas de bolo", "de sopa" e "de salada", e depois dizer quanto de cada
    estilo há em cada prato.

    #### Um cuidado essencial
    O computador entrega **listas de palavras**, não rótulos prontos. Quem dá o nome "cultura e
    interculturalidade" a um conjunto de palavras é o pesquisador, depois de olhar o resultado.
    Mais importante: a técnica identifica **quais palavras aparecem com frequência**, e não necessariamente
    qual é o foco central do trabalho. Um TCC pode citar "indígena" de passagem sem que esse seja seu tema principal.

    Por isso, no LIDAE, o resultado da LDA é tratado como **indício, um ponto de partida para a leitura**, 
    nunca como conclusão definitiva. A interpretação final exige a leitura cuidadosa dos textos pelos pesquisadores.

    #### Em resumo
    A LDA não substitui o olhar humano: ela organiza o material e aponta padrões que mereceriam,
    de outro modo, semanas de leitura manual. O computador sugere os caminhos; a interpretação
    continua sendo nossa.

    ---

    **Princípio metodológico:**
    *Métodos computacionais como instrumentos de leitura, não como veredito.*

    *Laboratório de Indicadores, Dados e Analítica Educacional, LIDAE/NECPF–UFRR*
    """)

# Sub-temas por curso (modelagem LDA/descritivo em camadas, do JSON por curso)
if secao == "Sub-temas por curso (LDA)":
    st.subheader("Sub-temas por curso (modelagem por camadas)")
    st.caption("Versão **algorítmica**, que olha DENTRO de cada curso (o LDA global "
               "só separa os cursos entre si). O método se ajusta ao Nº de TCCs: "
               "🟢 LDA (sub-temas) · 🟠 descritivo (termos + leitura) · 🔴 listagem. "
               "Complementa a aba *Análise temática por curso* (leitura qualitativa). "
               "Exploratório, não censitário.")

    PC = carregar_por_curso(mtime=_PC_JSON.stat().st_mtime if _PC_JSON.exists() else 0.0)
    if PC is None:
        st.warning("Análise por curso ainda não gerada. "
                   "Rode no terminal: `python3 analise_por_curso.py`")
    else:
        cursos = PC["cursos"]
        rotulo = {"lda": "🟢 LDA, sub-temas",
                  "descritivo": "🟠 Descritivo, termos + leitura",
                  "listagem": "🔴 Listagem, sem modelagem"}
        nomes = [f"{c['curso']} · {c['n']} TCCs · {c['camada']}" for c in cursos]
        idx = st.selectbox("Selecione o curso", range(len(cursos)),
                           format_func=lambda i: nomes[i])
        c = cursos[idx]

        st.markdown(f"#### {c['curso']}, {c['n']} TCCs · {rotulo[c['camada']]}")

        if c["camada"] == "lda":
            K, ari = c["lda"]["K"], c["lda"]["ari"]
            st.caption(f"LDA dentro do curso · K={K} escolhido por estabilidade "
                       f"(ARI={ari:.2f} entre 8 seeds).")
            if ari < 0.4:
                st.warning(f"⚠️ Estabilidade baixa (ARI={ari:.2f}): os sub-temas "
                           "são INDÍCIO frágil, fronteiras porosas entre eles, "
                           "não categorias fechadas. Confirmar por leitura.")
            for n, sub in enumerate(c["lda"]["subtemas"], 1):
                st.markdown(
                    f"**Sub-tema {n}** ({sub['n']} TCCs)  \n"
                    f"<span style='color:gray;font-size:0.9em'>"
                    f"{', '.join(sub['termos'])}</span>",
                    unsafe_allow_html=True)
                for e in sub["exemplos"]:
                    st.markdown(f"&nbsp;&nbsp;◦ *id {e['id']}* ({e['ano']}): "
                                f"{e['titulo']}", unsafe_allow_html=True)
            st.markdown("---")
        elif c["camada"] == "descritivo":
            st.caption("N insuficiente para LDA confiável. Mostram-se os termos "
                       "mais recorrentes (em nº de TCCs) e a lista de trabalhos, "
                       "modelar tópicos aqui seria ruído.")
        elif c["camada"] == "listagem":
            st.caption(f"N ínfimo ({c['n']}): qualquer modelagem seria artefato "
                       "Apenas identificação dos trabalhos.")

        # termos recorrentes (camadas LDA e descritiva)
        if c["top_termos"]:
            td = pd.DataFrame(c["top_termos"], columns=["termo", "n"])
            fig = px.bar(td.sort_values("n"), x="n", y="termo", orientation="h",
                         text="n", color_discrete_sequence=[PALETA[1]])
            fig.update_layout(showlegend=False, height=max(280, len(td) * 26),
                              xaxis_title="Nº de TCCs em que o termo aparece",
                              yaxis_title="")
            st.plotly_chart(fig, use_container_width=True)

        # lista de trabalhos do curso
        st.markdown("**Trabalhos do curso:**")
        tdf = pd.DataFrame(c["tccs"]).rename(
            columns={"id": "id", "ano": "Ano", "titulo": "Título"})
        st.dataframe(tdf, use_container_width=True, hide_index=True, height=260)

# Aba 4: Menção indígena
if secao == "Menção indígena":
    st.subheader("Presença de menção indígena por curso (com habilitações)")
    st.caption("CRITÉRIO: lista de 26 termos (indígena, intercultural, macuxi, "
               "wapichana, wai wai, terra indígena…) buscada em título + resumo "
               "+ palavras-chave. Capta MENÇÃO, não centralidade. Sujeito a "
               "falsos positivos/negativos.")

    with st.expander("📖 Como identificamos a cultura indígena nos TCCs (metodologia)"):
        st.markdown("""
*Uma explicação para quem não é da área de dados.*

#### O problema que queríamos resolver
Reunimos os trabalhos de conclusão de curso (TCCs) das licenciaturas da UFRR e
queríamos responder a uma pergunta aparentemente simples:

> Quais desses trabalhos falam sobre cultura indígena, e quão central é esse tema em cada um?

Ler todos os trabalhos inteiros, um por um, levaria muito tempo. Por isso, buscamos
uma forma de o computador nos ajudar a **encontrar e organizar** esses trabalhos. Mas,
como veremos, o computador ajuda a procurar, quem decide é sempre uma pessoa.

#### A primeira ideia (e por que ela não basta)
A solução óbvia seria: *peça ao computador para procurar a palavra "indígena"*. Onde
ela aparecer, marque o trabalho. Isso funciona em parte, mas tem dois furos:

1. **Palavras que parecem indicar o tema, mas nem sempre indicam.** Palavras como
   *"povos"* ou *"tradicional"* aparecem em muitos contextos. "Família tradicional",
   "métodos tradicionais de ensino", "os povos da Antiguidade", nada disso é sobre
   cultura indígena.
2. **Trabalhos que falam do tema sem usar a palavra exata.** Um TCC pode tratar
   profundamente da cultura Macuxi sem nunca escrever a palavra "indígena".

Ou seja: a busca simples **erra para os dois lados**, marca trabalhos que não deveria
e perde trabalhos que deveria encontrar.

#### A ideia melhor: um "dicionário regional" (gazetteer)
Pense num detetive tentando descobrir de qual cidade veio uma carta anônima. Ele não
procura uma única palavra, procura **pistas locais**: o nome de uma rua, de um time
pequeno, de uma comida típica. Foi isso que montamos: uma lista curada de **pistas da
cultura indígena de Roraima** (no jargão técnico, um **gazetteer**). A nossa reúne:

- **Nomes de povos**, Macuxi, Wapichana, Yanomami, Taurepang, Ye'kwana e outros.
- **Nomes de lugares**, terras indígenas como Raposa Serra do Sol e São Marcos; "maloca".
- **Línguas e famílias linguísticas**, Karib, Aruak, "língua macuxi".
- **Instituições e temas da educação indígena**, Insikiran, escola indígena, magistério indígena.

A grande vantagem: muitas dessas pistas são **inconfundíveis**. Ninguém escreve
"Yanomami" ou "Macuxi" por acaso, diferente de "tradicional", que pode aparecer em
qualquer assunto.

#### A sacada principal: nem toda pista vale o mesmo
Em vez de tratar todas as palavras como prova igual, nós as separamos por **nível de
confiança**, como faria um detetive ao pesar evidências:

| Nível de confiança | Exemplos | O que significa |
|---|---|---|
| **Pista forte** | Macuxi, Yanomami, Raposa Serra do Sol, Insikiran | Praticamente garante que o tema está presente. |
| **Pista média** | interculturalidade, etnomatemática, tuxaua, pajé | Sugere o tema, mas vale conferir. |
| **Pista fraca (ambígua)** | povos, tradicional, etnia | **Não conta sozinha.** Só vira indício com uma pista mais forte. |

Um trabalho que menciona "Macuxi" é classificado com segurança. Já um que só diz
"povos tradicionais" fica marcado como **"precisa de revisão humana"**.

#### O computador procura, mas o ser humano decide
O computador faz a parte cansativa: varre os trabalhos em segundos e separa três grupos
os de **pistas fortes** (alta confiança), os de só **pistas fracas** (zona cinzenta,
para revisar) e os **sem pista alguma**. Mas a palavra final é sempre de uma pessoa, que
lê os casos de fronteira. A máquina **estreita o trabalho**; não substitui o julgamento.

#### O que descobrimos ao testar
Tínhamos colocado a palavra *"indígena"* como **pista fraca**, por achá-la ambígua. Mas,
ao revisar, percebemos que **neste conjunto específico**, TCCs de licenciatura de
Roraima, boa parte do curso intercultural Insikiran, a palavra "indígena" quase sempre
indica mesmo o tema. A lição: **a régua precisa ser ajustada ao material analisado.**

Também notamos que faltavam na lista os **nomes das comunidades indígenas** (como
Maturuca e Anta II). Incluí-los é o próximo passo, e gera um benefício extra: uma lista
organizada de comunidades de Roraima, útil para futuras pesquisas do laboratório.

> 💡 As **pistas fortes** (povos e territórios) estão mapeadas na aba **"Povos & territórios"**.

#### Um aviso importante
Encontrar a palavra **não é o mesmo** que provar que o trabalho gira em torno do tema.
Um TCC pode citar "Macuxi" de passagem; outro pode ser inteiramente dedicado à cultura
Macuxi. Por isso, tudo o que esse método produz são **indícios exploratórios**, um mapa
para guiar a leitura, não uma conclusão pronta.

---
*Documento produzido no âmbito do LIDAE, Laboratório de Indicadores, Dados e Analítica
Educacional (NECPF/UFRR).*
""")

    g = f.groupby("curso_det")["tem_indigena"].agg(["sum", "count"]).reset_index()
    g["_o"] = pd.Categorical(g["curso_det"], categories=ORDEM_CURSOS_DET, ordered=True)
    g = g.sort_values("_o").drop(columns="_o")
    g["com"] = g["sum"].astype(int)
    g["sem"] = g["count"] - g["com"]
    g["pct"] = (g["com"] / g["count"] * 100).round(0)
    fig = go.Figure()
    fig.add_bar(y=g["curso_det"], x=g["com"], orientation="h",
                name="Com menção", marker_color=PALETA[4])
    fig.add_bar(y=g["curso_det"], x=g["sem"], orientation="h",
                name="Sem menção", marker_color=CINZA_NEUTRO)
    fig.update_layout(barmode="stack", height=420, xaxis_title="Nº de TCCs",
                      yaxis_title="", legend_title="",
                      yaxis={"categoryorder": "array",
                             "categoryarray": ORDEM_CURSOS_DET[::-1]})
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(
        g[["curso_det", "com", "count", "pct"]].rename(
            columns={"curso_det": "Curso", "com": "Com menção",
                     "count": "Total", "pct": "% menção"}),
        use_container_width=True, hide_index=True)

    st.markdown("---")
    st.markdown("#### 📋 Lista de TCCs (por menção indígena)")
    op = st.radio("Filtrar", ["Todos", "Só com menção", "Só sem menção"],
                  horizontal=True, key="ind_filtro")
    flt = f
    if op == "Só com menção":
        flt = f[f["tem_indigena"]]
    elif op == "Só sem menção":
        flt = f[~f["tem_indigena"]]
    lista_tccs(flt, key="ind",
               cols=["id", "curso_det", "tem_indigena", "titulo", "autor", "ano_num"])

# Aba 5: Orientadores
if secao == "Orientadores":
    st.subheader("Orientadores recorrentes")
    st.caption("Nomes consolidados por fuzzy matching (similitude ≥85%). "
               "Variações de grafia foram agrupadas sob o nome mais completo.")
    fo_base = f[f["orientador"].str.len() > 4]

    # ── Visão geral: quantos orientadores distintos tem cada curso ──────────
    st.markdown("**Orientadores distintos por curso**")
    resumo = (fo_base.groupby("curso_det")["orientador"]
              .agg(distintos="nunique", tccs="count").reset_index())
    resumo["media_tccs"] = (resumo["tccs"] / resumo["distintos"]).round(1)
    resumo = resumo[resumo["curso_det"].isin(ORDEM_CURSOS_DET)]
    resumo["_o"] = pd.Categorical(resumo["curso_det"], categories=ORDEM_CURSOS_DET,
                                  ordered=True)
    resumo = resumo.sort_values("_o")
    fig = px.bar(resumo, x="distintos", y="curso_det", orientation="h",
                 text="distintos", color_discrete_sequence=[PALETA[1]])
    fig.update_layout(showlegend=False, height=max(280, len(resumo) * 34),
                      xaxis_title="Nº de orientadores distintos", yaxis_title="",
                      yaxis={"categoryorder": "array",
                             "categoryarray": ORDEM_CURSOS_DET[::-1]})
    st.plotly_chart(fig, use_container_width=True)
    st.caption("'TCCs por orientador' varia por curso, cursos com poucos "
               "orientadores distintos concentram mais a orientação.")

    # ── Ranking dentro de um curso (ou de todos) ─────────────────────────────
    st.markdown("---")
    st.markdown("**Orientadores com 2+ TCCs**")
    cursos_op = ["Todos os cursos"] + [c for c in ORDEM_CURSOS_DET
                                       if c in fo_base["curso_det"].unique()]
    sel_curso_o = st.selectbox("Curso (com habilitação)", cursos_op, key="ori_curso")
    fo = fo_base if sel_curso_o == "Todos os cursos" else fo_base[fo_base["curso_det"] == sel_curso_o]

    vo = fo["orientador"].value_counts()
    vo = vo[vo >= 2].reset_index()
    vo.columns = ["orientador", "n"]
    if not vo.empty:
        pct = vo["n"].sum() / len(fo) * 100 if len(fo) else 0
        st.metric("Concentração", f"{pct:.0f}% dos TCCs",
                  help="% de TCCs (no curso selecionado) sob orientadores com "
                       "2+ trabalhos.")
        fig = px.bar(vo, x="n", y="orientador", orientation="h", text="n",
                     color_discrete_sequence=[PALETA[1]])
        fig.update_layout(showlegend=False, height=max(300, len(vo) * 32),
                          yaxis={"categoryorder": "total ascending"},
                          xaxis_title="TCCs orientados", yaxis_title="")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.write("Nenhum orientador com 2+ TCCs neste curso/filtro.")

    st.markdown("---")
    st.markdown("#### 📋 Lista de TCCs (por orientador)")
    orientadores = ["(todos)"] + sorted(fo_base["orientador"].dropna().unique())
    sel_o = st.selectbox("Filtrar por orientador", orientadores, key="ori_filtro")
    flt = f if sel_o == "(todos)" else f[f["orientador"] == sel_o]
    lista_tccs(flt, key="ori",
               cols=["id", "curso_det", "orientador", "titulo", "autor", "ano_num"])

    st.markdown("---")
    lista_faltando(f, "orientador", "orientador", "falta_orient")

# Aba 6: Explorar
if secao == "Explorar TCCs":
    st.subheader("Explorador de TCCs")
    busca = st.text_input("Buscar em título / resumo / palavras-chave")
    fe = f.copy()
    if busca:
        b = busca.lower()
        mask = (fe["titulo"].str.lower().str.contains(b, na=False) |
                fe["resumo"].str.lower().str.contains(b, na=False) |
                fe["palavras_chave"].str.lower().str.contains(b, na=False))
        fe = fe[mask]
    lista_tccs(fe, key="expl",
               cols=["id", "curso_det", "titulo", "autor", "orientador",
                     "pesquisador", "ano_num", "pag_num"])
    with st.expander("Ver resumo completo de um TCC"):
        if not fe.empty:
            tid = st.selectbox("Selecione o id", fe["id"].tolist())
            row = fe[fe["id"] == tid].iloc[0]
            st.markdown(f"**{row['titulo']}**")
            st.write(f"*{row['autor']} · {row['curso_det']} · {row['ano_defesa']}*")
            st.write(row["resumo"] if str(row["resumo"]).strip() else
                     "_(sem resumo no cadastro)_")

# Aba 7: Cobertura de Coleta
if secao == "Cobertura de Coleta":
    st.subheader("Cobertura de Coleta: TCCs × Egressos")

    # carregar dados de egressos
    try:
        # EGRESSOS DA DTI: totais por habilitação e semestre de saída, gerados da
        # base individual (uma contagem por matrícula). Nenhum nome é publicado.
        if AGREG is None:
            st.warning(AVISO_SEM_AGREGADOS)
            st.stop()
        egr_dti = AGREG["situacao"]

        c_per, c_niv = st.columns([3, 2])
        periodo_opt = c_per.radio(
            "Período (aplica a egressos e a TCCs)",
            ["Janela 2015–2025", "Recorte do projeto (2015.1 a 2025.1)", "Todos os anos"],
            horizontal=True, key="cob_periodo",
            help="A janela 2015–2025 é o alvo padrão: o acervo "
                 "digitalizado concentra defesas recentes; comparar com egressos "
                 "de todos os anos subestima a cobertura.")
        nivel_opt = c_niv.radio("Nível", ["Curso", "Habilitação"], horizontal=True,
                                key="cob_nivel")
        col_niv = "grupo_tcc" if nivel_opt == "Curso" else "curso_hab"

        if periodo_opt.startswith("Janela"):
            eg_use = egr_dti[egr_dti["ano_saida"].between(2015, 2025)]
            tcc_use = df[df["ano_num"].between(2015, 2025)]
        elif periodo_opt.startswith("Recorte"):
            eg_use = egr_dti[egr_dti["ano_saida"].between(2015, 2025)
                             & ~((egr_dti["ano_saida"] == 2025) & (egr_dti["sem_saida"] == 2))]
            _2025_2 = ((df["ano_num"] == 2025)
                       & df["semestre_defesa"].astype(str).str.startswith("2"))
            tcc_use = df[df["ano_num"].between(2015, 2025) & ~_2025_2]
            _sem_s = int(((tcc_use["ano_num"] == 2025)
                          & ~tcc_use["semestre_defesa"].astype(str).str.match(r"[12]")).sum())
            st.caption(f"⚠️ {_sem_s} TCCs de 2025 não informam o semestre. Entram no "
                       "recorte, mas parte deles pode ser de 2025.2.")
        else:
            eg_use, tcc_use = egr_dti, df

        egr_por_grupo = eg_use.groupby(col_niv)["n"].sum()
        tcc_por_grupo = tcc_use.groupby(col_niv).size()
        grupos = sorted(set(egr_por_grupo.index) | set(tcc_por_grupo.index))
        cobertura = pd.DataFrame({"Curso": grupos})
        cobertura["TCCs"] = cobertura["Curso"].map(tcc_por_grupo).fillna(0).astype(int)
        cobertura["Egressos"] = cobertura["Curso"].map(egr_por_grupo).fillna(0).astype(int)
        cobertura["cobertura_pct"] = (cobertura["TCCs"]
                                      / cobertura["Egressos"].replace(0, pd.NA) * 100)
        cobertura = cobertura.sort_values("cobertura_pct", ascending=False,
                                          na_position="last")

        st.caption("Cobertura = TCCs coletados ÷ **egressos da DTI** (base "
                   "individual, deduplicada por matrícula; bacharelado e EaD "
                   "excluídos). Egresso = saída/colação na DTI, evento distinto "
                   "da defesa do TCC. Indício, não veredito.")
        st.caption(NOTA_HABILITACAO)

        st.markdown("#### Cobertura por curso")
        cob_disp = cobertura.copy()
        cob_disp["Cobertura %"] = cob_disp["cobertura_pct"].apply(
            lambda x: (f"{x:.1f}".replace(".", ",") + "%") if pd.notna(x) else "—")
        st.dataframe(cob_disp[["Curso", "TCCs", "Egressos", "Cobertura %"]],
                     use_container_width=True, hide_index=True)
        tot_t, tot_e = int(cobertura["TCCs"].sum()), int(cobertura["Egressos"].sum())
        st.metric("Cobertura global (no período)",
                  (f"{tot_t/tot_e*100:.1f}".replace(".", ",") + "%") if tot_e else "—",
                  help=f"{tot_t} TCCs ÷ {tot_e} egressos da DTI.")

        st.markdown("#### Cobertura por curso (gráfico)")
        cob_graf = cobertura.dropna(subset=["cobertura_pct"]).sort_values("cobertura_pct")
        cob_graf["cobertura_txt"] = cob_graf["cobertura_pct"].apply(
            lambda x: f"{x:.1f}".replace(".", ",") + "%")
        fig = px.bar(cob_graf, x="cobertura_pct", y="Curso", text="cobertura_txt",
                     color_discrete_sequence=[PALETA[0]],
                     labels={"cobertura_pct": "Cobertura (%)", "Curso": ""})
        fig.update_traces(textposition="outside")
        fig.update_layout(showlegend=False, height=max(400, len(cob_graf) * 30),
                          xaxis_title="Cobertura (%)", yaxis_title="")
        st.plotly_chart(fig, use_container_width=True)

        # Temporal: egressos (DTI) e TCCs coletados, por ano
        st.markdown("#### Egressos (DTI) e TCCs coletados, por ano")
        anos = list(range(2009, 2026))
        eg_ano = egr_dti[egr_dti["ano_saida"].between(2009, 2025)].groupby("ano_saida")["n"].sum()
        tc_ano = (df.dropna(subset=["ano_num"])
                  .assign(_a=lambda x: x["ano_num"].astype(int))
                  .query("2009 <= _a <= 2025").groupby("_a").size())
        serie = pd.DataFrame({"Ano": anos})
        serie["Egressos (DTI)"] = serie["Ano"].map(eg_ano).fillna(0).astype(int)
        serie["TCCs coletados"] = serie["Ano"].map(tc_ano).fillna(0).astype(int)
        serie_long = serie.melt("Ano", var_name="Série", value_name="Quantidade")
        fig2 = px.line(serie_long, x="Ano", y="Quantidade", color="Série", markers=True,
                       color_discrete_sequence=[PALETA[3], PALETA[0]])
        fig2.update_layout(height=380, hovermode="x unified", legend_title="",
                           yaxis_title="Quantidade por ano")
        st.plotly_chart(fig2, use_container_width=True)

        st.info("**Interpretação:** cobertura = TCCs coletados ÷ egressos da DTI. "
                "A janela 2015–2025 é o alvo padrão (o acervo digitalizado "
                "concentra defesas recentes). O ano do egresso é o de saída/colação "
                "na DTI, distinto do ano de defesa do TCC. Números exploratórios, "
                "não censitários (relatório metodológico LIDAE).")

        st.markdown("---")
        st.markdown("#### 📋 Lista de TCCs coletados (por curso)")
        cursos_cob = ["(todos)"] + ORDEM_CURSOS_DET
        sel_c = st.selectbox("Filtrar por curso (com habilitação)", cursos_cob,
                             key="cob_filtro")
        flt = df if sel_c == "(todos)" else df[df["curso_det"] == sel_c]
        lista_tccs(flt, key="cob",
                   cols=["id", "curso_det", "titulo", "autor", "ano_num", "pag_num"])

        st.markdown("---")
        st.subheader("TCCs catalogados por pesquisador")
        st.caption("Esforço de catalogação por pessoa (todo o corpus). Cada retângulo "
                   "é proporcional ao nº de TCCs que a pessoa catalogou; nomes "
                   "consolidados por similaridade.")
        vp = df[df["pesquisador"].notna() & (df["pesquisador"] != "")][
            "pesquisador"].value_counts().reset_index()
        vp.columns = ["pesquisador", "n"]
        if not vp.empty:
            total_cat = int(vp["n"].sum())
            vp["rotulo"] = vp.apply(
                lambda r: f"{r['pesquisador']}<br>{r['n']} TCCs · "
                          f"{r['n']/total_cat*100:.0f}%", axis=1)
            fig = px.treemap(vp, path=[px.Constant("Catalogação"), "rotulo"],
                             values="n", color="n",
                             color_continuous_scale=SEQ_NECPF)
            fig.update_traces(textfont_size=14, tiling=dict(pad=2),
                              marker=dict(line=dict(width=1, color="white")),
                              hovertemplate="<b>%{label}</b><extra></extra>")
            fig.update_layout(height=480, margin=dict(l=8, r=8, t=24, b=8),
                              coloraxis_showscale=False)
            st.plotly_chart(fig, use_container_width=True)
            c_a, c_b = st.columns(2)
            c_a.metric("Pesquisadores", len(vp))
            c_b.metric("Maior contribuição",
                       f"{vp['n'].iloc[0]/total_cat*100:.0f}%",
                       help=f"{vp['pesquisador'].iloc[0]} catalogou {int(vp['n'].iloc[0])} TCCs.")
        else:
            st.write("Nenhum pesquisador registrado.")

    except Exception as e:
        st.error(f"Erro ao carregar dados de egressos: {e}")

# Aba: Registros faltantes por curso (só totais; nomes ficam com a equipe)
SITUACOES = ["nas duas bases", "só no corpus", "só na DTI", "em nenhuma"]
ROTULO_SIT = {"nas duas bases": "Título na DTI e TCC no corpus",
              "só no corpus": "TCC só no corpus",
              "só na DTI": "Título só na DTI (falta catalogar)",
              "em nenhuma": "Sem registro nas duas bases"}
COR_SIT = {"nas duas bases": PALETA[0], "só no corpus": PALETA[5],
           "só na DTI": PALETA[2], "em nenhuma": "#C2C7BE"}

if secao == "Registros faltantes":
    st.subheader("Registros faltantes por curso")
    if AGREG is None:
        st.warning(AVISO_SEM_AGREGADOS)
        st.stop()
    st.caption("Cruza os egressos das licenciaturas (base da DTI) com os TCCs já "
               "catalogados pelo NECPF, pelo nome e pelo curso. Indício para orientar a "
               "coleta, não veredito: pode haver homônimo ou grafia diferente.")
    st.caption("🔒 Esta aba mostra só totais. Os nomes dos egressos ficam na planilha "
               "interna da equipe.")
    if AGREG["meta"]["n_corpus"] != N_TOTAL:
        st.warning(f"Os totais desta aba foram gerados com {AGREG['meta']['n_corpus']} TCCs, "
                   f"e o corpus tem {N_TOTAL}. Rode `python3 gerar_agregados_dti.py`.")

    sit = AGREG["situacao"]
    c0, c1, c2, c3 = st.columns([2, 2, 1.3, 1.3])
    per = c0.selectbox("Período de saída", ["Recorte do projeto (2015.1 a 2025.1)",
                                            "Todos os anos"], key="rf_periodo")
    if per.startswith("Recorte"):
        sit = sit[sit["ano_saida"].between(2015, 2025)
                  & ~((sit["ano_saida"] == 2025) & (sit["sem_saida"] == 2))]
    g = c1.selectbox("Curso ou habilitação",
                     ["(todos os cursos)"] + sorted(sit["curso_hab"].unique()), key="rf_curso")
    eg = sit if g.startswith("(") else sit[sit["curso_hab"] == g]
    ano = c2.selectbox("Ano de saída", ["(todos)"] + sorted(eg["ano_saida"].unique(), reverse=True),
                       key="rf_ano")
    if ano != "(todos)":
        eg = eg[eg["ano_saida"] == ano]
    sem = c3.selectbox("Semestre", ["(todos)"] + [f"{x}º" for x in sorted(eg["sem_saida"].unique())],
                       key="rf_sem")
    if sem != "(todos)":
        eg = eg[eg["sem_saida"] == int(sem.rstrip("º"))]

    tot = int(eg["n"].sum())
    por_sit = eg.groupby("situacao")["n"].sum().reindex(SITUACOES, fill_value=0)
    falt = int(por_sit["só na DTI"] + por_sit["em nenhuma"])
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Egressos", tot)
    k2.metric("Já catalogados (por nome)", tot - falt)
    k3.metric("Faltam, com título na DTI", int(por_sit["só na DTI"]),
              help="A DTI informa o título. O TCC pode ser procurado por ele.")
    k4.metric("Faltam, sem título", int(por_sit["em nenhuma"]),
              help="Nenhuma das bases registra TCC. Verificar se o trabalho existe "
                   "e se era obrigatório no currículo.")

    st.markdown("#### Situação do TCC por curso" if g.startswith("(") else
                "#### Situação do TCC por ano de saída")
    eixo = "curso_hab" if g.startswith("(") else "ano_saida"
    t = (eg.pivot_table(index=eixo, columns="situacao", values="n", aggfunc="sum", fill_value=0)
         .reindex(columns=SITUACOES, fill_value=0))
    t = t.sort_index(ascending=False)
    fig = go.Figure()
    for x in SITUACOES:
        fig.add_bar(y=t.index.astype(str), x=t[x], name=ROTULO_SIT[x], orientation="h",
                    marker_color=COR_SIT[x], text=t[x].map(lambda v: str(v) if v else ""))
    fig.update_layout(barmode="stack", height=max(260, 130 + len(t) * 32),
                      xaxis_title="Egressos", yaxis_title="", legend_title="",
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0,
                                  traceorder="normal"))
    fig.update_yaxes(type="category")
    st.plotly_chart(fig, use_container_width=True)

    tab = t.sort_index(ascending=g.startswith("(")).rename(columns=ROTULO_SIT)
    tab.insert(0, "Egressos", tab.sum(axis=1))
    tab.index = tab.index.astype(str)
    tab = tab.rename_axis("Curso ou habilitação" if eixo == "curso_hab" else "Ano de saída").reset_index()
    st.dataframe(tab, use_container_width=True, hide_index=True)
    st.download_button("⬇️ Baixar esta tabela (CSV)", tab.to_csv(index=False).encode("utf-8"),
                       file_name="situacao_tcc_por_curso.csv", mime="text/csv")
    st.caption("Cada egresso conta uma vez, por matrícula. O ano e o semestre são de saída, "
               "não de defesa. Ficam de fora os registros sem semestre de saída. Aqui contam "
               "pessoas; a aba Cobertura de Coleta conta TCCs, e por isso os números diferem.")
    st.caption(NOTA_HABILITACAO)

# Aba: Perfil dos egressos (permanência e sexo; só totais)
if secao == "Perfil dos egressos":
    st.subheader("Perfil dos egressos das licenciaturas")
    if AGREG is None:
        st.warning(AVISO_SEM_AGREGADOS)
        st.stop()
    _m = AGREG["meta"]
    _n_rec = f"{_m['egressos_recorte']:,}".replace(",", ".")
    st.warning("**Dados em verificação.** A permanência é provisória: conta desde o primeiro semestre de "
               "matrícula registrado, até a DTI enviar o dado oficial. A DTI também precisa "
               "confirmar o que o semestre de saída representa.")
    st.caption(f"Recorte do projeto: {_n_rec} egressos das licenciaturas presenciais, com saída "
               "de 2015.1 a 2025.1. Só totais. Os filtros da barra lateral não se aplicam.")

    pm = AGREG["permanencia"].copy()
    geral = pm.iloc[0]
    _br = lambda v: f"{v:.1f}".replace(".", ",").replace(",0", "")

    st.markdown("#### Visão por área")
    tipo = st.radio("Agrupar por", ["Área", "Percurso formativo"], horizontal=True, key="perfil_tipo",
                    help="Área: proposta do projeto, a validar pela equipe. Percurso formativo: "
                         "separa a licenciatura intercultural indígena e a educação do campo.")
    ar = AGREG["area"]
    ar = ar[(ar["tipo"] == tipo) & ar["mediana"].notna()].sort_values("n_dti")
    # quebra de linha para os nomes longos caberem nos dois gráficos
    _q = ar["grupo"].str.replace(" e Matemática", "<br>e Matemática").str.replace(" e Sociais", "<br>e Sociais").str.replace(" (", "<br>(", regex=False)
    g1, g2 = st.columns(2)
    fig = go.Figure(go.Scatter(
        x=ar["mediana"], y=_q, mode="markers", showlegend=False, marker=dict(size=14, color=PALETA[0]),
        error_x=dict(type="data", symmetric=False, array=ar["p75"] - ar["mediana"],
                     arrayminus=ar["mediana"] - ar["p25"], color="#9FC6AE", thickness=8, width=0),
        customdata=ar[["p25", "p75", "n_dti"]],
        hovertemplate="<b>%{y}</b><br>Mediana: %{x}<br>Metade central: %{customdata[0]} a "
                      "%{customdata[1]}<br>Egressos: %{customdata[2]}<extra></extra>"))
    fig.add_scatter(x=ar["p75"], y=_q, mode="text", text="  " + ar["mediana"].map(_br),
                    textposition="middle right", hoverinfo="skip", showlegend=False)
    fig.update_layout(title="Permanência, em semestres", height=340, margin=dict(l=8, r=8, t=70, b=40),
                      yaxis_title="", xaxis_title="Ponto: mediana. Barra: metade central")
    fig.update_xaxes(range=[0, float(ar["p75"].max()) + 3])
    g1.plotly_chart(fig, use_container_width=True)

    _pf = 100 * ar["feminino"] / ar["total_proeg"]
    fig = go.Figure()
    for col, nome, cor, v in (("feminino", "Feminino", PALETA[1], _pf),
                              ("masculino", "Masculino", PALETA[2], 100 - _pf)):
        fig.add_bar(y=_q, x=v, name=nome, orientation="h", marker_color=cor,
                    text=v.map(lambda x: f"{x:.0f}%"), customdata=ar[col],
                    hovertemplate="<b>%{y}</b><br>" + nome + ": %{customdata}<extra></extra>")
    fig.update_layout(title="Sexo", barmode="stack", height=340, margin=dict(l=8, r=8, t=70, b=40),
                      yaxis_title="", xaxis_title="% dos formados", legend_title="",
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, traceorder="normal"))
    g2.plotly_chart(fig, use_container_width=True)

    tab = ar.sort_values("n_dti", ascending=False)
    st.dataframe(pd.DataFrame({
        tipo: tab["grupo"], "Egressos (DTI)": tab["n_dti"], "Permanência mediana": tab["mediana"].map(_br),
        "Metade central": tab["p25"].map(_br) + " a " + tab["p75"].map(_br),
        "Mulheres (PROEG)": tab["feminino"], "Homens (PROEG)": tab["masculino"],
        "% de mulheres": (100 * tab["feminino"] / tab["total_proeg"]).map(lambda v: f"{v:.1f}".replace(".", ",")),
    }), use_container_width=True, hide_index=True)
    st.caption("A permanência vem da DTI, e o sexo, da PROEG. Como a DTI não informa o sexo de cada "
               "pessoa, **não é possível comparar a permanência de homens e mulheres**. As áreas são "
               "uma proposta do projeto, a validar pela equipe."
               + (" Egressos do Insikiran sem habilitação informada não entram em nenhuma área."
                  if tipo == "Área" else ""))

    st.markdown("---")
    st.markdown("#### Cursos de cada área")
    sel_area = st.selectbox("Área", ["Todas as áreas"] + sorted(
        set(AGREG["sexo"]["area"])), key="perfil_area")
    st.caption("O filtro vale para os gráficos de permanência e de sexo por curso, abaixo.")

    st.markdown("#### Tempo de permanência, por curso")
    m1, m2, m3 = st.columns(3)
    m1.metric("Mediana geral", f"{_br(geral['mediana'])} semestres")
    m2.metric("Metade central dos egressos", f"{_br(geral['p25'])} a {_br(geral['p75'])} semestres")
    m3.metric("Egressos", _n_rec)
    pg = pm.iloc[1:].dropna(subset=["mediana"]).sort_values("mediana")
    if sel_area != "Todas as áreas":
        pg = pg[pg["area"] == sel_area]
    fig = go.Figure(go.Scatter(
        x=pg["mediana"], y=pg["curso_hab"], mode="markers", showlegend=False,
        marker=dict(size=11, color=PALETA[0]),
        error_x=dict(type="data", symmetric=False, array=pg["p75"] - pg["mediana"],
                     arrayminus=pg["mediana"] - pg["p25"], color="#9FC6AE", thickness=5, width=0),
        customdata=pg[["p25", "p75", "n"]],
        hovertemplate="<b>%{y}</b><br>Mediana: %{x}<br>Metade central: %{customdata[0]} a "
                      "%{customdata[1]}<br>Egressos: %{customdata[2]}<extra></extra>"))
    # valor da mediana à direita da barra, para não cobrir as linhas vizinhas
    fig.add_scatter(x=pg["p75"], y=pg["curso_hab"], mode="text", text="  " + pg["mediana"].map(_br),
                    textposition="middle right", hoverinfo="skip", showlegend=False)
    fig.update_layout(height=max(240, 100 + len(pg) * 34), yaxis_title="",
                      xaxis_title="Semestres, do ingresso à saída")
    fig.update_xaxes(rangemode="tozero")
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Ponto e número: mediana. Barra: metade central dos egressos (do percentil 25 ao 75). "
               "Conta os semestres do calendário, incluindo o de entrada, o de saída e os "
               "trancamentos. Vale só para quem saiu como egresso: não mede evasão. Quem "
               "reingressou com nova matrícula pode aparecer com tempo menor.")
    _sup = pm.iloc[1:]
    _sup = _sup[_sup["mediana"].isna()]["curso_hab"].tolist()
    if _sup:
        st.caption("Sem cálculo, por ter menos de 10 egressos: " + ", ".join(_sup) + ".")

    if "ingresso" in AGREG:  # só local: publicação ainda não autorizada
        st.markdown("---")
        st.markdown("#### Ano de ingresso")
        ig = AGREG["ingresso"]
        _ops = ["Todas as licenciaturas"] + sorted(set(ig["grupo_tcc"]) - {"Todas as licenciaturas"})
        sel_i = st.selectbox("Curso", _ops, key="perfil_ingresso")
        gi = ig[ig["grupo_tcc"] == sel_i]
        vis = gi[~gi["suprimido"]]
        if vis.empty:
            st.info("Todos os anos deste curso têm menos de 5 egressos.")
        else:
            fig = px.bar(vis, x="ano_ingresso", y="n", text="n", color_discrete_sequence=[PALETA[1]],
                         labels={"ano_ingresso": "Ano de ingresso", "n": "Egressos"})
            fig.update_layout(height=360)
            fig.update_xaxes(tickmode="linear", dtick=1, tickangle=-45, tickformat="d")
            st.plotly_chart(fig, use_container_width=True)
        if gi["suprimido"].any():
            st.caption("Anos com menos de 5 egressos, omitidos para proteger as pessoas: "
                       + ", ".join(gi.loc[gi["suprimido"], "ano_ingresso"].astype(str)) + ".")
        st.caption("Mostra quando entraram os egressos do recorte, não o total de ingressantes do "
                   "curso. A queda nos anos recentes é esperada: muitos ainda não concluíram.")

    st.markdown("---")
    st.markdown("#### Sexo, por curso")
    sx = AGREG["sexo"].copy()
    if sel_area != "Todas as áreas":
        sx = sx[sx["area"] == sel_area]
    _f, _t = int(sx["feminino"].sum()), int(sx["total_fonte"].sum())
    st.markdown(f"**{_f} mulheres e {_t - _f} homens**, em "
                + f"{_t:,}".replace(",", ".") + " formados de 2015.1 a 2025.1 ("
                + f"{100 * _f / _t:.1f}".replace(".", ",") + "% de mulheres).")
    sx["pf"] = 100 * sx["feminino"] / sx["total_fonte"]
    sx = sx.sort_values("pf")
    sx["rot"] = sx["curso_hab"] + " (" + sx["total_fonte"].astype(str) + ")"
    fig = go.Figure()
    for col, nome, cor, p_ in (("feminino", "Feminino", PALETA[1], sx["pf"]),
                               ("masculino", "Masculino", PALETA[2], 100 - sx["pf"])):
        fig.add_bar(y=sx["rot"], x=p_, name=nome, orientation="h", marker_color=cor,
                    text=p_.map(lambda v: f"{v:.0f}%"), customdata=sx[col],
                    hovertemplate="<b>%{y}</b><br>" + nome + ": %{customdata}<extra></extra>")
    fig.update_layout(barmode="stack", height=max(260, 130 + len(sx) * 30), xaxis_title="% dos formados",
                      yaxis_title="", legend_title="",
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0,
                                  traceorder="normal"))
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Fonte: tabela de graduados da PROEG, que registra F e M em totais por curso. O "
               "número entre parênteses é o total de formados. A fonte é outra, e os totais "
               "diferem um pouco dos da DTI. Nenhum sexo foi deduzido pelo nome.")

# Aba 8: Povos & territórios indígenas (gazetteer)
if secao == "Povos & territórios":
    st.subheader("Povos e territórios indígenas citados")
    st.caption("Detecção por gazetteer regional de Roraima (etnônimos, terras "
               "indígenas, topônimos), em título + resumo + palavras-chave. "
               "Variantes ortográficas agrupadas (ex.: Macuxi/Makuxi). Capta "
               "MENÇÃO, não a centralidade do tema. Exploratório.")
    txt_gz = (f["titulo"].fillna("") + " " + f["palavras_chave"].fillna("") + " "
              + f["resumo"].fillna("")).map(_fold_gz)
    cpov = conta_gazetteer(txt_gz, GZ_POVOS)
    cter = conta_gazetteer(txt_gz, GZ_TERRITORIOS)

    # Entradas do dicionário SEM nenhuma menção no filtro atual. Só aparecem
    # aqui porque o gazetteer é uma lista regional curada, não uma lista extraída
    # do corpus: a ausência é lacuna da coleta, não inexistência do povo/terra.
    _sem_pov = [k for k in GZ_POVOS if k not in set(cpov["nome"])] if not cpov.empty else list(GZ_POVOS)
    _sem_ter = [k for k in GZ_TERRITORIOS if k not in set(cter["nome"])] if not cter.empty else list(GZ_TERRITORIOS)

    cc1, cc2 = st.columns(2)
    with cc1:
        st.markdown("**Povos (etnônimos) mais citados**")
        if not cpov.empty:
            fig = px.bar(cpov.sort_values("n"), x="n", y="nome", orientation="h",
                         text="n", color_discrete_sequence=[PALETA[0]])
            fig.update_layout(showlegend=False, height=max(300, len(cpov) * 34),
                              xaxis_title="Nº de TCCs que citam", yaxis_title="")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Nenhum etnônimo citado no filtro atual.")
    with cc2:
        st.markdown("**Territórios / Terras Indígenas mais citados**")
        if not cter.empty:
            fig = px.bar(cter.sort_values("n"), x="n", y="nome", orientation="h",
                         text="n", color_discrete_sequence=[PALETA[1]])
            fig.update_layout(showlegend=False, height=max(300, len(cter) * 34),
                              xaxis_title="Nº de TCCs que citam", yaxis_title="")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Nenhum território citado no filtro atual.")

    # Alerta de manutenção: nomes citados no corpus fora do dicionário.
    _novos = candidatos_gazetteer(chave=str(CSV.stat().st_mtime))
    if not _novos.empty:
        with st.expander(f"🔎 Manutenção do dicionário: {len(_novos)} nome(s) "
                         "citado(s) no corpus que ainda não constam do gazetteer"):
            st.caption(
                "Encontrados pelas fórmulas usuais do texto (\"comunidade indígena X\", "
                "\"Terra Indígena X\", \"povo X\"), com 2 ou mais TCCs. São **sugestões a "
                "conferir**, não detecção automática de etnônimo: podem ser nomes de "
                "escola, de fazenda ou trechos de frase. Depois de confirmados, acrescente "
                "ao gazetteer no código para entrarem nas contagens.")
            st.dataframe(
                _novos.rename(columns={"nome": "Nome citado", "tipo": "Citado como",
                                       "n": "TCCs"}),
                use_container_width=True, hide_index=True)
    else:
        st.caption("✅ Dicionário em dia: nenhum nome de comunidade, terra ou povo "
                   "citado em 2 ou mais TCCs ficou de fora do gazetteer. "
                   "A verificação roda sobre todo o corpus a cada atualização.")

    if _sem_pov or _sem_ter:
        st.caption(
            "Sem menção no filtro atual, embora constem no dicionário regional: "
            + ("**povos:** " + ", ".join(_sem_pov) + ". " if _sem_pov else "")
            + ("**territórios:** " + ", ".join(_sem_ter) + ". " if _sem_ter else "")
            + "A ausência indica lacuna da coleta, não inexistência do povo ou "
              "da terra indígena.")

    st.markdown("**Povos citados × curso**")
    linhas = []
    for nome, variantes in GZ_POVOS.items():
        mask = txt_gz.str.contains(_pat_gz(variantes), regex=True)
        if mask.any():
            sub = f[mask.values]
            for curso, n in sub["curso_det"].value_counts().items():
                linhas.append({"Povo": nome, "Curso": curso, "n": int(n)})
    if linhas:
        ct = (pd.DataFrame(linhas)
              .pivot_table(index="Povo", columns="Curso", values="n",
                           aggfunc="sum", fill_value=0))
        fig = px.imshow(ct, text_auto=True, color_continuous_scale=SEQ_NECPF,
                        aspect="auto")
        fig.update_layout(height=max(300, len(ct) * 40), xaxis_title="",
                          yaxis_title="")
        st.plotly_chart(fig, use_container_width=True)
    st.caption("⚠️ Menção ≠ centralidade: um TCC pode citar um povo de passagem.")

    # Lista de TCCs filtrada por povo/território
    st.markdown("---")
    st.markdown("#### TCCs por povo ou território citado")
    opcoes_gz = {"Todos": None}
    for nome in sorted(GZ_POVOS.keys()):
        opcoes_gz[f"Povo: {nome}"] = ("pov", nome)
    for nome in sorted(GZ_TERRITORIOS.keys()):
        opcoes_gz[f"Território: {nome}"] = ("ter", nome)
    sel_gz = st.selectbox("Filtrar por povo ou território",
                          list(opcoes_gz.keys()), key="gz_sel")
    val_gz = opcoes_gz[sel_gz]
    if val_gz is None:
        filt_gz = f
    else:
        tipo_gz, nome_gz = val_gz
        variantes_gz = (GZ_POVOS if tipo_gz == "pov" else GZ_TERRITORIOS)[nome_gz]
        mask_gz = txt_gz.str.contains(_pat_gz(variantes_gz), regex=True)
        filt_gz = f[mask_gz.values]
    st.caption(f"{len(filt_gz)} TCC(s) encontrado(s).")
    lista_tccs(filt_gz, key="gz_tccs",
               cols=["id", "curso_det", "titulo", "autor", "ano_num"])

# Aba 9: Co-ocorrência de palavras-chave
if secao == "Palavras-chave":
    st.subheader("Co-ocorrência de palavras-chave")
    st.caption("Palavras-chave informadas pelos autores (não os tópicos do LDA). "
               "Agrupadas por forma normalizada (sem acento/caixa); exibe a grafia "
               "mais frequente.")
    listas = [kw for kw in f["palavras_chave"].dropna().map(parse_keywords) if kw]
    freq, grafia = Counter(), {}
    for kws in listas:
        for original, chave in {(o, c) for o, c in kws}:
            freq[chave] += 1
            grafia.setdefault(chave, Counter())[original] += 1
    if not freq:
        st.info("Sem palavras-chave no filtro atual.")
    else:
        disp = {k: grafia[k].most_common(1)[0][0] for k in freq}
        topn = st.slider("Top N palavras-chave", 10, 40, 20, key="kw_n")
        top = [k for k, _ in freq.most_common(topn)]
        dfreq = pd.DataFrame({"kw": [disp[k] for k in top],
                              "n": [freq[k] for k in top]})
        fig = px.bar(dfreq.sort_values("n"), x="n", y="kw", orientation="h",
                     text="n", color_discrete_sequence=[PALETA[2]])
        fig.update_layout(showlegend=False, height=max(320, len(dfreq) * 26),
                          xaxis_title="Nº de TCCs", yaxis_title="")
        st.plotly_chart(fig, use_container_width=True)

        st.markdown("**Rede de co-ocorrência** (palavras-chave que aparecem juntas)")
        min_co = st.slider("Co-ocorrências mínimas para ligar", 1, 5, 2, key="kw_co")
        topset = set(top)
        co, nodefreq = Counter(), Counter()
        for kws in listas:
            chaves = sorted({c for _, c in kws if c in topset})
            for c in chaves:
                nodefreq[c] += 1
            for i in range(len(chaves)):
                for j in range(i + 1, len(chaves)):
                    co[(chaves[i], chaves[j])] += 1
        G = nx.Graph()
        for (a, b), w in co.items():
            if w >= min_co:
                G.add_edge(a, b, weight=w)
        for n in list(G.nodes()):
            G.nodes[n]["size"] = nodefreq[n]
        G = nx.relabel_nodes(G, {n: disp[n] for n in G.nodes()})
        figr = fig_rede(G, cor_no=PALETA[2])
        if figr:
            st.plotly_chart(figr, use_container_width=True)
        else:
            st.info("Nenhuma co-ocorrência atinge o mínimo escolhido.")
    st.caption(f"⚠️ {int(f['palavras_chave'].isna().sum())} TCCs sem palavras-chave "
               "no filtro (excluídos).")

    # ── Palavras-chave separadas por TCC (cada termo em uma coluna) ──────────
    st.markdown("---")
    st.markdown("#### 📋 Palavras-chave separadas por TCC")
    st.caption("Cada palavra-chave em sua própria coluna, preservando a grafia. "
               "Separador detectado por entrada (`;`, vírgula, quebra de linha ou "
               "ponto); rótulo 'Palavras-chave:' e pontuação final removidos.")
    kw_listas = f["palavras_chave"].map(split_palavras_chave)
    maxk = int(kw_listas.map(len).max() or 0)
    if maxk == 0:
        st.info("Sem palavras-chave separáveis no filtro atual.")
    else:
        reg = []
        for (_, row), kws in zip(f.iterrows(), kw_listas):
            d = {"id": row["id"], "Curso": row["curso_det"], "Título": row["titulo"],
                 "Autor (sigla)": row["autor"],
                 "Ano": "" if pd.isna(row["ano_num"]) else str(int(row["ano_num"])),
                 "Nº": len(kws)}
            for i in range(maxk):
                d[f"Palavra-chave {i+1}"] = kws[i] if i < len(kws) else ""
            reg.append(d)
        kdf = pd.DataFrame(reg)
        st.dataframe(kdf, use_container_width=True, hide_index=True, height=360)

    st.markdown("---")
    lista_faltando(f, "palavras_chave", "palavras-chave", "falta_kw")

# Aba 10: Rede de bancas examinadoras
if secao == "Bancas":
    st.subheader("Rede de bancas examinadoras")
    pct = f["banca_examinadora"].map(_tem_valor).mean() * 100 if len(f) else 0
    st.caption(f"Co-participação **entre membros avaliadores** (o presidente/"
               f"orientador de cada banca é EXCLUÍDO aqui, ver análise própria "
               f"abaixo). Dois nomes se ligam quando avaliaram o mesmo TCC. "
               f"Preenchido em ~{pct:.0f}% dos TCCs no filtro; ausência = lacuna "
               "de coleta, não inexistência de banca.")

    with st.expander("📖 Como construímos a rede de bancas (metodologia)"):
        st.markdown("""
A rede mostra **quem avaliou TCCs junto com quem**. Ela é construída em quatro
passos, a partir do campo *Membros da banca examinadora* do cadastro do NECPF, 
um texto livre, preenchido com grafias e formatos variados.

**1. Leitura do campo.** Cada registro de banca é um texto único (ex.:
*"Prof. Dr. Héctor José García Mendoza, UFRR; Profa. Dra. Edileusa do Socorro…"*).
Separamos os nomes nos sinais usados pelos catalogadores: ponto-e-vírgula, barra
`|`, quebra de linha, vírgula e a conjunção "e".

**2. Limpeza de cada nome.** De cada trecho removemos:
- **Titulação**, Prof./Profa., Dr./Dra., Me., Msc., Esp., Mestre, Doutor(a)…;
- **Instituição e função**, UFRR, Universidade, Instituto, Curso de…, "membro",
  "orientador", "presidente", e o que vem entre parênteses;
- "não informado" e fragmentos com menos de duas palavras.

  A **grafia com acentos é preservada** (ex.: *Héctor José García Mendoza*); a
  remoção de acento serve só internamente, para agrupar variações do mesmo nome.

**3. Montagem da rede (co-participação).** Para cada TCC, os **membros avaliadores**
formam um pequeno grupo totalmente ligado entre si, cada um se conecta a todos os
outros daquela mesma banca. O **presidente/orientador é excluído** desta rede (ele
tem uma análise própria, *Orientador × membros*, mais abaixo). Quando duas pessoas
avaliam **vários** TCCs juntas, a ligação fica **mais forte** (maior peso). O
**tamanho de cada nó** é o número de bancas em que a pessoa participou como membro.

**4. Filtro de recorrência.** O controle *"Mínimo de bancas para incluir o membro"*
remove participantes esporádicos, deixando visível o núcleo recorrente.

**Limites (leitura exploratória).** A extração de um texto livre
é sujeita a falhas; nomes muito abreviados ou colados podem escapar. A rede
retrata **a coleta atual**, não o universo de bancas, ausência de um vínculo
significa lacuna de cadastro, não que a co-participação não existiu.
""")

    with st.expander("🧭 Como interpretar a imagem (o que cada relação significa)"):
        st.markdown("""
**O que cada elemento da rede quer dizer:**

- **Cada círculo é um professor.** Quanto **maior** o círculo, em **mais bancas**
  a pessoa participou, passe o mouse para ver o número exato. Círculos grandes
  são avaliadores recorrentes na formação daquele conjunto de cursos.
- **Cada linha é uma co-participação:** os dois professores ligados **avaliaram
  pelo menos um mesmo TCC juntos**.
- **A proximidade conta uma história:** o desenho aproxima quem avalia junto com
  **frequência**. Assim, professores que dividem muitas bancas acabam **vizinhos**,
  formando **agrupamentos**.
- **Os agrupamentos** costumam corresponder a um **curso ou área**, um núcleo de
  docentes que se avaliam mutuamente (ex.: o núcleo do Insikiran, o de Matemática,
  o de História aparecem como "ilhas" distintas).
- **Nós nas pontas ou soltos** participam de poucas bancas ou têm poucos parceiros
  recorrentes, costumam ser examinadores externos ou pontuais.
- **Pontes entre agrupamentos** (uma pessoa ligando duas "ilhas") são docentes que
  **circulam entre cursos/áreas**.

**O que a relação NÃO diz:**

- A **espessura da linha é sempre a mesma**, ela não mostra quantas vezes os dois
  avaliaram juntos. Essa intensidade aparece na **proximidade** (vínculos repetidos
  puxam os nós para perto) e no controle de "mínimo de bancas".
- Estar na mesma banca **não implica** concordância, parceria de pesquisa ou
  hierarquia, só que se encontraram numa avaliação.
- A rede mostra **a coleta atual**, não o universo real de bancas.

**Para ler na prática:** aumente o *"mínimo de bancas para incluir o membro"* para
ver só o núcleo recorrente; observe quem são os **círculos grandes e centrais**
(avaliadores muito requisitados) e quem faz **ponte** entre as ilhas.

> Aqui o **orientador de cada banca não entra**, esta rede é só entre os
> **membros avaliadores**. A relação do orientador com quem ele convida está na
> análise *Orientador × membros*, logo abaixo.
""")

    # membros AVALIADORES de cada banca (sem o orientador): colunas banca_membro_*
    _MCOLS = [c for c in ["banca_membro_1", "banca_membro_2", "banca_membro_3",
                          "banca_membro_4"] if c in f.columns]

    cursos_bn = ["Todos os cursos"] + [c for c in ORDEM_CURSOS_DET
                                       if c in f["curso_det"].unique()]
    sel_curso_bn = st.selectbox("Curso (com habilitação) para a rede de membros",
                                cursos_bn, key="bn_curso")
    fb = f if sel_curso_bn == "Todos os cursos" else f[f["curso_det"] == sel_curso_bn]

    membros_por_tcc, cont = [], Counter()
    for _, row in fb.iterrows():
        nomes = [str(row[c]).strip() for c in _MCOLS
                 if pd.notna(row[c]) and str(row[c]).strip() not in ("", "nan")]
        if nomes:
            membros_por_tcc.append(nomes)
            for nm in nomes:
                cont[nm] += 1
    if not cont:
        st.info("Sem membros de banca utilizáveis no filtro atual.")
    else:
        top = pd.DataFrame(cont.most_common(20), columns=["membro", "n"])
        st.markdown("**Quem mais participou como membro avaliador** (sem contar como orientador)")
        fig = px.bar(top.sort_values("n"), x="n", y="membro", orientation="h",
                     text="n", color_discrete_sequence=[PALETA[1]])
        fig.update_layout(showlegend=False, height=max(320, len(top) * 26),
                          xaxis_title="Nº de bancas (como membro)", yaxis_title="")
        st.plotly_chart(fig, use_container_width=True)

        st.markdown("**Rede de co-participação entre membros** (sem o orientador)"
                    + ("" if sel_curso_bn == "Todos os cursos"
                       else f", {sel_curso_bn}"))
        min_b = st.slider("Mínimo de bancas para incluir o membro", 1, 4, 2,
                          key="bn_min")
        G = nx.Graph()
        for nomes in membros_por_tcc:
            elig = [n for n in nomes if cont[n] >= min_b]
            for n in elig:
                G.add_node(n)
            for i in range(len(elig)):
                for j in range(i + 1, len(elig)):
                    if G.has_edge(elig[i], elig[j]):
                        G[elig[i]][elig[j]]["weight"] += 1
                    else:
                        G.add_edge(elig[i], elig[j], weight=1)
        for n in list(G.nodes()):
            G.nodes[n]["size"] = cont[n]
        figr = fig_rede(G, cor_no=PALETA[1])
        if figr:
            st.plotly_chart(figr, use_container_width=True)
        else:
            st.info("Poucos membros atingem o mínimo escolhido para formar rede.")

    # ── NOVA ANÁLISE: Orientador × membros da banca ──────────────────────────
    st.markdown("---")
    st.markdown("### Orientador × membros da banca")
    st.caption("Quem cada orientador costuma convidar para as bancas que preside. "
               "Cada aresta liga um **orientador** (verde) a um **membro avaliador** "
               "(âmbar); a espessura/proximidade reflete quantas vezes esse membro "
               "participou de bancas daquele orientador. Revela 'círculos' de "
               "avaliação por área/curso. Indício exploratório.")

    # pares orientador → membro
    par = Counter(); ori_cont = Counter(); mem_cont = Counter()
    for _, row in f.iterrows():
        ori = str(row["orientador"]).strip()
        if not _tem_valor(ori):
            continue
        mems = [str(row[c]).strip() for c in _MCOLS
                if pd.notna(row[c]) and str(row[c]).strip() not in ("", "nan")]
        for m in mems:
            par[(ori, m)] += 1
            ori_cont[ori] += 1
            mem_cont[m] += 1

    if not par:
        st.info("Sem pares orientador-membro no filtro atual.")
    else:
        cc1, cc2 = st.columns([1, 1])
        with cc1:
            min_par = st.slider("Mínimo de co-participações para ligar", 1, 4, 1,
                                key="om_min")
        with cc2:
            min_ori = st.slider("Mínimo de bancas do orientador", 1, 6, 2,
                                key="om_ori")
        Gb = nx.Graph()
        for (ori, m), w in par.items():
            if w >= min_par and ori_cont[ori] >= min_ori:
                no_o, no_m = f"🟢 {ori}", m
                Gb.add_node(no_o, cor=PALETA[2], _tipo="ori")
                Gb.add_node(no_m, cor=PALETA[4], _tipo="mem")
                Gb.add_edge(no_o, no_m, weight=w)
        for n in list(Gb.nodes()):
            base = ori_cont if Gb.nodes[n]["_tipo"] == "ori" else mem_cont
            Gb.nodes[n]["size"] = base.get(n.replace("🟢 ", ""), 1)
        figb = fig_rede(Gb, cor_no=PALETA[2])
        if figb:
            st.caption("🟢 orientador · 🟡 membro avaliador")
            st.plotly_chart(figb, use_container_width=True)
        else:
            st.info("Poucos pares atingem os mínimos escolhidos para formar rede.")

        st.markdown("**Detalhe por orientador**, membros mais convidados")
        oris_disp = sorted([o for o, c in ori_cont.items() if c >= 2])
        if oris_disp:
            sel_o = st.selectbox("Selecione o orientador", oris_disp, key="om_sel")
            linhas_om = [(m, w) for (o, m), w in par.items() if o == sel_o]
            dfo = (pd.DataFrame(linhas_om, columns=["Membro", "Bancas juntos"])
                   .sort_values("Bancas juntos", ascending=True))
            figo = px.bar(dfo, x="Bancas juntos", y="Membro", orientation="h",
                          text="Bancas juntos", color_discrete_sequence=[PALETA[4]])
            figo.update_layout(showlegend=False, height=max(260, len(dfo) * 30),
                               xaxis_title="Nº de bancas juntos", yaxis_title="")
            st.plotly_chart(figo, use_container_width=True)

    # ── Lacunas no cadastro de bancas (filtrável por curso) ──────────────────
    st.markdown("---")
    st.markdown("#### 🔎 TCCs com cadastro de banca a completar")
    st.caption("Lacunas no campo de banca examinadora, para preencher a partir "
               "dos PDFs. 'Ausente' = campo vazio/'não informado'; "
               "'Incompleta' = só 1 nome registrado (banca tem ≥ 2 membros + orientador).")

    def _situacao_banca(v):
        if not _tem_valor(v):
            return "Ausente"
        n = len(parse_banca(v))
        if n == 0:
            return "Ausente"
        if n == 1:
            return "Incompleta (1 membro)"
        return "OK"

    fb = f.copy()
    fb["situacao_banca"] = fb["banca_examinadora"].map(_situacao_banca)
    fb["n_membros_banca"] = fb["banca_examinadora"].map(lambda v: len(parse_banca(v)))
    faltam = fb[fb["situacao_banca"] != "OK"]

    if faltam.empty:
        st.success("Todos os TCCs do filtro atual têm banca cadastrada (≥ 2 membros).")
    else:
        # resumo por curso (quantos faltam em cada)
        resumo = (faltam.groupby("curso_det")["situacao_banca"]
                  .value_counts().unstack(fill_value=0))
        for col in ("Ausente", "Incompleta (1 membro)"):
            if col not in resumo.columns:
                resumo[col] = 0
        resumo["Total a completar"] = resumo.sum(axis=1)
        resumo = resumo.reindex([c for c in ORDEM_CURSOS_DET if c in resumo.index])
        st.markdown("**Resumo por curso**")
        st.dataframe(resumo.reset_index().rename(columns={"curso_det": "Curso"}),
                     use_container_width=True, hide_index=True)

        cursos_op = ["Todos os cursos"] + [c for c in ORDEM_CURSOS_DET
                                           if c in faltam["curso_det"].unique()]
        sel_cf = st.selectbox("Filtrar por curso", cursos_op, key="banca_falta_curso")
        flt = faltam if sel_cf == "Todos os cursos" else faltam[faltam["curso_det"] == sel_cf]
        st.caption(f"{len(flt)} TCC(s) com cadastro de banca a completar.")
        lista_tccs(flt, key="banca_falta",
                   cols=["id", "curso_det", "situacao_banca", "n_membros_banca",
                         "titulo", "autor", "orientador", "ano_num"])

# Aba 11: Orientador × tema (tópico LDA)
if secao == "Orientador × tema":
    st.subheader("Orientador × tema (tópico LDA)")
    st.caption(f"Distribuição dos TCCs de cada orientador recorrente (≥2 TCCs) "
               f"pelos {len(TOPICOS)} tópicos do LDA. ⚠️ Tópico é indício, não "
               "categoria; o N por orientador é pequeno, leitura qualitativa.")
    fo = f[f["orientador"].apply(_tem_valor) & f["topico_dom"].notna()].copy()
    if fo.empty:
        st.info("Sem orientador/tópico utilizável no filtro atual.")
    else:
        fo["topico_dom"] = fo["topico_dom"].astype(int)
        rec = fo["orientador"].value_counts()
        rec = rec[rec >= 2].index.tolist()
        fo = fo[fo["orientador"].isin(rec)]
        if fo.empty:
            st.info("Nenhum orientador com 2+ TCCs (com tópico) no filtro atual.")
        else:
            fo["Tópico"] = fo["topico_dom"].map(lambda i: f"T{i}")
            ct = pd.crosstab(fo["orientador"], fo["Tópico"])
            ct = ct[[c for c in [f"T{i}" for i in range(len(TOPICOS))]
                     if c in ct.columns]]
            fig = px.imshow(ct, text_auto=True, color_continuous_scale=SEQ_NECPF,
                            aspect="auto")
            fig.update_layout(height=max(320, len(ct) * 34), xaxis_title="Tópico",
                              yaxis_title="")
            st.plotly_chart(fig, use_container_width=True)
            st.markdown("**Legenda dos tópicos:**")
            for i, info in TOPICOS.items():
                st.markdown(f"- **T{i}**, {info['rotulo']}")

# Aba 12: Análise temática por curso (leitura qualitativa)
def _secao_md(texto, titulo_contem):
    """Extrai uma seção (## ...) do markdown pelo trecho do título."""
    for bloco in re.split(r"(?m)^##\s+", texto):
        primeira = bloco.split("\n", 1)[0].lower()
        if titulo_contem.lower() in primeira:
            return "## " + bloco.strip()
    return ""

# Curso → (arquivo .md, {eixo temático: [ids]}). Os eixos espelham o .md e
# alimentam o gráfico-resumo; o texto integral vem do .md (fonte única).
TEMATICAS = {
    "Música": {
        "arquivo": "analise_tematica_musica.md",
        "eixos": {
            # Cada TCC entra em UM eixo (o foco principal declarado no resumo),
            # para que a soma das barras seja igual ao total do curso. As
            # sobreposições temáticas são comentadas no texto da análise.
            "Educação básica e formação docente": [91, 94, 98, 85, 86, 212, 87, 95, 332, 333, 334],
            "Instrumentos e ensino coletivo": [89, 83, 96, 109, 331],
            "Cultura regional e identidade": [84, 97, 82],
            "Religião e ritual": [108, 90, 99, 245],
            "Inclusão e políticas públicas": [93, 211, 330],
            "Pontuais (teoria musical)": [92],
        },
    },
    "Insikiran — Ciências da Natureza": {
        "arquivo": "analise_tematica_insikiran_natureza.md",
        "eixos": {
            "Etnomatemática e ensino de matemática":
                [5, 8, 73, 75, 77, 78, 100, 102, 103, 117, 118, 139, 141, 151, 203, 206, 207, 210, 321],
            "Ciências, química e educação ambiental":
                [6, 7, 10, 79, 80, 81, 104, 105, 115, 209, 319],
            "Plantas medicinais, alimentação e saberes tradicionais":
                [9, 74, 76, 101, 106, 107, 116, 140, 142, 143, 144, 150, 152, 153, 318, 320],
        },
    },
    "Insikiran — Ciências Sociais": {
        "arquivo": "analise_tematica_insikiran_sociais.md",
        "eixos": {
            "Atividades sociais e Método Indutivo Intercultural": [24, 27, 28, 69, 71, 131, 138],
            "Cultura material, artesanato e patrimônio": [70, 72, 132, 136, 137],
            "Narrativas, história e memória": [25, 68, 88, 133, 323],
            "Saúde, plantas medicinais e bem-estar": [67, 134, 135, 322],
            "Gestão escolar e migração (pontuais)": [26, 66],
        },
    },
    "Insikiran — Comunicação e Artes": {
        "arquivo": "analise_tematica_insikiran_comunicacao.md",
        "eixos": {
            "Leitura, escrita e formação de leitores": [50, 54, 60, 61],
            "Ensino de línguas indígenas": [56, 57, 58, 59, 64],
            "Narrativas orais, mitos e lendas": [52, 53, 63],
            "Jogos pedagógicos e lúdico": [11, 55],
            "Cantos, arte e cultura": [51, 62],
            "Inclusão e etnociência (pontuais)": [65, 130],
        },
    },
    "Pedagogia": {
        "arquivo": "analise_tematica_pedagogia.md",
        "eixos": {
            "Estágio supervisionado e Residência Pedagógica": [21, 23, 33, 34, 35, 44, 45, 47],
            "Coordenação e gestão pedagógica": [22, 31, 36, 38, 39, 49],
            "Educação infantil, jogos e brincadeiras": [32, 40, 48, 149],
            "Educação especial e inclusão": [20, 30, 113, 114],
            "Pedagogia em contextos não-escolares": [42, 110, 111, 112],
            "Formação docente e educação indígena (pontuais)": [37, 41, 43],
        },
    },
    "História": {
        "arquivo": "analise_tematica_historia.md",
        "eixos": {
            "Ensino de História e formação docente":
                [160, 167, 170, 172, 178, 183, 185, 195, 198, 199, 201, 204, 220, 224,
                 253, 259, 260, 267, 271, 275, 310, 313, 317, 347],
            "Política, território e geopolítica":
                [145, 163, 166, 171, 196, 200, 252, 255, 258, 265, 270, 272, 273, 274,
                 288, 291, 297, 299, 303, 304, 305, 326],
            "Povos indígenas, terras e violência":
                [146, 154, 164, 168, 175, 179, 184, 194, 221, 223, 225, 229, 231, 235,
                 256, 257, 263, 264, 268, 312, 314],
            "Patrimônio, memória e cultura":
                [161, 169, 205, 213, 217, 219, 261, 287, 290, 296, 308, 311, 316, 338],
            "Religião e religiosidade":
                [147, 156, 157, 176, 177, 181, 182, 222, 226, 228, 298, 307, 325, 340],
            "História internacional e historiografia":
                [155, 162, 227, 232, 233, 234, 292, 293, 295, 302, 315, 339, 350],
            "Gênero, mulheres e violência":
                [158, 159, 165, 173, 180, 197, 202, 208, 230, 269, 324],
            "Educação, trabalho e sociedade":
                [262, 266, 286, 289, 294, 309, 349],
            "Migração e formação urbana":
                [174, 254, 300, 301, 306, 328, 329, 348],
        },
    },
    "Ciências Biológicas": {
        "arquivo": "analise_tematica_ciencias_biologicas.md",
        "eixos": {
            "Ensino de Biologia e recursos didáticos": [242, 247, 249, 250, 277, 278, 284, 285, 336, 337],
            "Saúde, epidemiologia e bem-estar": [243, 244, 280, 282, 335, 346],
            "Botânica, taxonomia e biodiversidade": [251, 276, 279, 283],
            "Plantas medicinais, bioatividade e etnobiologia": [241, 248, 327],
            "Qualidade da água e ambiente": [246, 281],
        },
    },
    "Matemática": {
        "arquivo": "analise_tematica_matematica.md",
        "eixos": {
            "ASP Discente (Galperin, Talízina e Majmutov)": [120, 121, 122, 123, 124, 125, 126],
            "ASP fundamentada em Galperin": [1, 2, 4, 18, 128],
            "Estudos sobre o próprio método": [119, 127],
            "Educação especial e Libras": [3],
        },
    },
    "LEDUCARR — Ciências Humanas e Sociais": {
        "arquivo": "analise_tematica_leducarr_humanas.md",
        "eixos": {
            # 129 e 186: provável duplicata da fonte, mantida e sinalizada no .md.
            "Escola do campo: condições, evasão e EJA": [129, 186, 188, 193],
            "Educação escolar indígena e autonomia": [189, 190],
            "Formação docente: PIBID e Residência Pedagógica": [19, 191],
            "Pontuais: Geografia e literatura": [187, 192],
        },
        "duplicatas": [(129, 186)],
    },
    "LEDUCARR — Ciências da Natureza e Matemática": {
        "arquivo": "analise_tematica_leducarr_natureza.md",
        "eixos": {
            "Ensino de matemática: jogos, lúdico e literatura": [214, 216, 236],
            "Educação ambiental e ambiente local": [218, 237],
            "Ensino de ciências em escola indígena": [215],
        },
    },
    "Letras": {
        "arquivo": "analise_tematica_letras.md",
        "eixos": {
            # 12/148 e 14/238: prováveis duplicatas da fonte, sinalizadas no .md.
            "Linguística: léxico, variação e metáfora": [12, 16, 148, 240],
            "Literatura, gênero e sociedade": [14, 238],
            "Ensino de línguas": [13, 239],
            "Pontuais: tradução e saúde mental": [15, 17],
        },
        "duplicatas": [(12, 148), (14, 238)],
    },
    "Artes Visuais": {
        "arquivo": "analise_tematica_artes_visuais.md",
        "eixos": {
            "Performance e corpo": [341, 345],
            "Ensino de artes e formação docente": [343, 344],
            "Linguagens visuais: animação": [342],
        },
    },
}

def _n_corpus_tem(chave):
    """TCCs do corpus no recorte da leitura: habilitação (curso_det) quando a
    chave é uma habilitação; senão, o grupo inteiro (ex.: Letras)."""
    col = "curso_det" if (df["curso_det"] == chave).any() else "grupo_tcc"
    return int((df[col] == chave).sum())


def _conferencia_tematica():
    """Uma linha por curso: corpus × leitura. Calculada a cada carga, para que
    a aba acuse sozinha quando chegar catalogação nova."""
    linhas = []
    for chave, info in TEMATICAS.items():
        ids = [i for v in info["eixos"].values() for i in v]
        n_corpus = _n_corpus_tem(chave)
        n_dup = len(info.get("duplicatas", []))
        ok = len(ids) == len(set(ids)) == n_corpus
        linhas.append({
            "Curso / habilitação": chave,
            "TCCs no corpus": n_corpus,
            "TCCs nos eixos": len(set(ids)),
            "Eixos": len(info["eixos"]),
            "Prováveis duplicatas": n_dup,
            "Trabalhos distintos": len(set(ids)) - n_dup,
            "Confere": "✅" if ok else "⚠️",
        })
    return pd.DataFrame(linhas)


if secao == "Análise temática por curso":
    st.subheader("Análise temática por curso")
    st.caption("Leitura temática **qualitativa** (por leitura, não por algoritmo) "
               "dos TCCs de cada curso, a partir de título + resumo + palavras-chave. "
               "É a leitura temática principal do painel. A modelagem LDA está suspensa desde 09/10/2026.")

    # ── Conferência geral: corpus × leitura ──
    conf = _conferencia_tematica()
    _ids_tem = {i for _c in TEMATICAS.values() for _v in _c["eixos"].values() for i in _v}
    _fora = df.loc[~df["id"].isin(_ids_tem)]
    c1, c2, c3 = st.columns(3)
    c1.metric("TCCs no corpus", N_TOTAL)
    c2.metric("TCCs classificados em eixos", len(_ids_tem & set(df["id"])))
    c3.metric("Cursos e habilitações lidos", len(TEMATICAS))
    if len(_fora):
        st.warning(f"⚠️ {len(_fora)} TCCs ainda sem eixo temático: "
                   + ", ".join(sorted(_fora["curso_det"].dropna().unique()))
                   + ". A leitura precisa ser atualizada.")
    with st.expander("Conferência: TCCs do corpus × TCCs classificados, por curso",
                     expanded=bool((conf["Confere"] != "✅").any())):
        st.dataframe(conf, hide_index=True, use_container_width=True)
        st.caption("Cada TCC entra em **um único eixo**. *Confere* = sem TCC repetido "
                   "entre eixos e soma dos eixos igual ao corpus. *Prováveis duplicatas* "
                   "são registros que parecem o mesmo trabalho cadastrado duas vezes. "
                   "Eles seguem contados, como estão na fonte, e sinalizados no texto.")

    # ── Curso selecionado ──
    st.markdown("---")
    sel_tem = st.selectbox("Curso / habilitação", list(TEMATICAS.keys()),
                           key="tematica_curso")
    info = TEMATICAS[sel_tem]
    _pt = BASE / "outputs" / "analise" / info["arquivo"]
    texto = _pt.read_text(encoding="utf-8") if _pt.exists() else ""
    eixos = info["eixos"]
    _n_corpus = _n_corpus_tem(sel_tem)
    _soma = sum(len(v) for v in eixos.values())
    n_unicos = len({i for ids in eixos.values() for i in ids})

    de = pd.DataFrame({"Eixo temático": list(eixos.keys()),
                       "TCCs": [len(v) for v in eixos.values()]})
    de["%"] = (100 * de["TCCs"] / max(_soma, 1)).round(1)
    de["rótulo"] = de.apply(lambda r: f"{r['TCCs']} ({r['%']:.0f}%)".replace(".", ","), axis=1)
    de = de.sort_values("TCCs")
    fig = px.bar(de, x="TCCs", y="Eixo temático", orientation="h", text="rótulo",
                 color_discrete_sequence=[PALETA[3]],
                 hover_data={"rótulo": False, "%": True})
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_layout(showlegend=False, height=max(320, len(de) * 46),
                      xaxis_title="Nº de TCCs", yaxis_title="",
                      xaxis_range=[0, de["TCCs"].max() * 1.25],
                      title=f"{sel_tem}: {_soma} TCCs em {len(eixos)} eixos")
    st.plotly_chart(fig, use_container_width=True)

    _dups = info.get("duplicatas", [])
    st.caption(
        f"Soma das barras: {_soma} TCCs. Corpus de {sel_tem}: {_n_corpus} TCCs. "
        "Cada trabalho entra em **um único eixo** (o foco principal do resumo). "
        + (("Há 1 provável duplicata da fonte " if len(_dups) == 1 else
            f"Há {len(_dups)} prováveis duplicatas da fonte ")
           + f"(ids {'; '.join(f'{a} e {b}' for a, b in _dups)}): contando cada trabalho "
           f"uma vez, são {n_unicos - len(_dups)} trabalhos distintos. "
           if _dups else ""))

    # Trava de consistência: avisa se os eixos deixarem de refletir o corpus.
    if _soma != n_unicos:
        st.warning(f"⚠️ Inconsistência: a soma dos eixos ({_soma}) difere dos TCCs "
                   f"distintos classificados ({n_unicos}). Algum trabalho está em "
                   "mais de um eixo.")
    if n_unicos != _n_corpus:
        st.warning(f"⚠️ A leitura cobre {n_unicos} TCCs, mas o corpus tem "
                   f"{_n_corpus} em {sel_tem}. A análise temática precisa ser "
                   "atualizada com os trabalhos novos.")

    # ── TCCs de cada eixo (lista consultável) ──
    _lin = [{"id": i, "Eixo temático": e} for e, ids in eixos.items() for i in ids]
    _tab = pd.DataFrame(_lin).merge(df[["id", "titulo", "autor", "ano_num"]],
                                    on="id", how="left")
    _tab["titulo"] = _tab["titulo"].astype(str).str.replace(r"\s+", " ", regex=True)
    _tab = _tab.rename(columns={"titulo": "Título", "autor": "Autor (sigla)", "ano_num": "Ano"})
    _eixo_f = st.selectbox("Ver os TCCs do eixo", ["Todos"] + list(eixos.keys()),
                           key="tematica_eixo")
    if _eixo_f != "Todos":
        _tab = _tab[_tab["Eixo temático"] == _eixo_f]
    st.dataframe(_tab[["id", "Eixo temático", "Título", "Autor (sigla)", "Ano"]],
                 hide_index=True, use_container_width=True,
                 column_config={"Ano": st.column_config.NumberColumn(format="%d")})

    # ── Metodologia ──
    metodo = _secao_md(texto, "como esta análise foi feita")
    if metodo:
        st.markdown("---")
        st.markdown(metodo)

    # ── Análise completa (texto integral) ──
    if texto:
        with st.expander("📄 Ver análise completa (panorama, eixos detalhados, leitura)"):
            st.markdown(texto)
    else:
        st.info(f"A análise temática de {sel_tem} ainda não foi gerada.")

st.markdown("---")
# Rodapé dinâmico: os números vêm das bases carregadas, para não envelhecerem
# quando o corpus cresce. Aqui conta-se a base de egressos INTEIRA.
_rod_tot = AGREG["meta"]["egressos_base"] if AGREG else None
_rod_n_egr = f"{_rod_tot:,}".replace(",", ".") if _rod_tot else None
st.caption(
    f"Fonte: cadastro dos TCCs realizado pelos pesquisadores do NECPF "
    f"({N_TOTAL} TCCs únicos)"
    + (f", com a base de egressos das licenciaturas da UFRR ({_rod_n_egr} egressos, "
       "fornecida pela DTI). " if _rod_n_egr else ". ")
    + "Alunos identificados só por sigla. Dados exploratórios, não censitários: cada número é indício a interpretar. "
    "Laboratório de Indicadores, Dados e Analítica Educacional (LIDAE/NECPF/UFRR).")
