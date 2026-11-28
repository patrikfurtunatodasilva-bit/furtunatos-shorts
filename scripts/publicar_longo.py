#!/usr/bin/env python3
"""Renderiza os roteiros longos pendentes (pasta longos/) e envia ao YouTube agendados para a data_publicacao.

Roda no GitHub Actions. Usa os mesmos secrets dos shorts (YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN).
  python3 scripts/publicar_longo.py                      # fluxo normal
  python3 scripts/publicar_longo.py --teste ARQUIVO.json # só renderiza esse roteiro (com voz), sem enviar
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import render_longo  # noqa: E402
from publicar import JANELA_FUTURO, JANELA_PASSADO, youtube_client  # noqa: E402

PUBLICADOS = os.path.join(ROOT, "publicados_longos.json")


def carregar():
    if os.path.exists(PUBLICADOS):
        with open(PUBLICADOS, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def salvar(d):
    with open(PUBLICADOS, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def montar_descricao(desc, caps):
    linhas = "\n".join(f"{render_longo.fmt_ts(c['inicio'])} {c['titulo']}" for c in caps)
    if "{{CAPITULOS}}" in desc:
        return desc.replace("{{CAPITULOS}}", linhas)
    # remove timestamps escritos à mão (podem estar errados) e anexa os reais
    desc = "\n".join(l for l in desc.splitlines() if not re.match(r"^\s*\(?\d{1,2}:\d{2}", l)).rstrip()
    return f"{desc}\n\nCapítulos:\n{linhas}"


def cortar_tags(tags, limite=480):
    out, tam = [], 0
    for t in tags:
        t = t.replace("<", "").replace(">", "").strip()
        custo = len(t) + (2 if " " in t else 0) + 1
        if not t or tam + custo > limite:
            continue
        out.append(t); tam += custo
    return out


def enviar(yt, video, thumb, r, desc, quando, agora):
    from googleapiclient.http import MediaFileUpload
    status = {"selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}
    if quando > agora + dt.timedelta(minutes=10):
        status["privacyStatus"] = "private"
        status["publishAt"] = quando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        status["privacyStatus"] = "public"
    body = {
        "snippet": {
            "title": r["titulo_youtube"][:100],
            "description": desc[:4900],
            "tags": cortar_tags(r.get("tags", [])),
            "categoryId": "27",
            "defaultLanguage": "pt-BR",
            "defaultAudioLanguage": "pt-BR",
        },
        "status": status,
    }
    media = MediaFileUpload(video, mimetype="video/mp4", chunksize=16 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp["id"]
    thumb_ok = False
    try:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(thumb, mimetype="image/png")).execute()
        thumb_ok = True
    except Exception as e:  # canal sem verificação por telefone não aceita thumbnail personalizada
        print(f"  aviso: thumbnail não enviada ({str(e)[:200]})")
    return vid, status, thumb_ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teste", help="renderiza só este roteiro, com voz, sem enviar")
    args = ap.parse_args()
    os.makedirs(os.path.join(ROOT, "saida"), exist_ok=True)

    if args.teste:
        rid = os.path.splitext(os.path.basename(args.teste))[0]
        out = os.path.join(ROOT, "saida", f"{rid}.mp4")
        total, caps = render_longo.render(args.teste, out, os.path.join(ROOT, "saida", "preview"))
        with open(args.teste, encoding="utf-8") as fh:
            r = json.load(fh)
        print(montar_descricao(r["descricao_youtube"], caps))
        print(f"Teste OK: {out} ({total:.0f}s)")
        return

    agora = dt.datetime.now(dt.timezone.utc)
    pub = carregar()
    yt = None
    feitos = 0
    # reenvia thumbnails que falharam (ex.: canal ainda não verificado no envio)
    for rid, info in pub.items():
        if info.get("thumbnail") is not False:
            continue
        path = os.path.join(ROOT, "longos", f"{rid}.json")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            r = json.load(fh)
        thumb = os.path.join(ROOT, "saida", f"{rid}.png")
        render_longo.thumbnail(r, thumb)
        yt = yt or youtube_client()
        try:
            from googleapiclient.http import MediaFileUpload
            yt.thumbnails().set(videoId=info["video_id"], media_body=MediaFileUpload(thumb, mimetype="image/png")).execute()
            info["thumbnail"] = True
            salvar(pub)
            print(f"- {rid}: thumbnail enviada agora")
        except Exception as e:
            print(f"  aviso: thumbnail de {rid} ainda não aceita ({str(e)[:200]})")
    for path in sorted(glob.glob(os.path.join(ROOT, "longos", "*.json"))):
        with open(path, encoding="utf-8") as fh:
            r = json.load(fh)
        rid = r["id"]
        if rid in pub:
            continue
        quando = dt.datetime.fromisoformat(r["data_publicacao"])
        if quando - agora > JANELA_FUTURO:
            print(f"- {rid}: agendado para {quando}, ainda fora da janela. Pulando.")
            continue
        if agora - quando > JANELA_PASSADO:
            print(f"- {rid}: data {quando} já passou há muito tempo. Pulando.")
            continue
        out = os.path.join(ROOT, "saida", f"{rid}.mp4")
        total, caps = render_longo.render(path, out)
        print(f"- {rid}: renderizado ({total:.0f}s)")
        desc = montar_descricao(r["descricao_youtube"], caps)
        yt = yt or youtube_client()
        vid, status, thumb_ok = enviar(yt, out, os.path.splitext(out)[0] + ".png", r, desc, quando, agora)
        pub[rid] = {
            "video_id": vid,
            "url": f"https://youtu.be/{vid}",
            "titulo": r["titulo_youtube"],
            "duracao_s": round(total),
            "thumbnail": thumb_ok,
            "publicacao": status.get("publishAt", agora.strftime("%Y-%m-%dT%H:%M:%SZ")),
        }
        salvar(pub)
        feitos += 1
        print(f"  enviado: https://youtu.be/{vid} ({status['privacyStatus']}"
              f"{', vai ao ar em ' + status['publishAt'] if 'publishAt' in status else ''})")
    print(f"Concluído. {feitos} vídeo(s) longo(s) enviado(s).")


if __name__ == "__main__":
    main()
