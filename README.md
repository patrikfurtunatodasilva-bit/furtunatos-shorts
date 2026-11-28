# Furtunatos Shorts (e vídeos longos)

Vídeos automáticos para o canal **@furtunatos**:
- **Shorts**: todo dia um vídeo novo vai ao ar às 20h (horário de Brasília). Detalhes abaixo.
- **Vídeos longos** (até 10 min, 16:9, narração com voz neural): um por semana, domingo às 11h. Veja a seção *Vídeos longos*.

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

## Vídeos longos
1. **Claude (tarefa agendada semanal, sábado à tarde)** escreve o roteiro seguindo o `GUIA_LONGOS.md`, valida com
   `scripts/validar_longo.py`, confere as prévias e faz o commit de `longos/AAAA-MM-DD-slug.json`.
2. **GitHub Actions** (`.github/workflows/publicar-longos.yml`) roda a cada push em `longos/`: gera a narração
   (Microsoft Edge TTS, voz `pt-BR-AntonioNeural`), renderiza o MP4 1920x1080 com trilha, cria a thumbnail e envia ao
   YouTube como privado, agendado para domingo às 11h, com os capítulos (timestamps reais) na descrição.
3. O envio fica registrado em `publicados_longos.json`. MP4, thumbnail e capítulos ficam 7 dias em *Actions → Artifacts*.

Arquivos: `engine/render_longo.py` (motor 16:9), `engine/voz.py` (narração), `scripts/publicar_longo.py`,
`scripts/validar_longo.py`, `exemplos/` (roteiros de teste).

**Testar um roteiro com a voz real sem publicar:** *Actions → Publicar vídeos longos → Run workflow* e preencha o campo
`teste` com o caminho do JSON (ex.: `exemplos/2026-11-29-star-schema-power-bi.json`). O vídeo sai em *Artifacts*.

**Prévia rápida local (sem voz, só imagens):**
```bash
python3 engine/render_longo.py longos/arquivo.json saida/x.mp4 saida/prev --sem-voz --so-preview
```

**Thumbnail personalizada:** o YouTube só aceita se o canal estiver verificado por telefone
(youtube.com/verify). Sem isso, o vídeo sobe normalmente com a thumbnail automática.
