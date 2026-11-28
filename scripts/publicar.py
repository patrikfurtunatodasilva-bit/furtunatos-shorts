#!/usr/bin/env python3
"""Renderiza os roteiros pendentes e envia ao YouTube agendados para a data_publicacao.

Roda no GitHub Actions. Precisa dos secrets YT_CLIENT_ID, YT_CLIENT_SECRET e YT_REFRESH_TOKEN.
Uso local para só renderizar:  python3 scripts/publicar.py --so-renderizar
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
import render  # noqa: E402

PUBLICADOS = os.path.join(ROOT, "publicados.json")
JANELA_FUTURO = dt.timedelta(hours=36)   # só envia vídeos que vão ao ar em até 36h
JANELA_PASSADO = dt.timedelta(hours=30)  # roteiro atrasado até 30h ainda é publicado (na hora)


def carregar_publicados():
    if os.path.exists(PUBLICADOS):
        with open(PUBLICADOS, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def salvar_publicados(d):
    with open(PUBLICADOS, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def youtube_client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    faltando = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN") if not os.environ.get(k)]
    if faltando:
        sys.exit(f"ERRO: faltam os secrets {', '.join(faltando)} no GitHub (Settings > Secrets and variables > Actions).")
    env = {k: os.environ[k].strip().strip('"').strip("'") for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")}
    cid = env["YT_CLIENT_ID"]
    print(f"  diagnóstico: client_id com {len(cid)} caracteres, termina em '.apps.googleusercontent.com': "
          f"{cid.endswith('.apps.googleusercontent.com')}; secret começa com 'GOCSPX-': {env['YT_CLIENT_SECRET'].startswith('GOCSPX-')}; "
          f"refresh token com {len(env['YT_REFRESH_TOKEN'])} caracteres")
    creds = Credentials(None, refresh_token=env["YT_REFRESH_TOKEN"], client_id=cid,
                        client_secret=env["YT_CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token",
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def enviar(yt, video_path, r, quando, agora):
    from googleapiclient.http import MediaFileUpload
    seo = r["seo"]
    status = {"selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}
    if quando > agora + dt.timedelta(minutes=10):
        status["privacyStatus"] = "private"
        status["publishAt"] = quando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        status["privacyStatus"] = "public"
    body = {
        "snippet": {
            "title": seo["titulo"][:100],
            "description": seo["descricao"][:4900],
            "tags": seo.get("tags", [])[:30],
            "categoryId": seo.get("categoria_id", "27"),
            "defaultLanguage": seo.get("idioma", "pt-BR"),
            "defaultAudioLanguage": seo.get("idioma", "pt-BR"),
        },
        "status": status,
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=-1, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"], status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--so-renderizar", action="store_true", help="renderiza sem enviar ao YouTube")
    args = ap.parse_args()

    agora = dt.datetime.now(dt.timezone.utc)
    publicados = carregar_publicados()
    os.makedirs(os.path.join(ROOT, "saida"), exist_ok=True)
    yt = None
    feitos = 0
    for path in sorted(glob.glob(os.path.join(ROOT, "roteiros", "*.json"))):
        with open(path, encoding="utf-8") as fh:
            r = json.load(fh)
        rid = r["id"]
        if rid in publicados:
            continue
        quando = dt.datetime.fromisoformat(r["data_publicacao"])
        if quando - agora > JANELA_FUTURO:
            print(f"- {rid}: agendado para {quando}, ainda fora da janela. Pulando.")
            continue
        if agora - quando > JANELA_PASSADO:
            print(f"- {rid}: data {quando} já passou há muito tempo. Pulando.")
            continue
        out = os.path.join(ROOT, "saida", f"{rid}.mp4")
        dur = render.render(path, out)
        print(f"- {rid}: renderizado ({dur:.1f}s)")
        if args.so_renderizar:
            continue
        yt = yt or youtube_client()
        vid, status = enviar(yt, out, r, quando, agora)
        publicados[rid] = {
            "video_id": vid,
            "url": f"https://youtube.com/shorts/{vid}",
            "titulo": r["seo"]["titulo"],
            "publicacao": status.get("publishAt", agora.strftime("%Y-%m-%dT%H:%M:%SZ")),
        }
        salvar_publicados(publicados)
        feitos += 1
        print(f"  enviado: https://youtube.com/shorts/{vid} ({status['privacyStatus']}"
              f"{', vai ao ar em ' + status['publishAt'] if 'publishAt' in status else ''})")
    print(f"Concluído. {feitos} vídeo(s) enviado(s).")


if __name__ == "__main__":
    main()
