# Furtunatos Shorts

Shorts automáticos para o canal **@furtunatos**: todo dia um vídeo novo vai ao ar às 20h (horário de Brasília).

## Como funciona
1. **Claude (tarefa agendada diária, à tarde)** escreve o roteiro do dia seguindo o `GUIA_ROTEIRO.md`, testa a renderização e faz o commit de `roteiros/AAAA-MM-DD-slug.json`.
2. **GitHub Actions** (`.github/workflows/publicar.yml`) roda a cada push em `roteiros/` (e também às 17:40 como garantia). Ele renderiza o vídeo e o envia ao YouTube como privado, com publicação agendada para as 20h.
3. O vídeo enviado fica registrado em `publicados.json`. O MP4 fica disponível por 7 dias em *Actions → execução → Artifacts*.

Para **cancelar um vídeo** antes das 20h, apague-o no YouTube Studio. Para pular um dia, apague o JSON do roteiro antes de ele ser enviado.

## Estrutura
- `engine/render.py`: roteiro JSON → MP4 1080x1920 (Pillow + ffmpeg)
- `engine/music.py`: trilha lo-fi original gerada por síntese (sem direitos autorais)
- `scripts/publicar.py`: renderiza os pendentes e envia via YouTube Data API
- `roteiros/`: um JSON por vídeo
- `fonts/`: Inter (SIL OFL 1.1) e DejaVu Sans Mono (licença livre). Veja `fonts/LICENSES.txt`.

## Testar localmente
```bash
pip install -r requirements.txt   # e ter o ffmpeg instalado
python3 engine/render.py roteiros/2026-11-28-procx.json saida/teste.mp4 saida/preview
```

## Secrets necessários (Settings → Secrets and variables → Actions)
- `YT_CLIENT_ID`
- `YT_CLIENT_SECRET`
- `YT_REFRESH_TOKEN`
