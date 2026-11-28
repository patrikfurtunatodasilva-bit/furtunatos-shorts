#!/usr/bin/env python3
"""Valida um roteiro longo antes do commit.  Uso: python3 scripts/validar_longo.py longos/arquivo.json"""
import datetime as dt
import json
import os
import re
import sys

TIPOS = {"diagrama_arquitetura", "bloco_codigo", "grafico_kpi", "comparacao_tabela", "card_conceito"}
CATEGORIAS = {"BI", "Engenharia de Dados", "IA", "SQL/DAX", "Carreira em Dados"}
MIN_PAL, MAX_PAL = 1250, 1450


def palavras(txt):
    return len(re.findall(r"\S+", txt))


def validar(path):
    erros, avisos = [], []
    with open(path, encoding="utf-8") as fh:
        r = json.load(fh)
    nome = os.path.splitext(os.path.basename(path))[0]
    for k in ("id", "data_publicacao", "tema", "categoria", "titulo_youtube", "thumbnail_texto",
              "descricao_youtube", "tags", "capitulos"):
        if k not in r:
            erros.append(f"falta o campo '{k}'")
    if erros:
        return erros, avisos, 0
    if r["id"] != nome:
        erros.append(f"id '{r['id']}' diferente do nome do arquivo '{nome}'")
    try:
        quando = dt.datetime.fromisoformat(r["data_publicacao"])
        if quando.tzinfo is None:
            erros.append("data_publicacao sem fuso (use -03:00)")
    except ValueError:
        erros.append("data_publicacao inválida")
    if r["categoria"] not in CATEGORIAS:
        avisos.append(f"categoria '{r['categoria']}' fora da lista {sorted(CATEGORIAS)}")
    if len(r["titulo_youtube"]) > 60:
        erros.append(f"titulo_youtube com {len(r['titulo_youtube'])} caracteres (máx. 60)")
    n_thumb = len(r["thumbnail_texto"].split())
    if not 2 <= n_thumb <= 4:
        avisos.append(f"thumbnail_texto com {n_thumb} palavras (ideal 2 a 4)")
    if "{{CAPITULOS}}" not in r["descricao_youtube"]:
        avisos.append("descricao_youtube sem {{CAPITULOS}}: os capítulos serão adicionados no fim")
    if len(",".join(r["tags"])) > 480:
        avisos.append("tags passam de ~480 caracteres; as últimas serão cortadas")
    caps = r["capitulos"]
    if len(caps) != 7:
        erros.append(f"{len(caps)} capítulos (precisa de 7)")
    total = 0
    for ci, cap in enumerate(caps, 1):
        pc = 0
        if not cap.get("cenas"):
            erros.append(f"capítulo {ci} sem cenas"); continue
        for si, c in enumerate(cap["cenas"], 1):
            onde = f"cap {ci} cena {si}"
            if not c.get("narracao", "").strip():
                erros.append(f"{onde}: narração vazia")
            pc += palavras(c.get("narracao", ""))
            if c.get("tipo_visual") not in TIPOS:
                erros.append(f"{onde}: tipo_visual '{c.get('tipo_visual')}' inválido")
            ev = c.get("elemento_visual", {})
            for k in ("titulo_tela", "linguagem_ou_subtipo", "conteudo_visual", "destaque_inferior"):
                if k not in ev:
                    erros.append(f"{onde}: elemento_visual sem '{k}'")
            if len(ev.get("titulo_tela", "").split()) > 7:
                erros.append(f"{onde}: titulo_tela com mais de 7 palavras")
            cv = ev.get("conteudo_visual", [])
            if not cv:
                erros.append(f"{onde}: conteudo_visual vazio")
            tipo = c.get("tipo_visual")
            if tipo == "bloco_codigo" and len(cv) > 14:
                erros.append(f"{onde}: código com {len(cv)} linhas (máx. 14)")
            if tipo == "bloco_codigo" and max((len(x) for x in cv), default=0) > 80:
                avisos.append(f"{onde}: linha de código com mais de 80 caracteres (a fonte vai encolher)")
            if tipo == "comparacao_tabela":
                if len(cv) > 7:
                    erros.append(f"{onde}: tabela com {len(cv)} linhas (máx. 7, com cabeçalho)")
                if max((x.count("|") + 1 for x in cv), default=0) > 4:
                    erros.append(f"{onde}: tabela com mais de 4 colunas")
                if any("|" not in x for x in cv):
                    erros.append(f"{onde}: toda linha da tabela precisa de colunas separadas por '|'")
            if tipo == "grafico_kpi" and len(cv) > 8:
                erros.append(f"{onde}: gráfico com {len(cv)} itens (máx. 8)")
            if tipo == "card_conceito" and len(cv) > 7:
                erros.append(f"{onde}: card com {len(cv)} itens (máx. 7)")
            if tipo == "diagrama_arquitetura" and len(cv) > 10:
                erros.append(f"{onde}: diagrama com {len(cv)} nós (máx. 10)")
            if len(ev.get("destaque_inferior", "")) > 110:
                avisos.append(f"{onde}: destaque_inferior longo ({len(ev['destaque_inferior'])} caracteres)")
            if palavras(c.get("narracao", "")) > 110:
                avisos.append(f"{onde}: narração longa para uma tela só ({palavras(c['narracao'])} palavras); divida em 2 cenas")
        alvo = (110, 200) if ci in (1, 7) else (160, 245)
        if not alvo[0] <= pc <= alvo[1]:
            avisos.append(f"capítulo {ci}: {pc} palavras (esperado ~{150 if ci in (1, 7) else 200})")
        total += pc
    if not MIN_PAL <= total <= MAX_PAL:
        erros.append(f"narração total com {total} palavras (precisa ficar entre {MIN_PAL} e {MAX_PAL})")
    return erros, avisos, total


if __name__ == "__main__":
    ok = True
    for p in sys.argv[1:]:
        e, a, total = validar(p)
        print(f"{p}: {total} palavras de narração")
        for x in a:
            print(f"  AVISO: {x}")
        for x in e:
            print(f"  ERRO: {x}")
        ok = ok and not e
    print("VÁLIDO" if ok else "INVÁLIDO")
    sys.exit(0 if ok else 1)
