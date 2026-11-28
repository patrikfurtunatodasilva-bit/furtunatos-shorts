# Guia de roteiros — Furtunatos Shorts

Guia para quem escreve o roteiro do dia (a tarefa agendada do Claude). Cada roteiro é um arquivo
`roteiros/AAAA-MM-DD-slug.json`. Quando ele entra na branch `main`, o GitHub Actions renderiza o vídeo e o envia ao YouTube
agendado para `data_publicacao`.

## Canal
- **Furtunatos** (@furtunatos), sobre dados e BI: Excel, Power BI, DAX, Power Query, SQL básico, IA aplicada a dados e boas práticas de dashboard.
- Público: brasileiros iniciantes e intermediários que trabalham com planilhas e relatórios.
- Sem rosto e sem voz. Tudo é texto animado na tela, então **frases curtas e diretas**.
- Tom: prático e confiante, sem enrolação. Português do Brasil. Excel em português (PROCX, SOMASES, `;` como separador).

## Regras editoriais
1. **Uma ideia por vídeo**, útil de verdade: alguém precisa conseguir aplicar depois de assistir.
2. **Gancho nos primeiros 3 segundos** (cena `hook`): uma provocação, um erro comum ou uma promessa concreta.
3. **Precisão é obrigatória.** Confira nomes de funções em português, a sintaxe e a disponibilidade por versão. Na dúvida, escolha outro tema.
4. **Variar o formato** (veja abaixo). Não use o mesmo formato dois dias seguidos nem repita um tema dos últimos 60 roteiros.
5. Duração total entre **25 e 40 s**. Cada cena precisa ter tempo de leitura: cerca de 0,35 s por palavra, mais as animações.
6. Fechar sempre com a cena `cta`, variando o texto.
7. Rotação de temas por semana: 3x Excel, 2x Power BI/DAX, 1x dashboard/visualização, 1x IA ou carreira em dados.

## Formatos (campo `formato`)
| formato | estrutura sugerida |
|---|---|
| `erro-comum` | hook (erro) → lista ✗ → formula/tabela (jeito certo) → lista ✓ → cta |
| `atalho` | hook → lista ✓ com 3 atalhos ou passos → cta |
| `formula-explicada` | hook → formula com `explica` → tabela demonstrando → cta |
| `antes-depois` | hook → grafico (ruim, sem destaque) → grafico (com `destaque`) → lista de lições → cta |
| `mito-verdade` | hook → lista com itens ✗ e ✓ misturados → cta |
| `numero-curioso` | hook → grafico → lista com a lição → cta |

## Esquema do JSON
```json
{
  "id": "AAAA-MM-DD-slug",                     // igual ao nome do arquivo
  "data_publicacao": "AAAA-MM-DDT20:00:00-03:00",
  "tema": "frase curta",
  "formato": "erro-comum",
  "tag": "Excel",                              // aparece no canto: Excel, Power BI, DAX, Dados, IA...
  "cenas": [ ... ],
  "seo": {
    "titulo": "até 70 caracteres, palavra-chave no início, termina com #shorts",
    "descricao": "2-3 frases com palavras-chave + fórmula/código do vídeo + CTA + 5-8 hashtags",
    "tags": ["10 a 15 tags, da mais específica para a mais ampla", "inclua 'furtunatos'"],
    "categoria_id": "27",
    "idioma": "pt-BR"
  }
}
```
Em qualquer texto, `*palavra*` vira destaque (lima). Em `hook`, `lista.titulo` e `cta.texto`, o destaque é uma caixa lima.

### Tipos de cena
- `hook`: `texto` (até ~8 palavras), `tag` (opcional, linha pequena acima), `sub` (opcional), `tamanho` (padrão 108; use 92 para textos longos), `dur` 3–3,5.
- `lista`: `titulo`, `itens` [{`texto`, `ok`: true/false}] (máx. 4 itens, até ~7 palavras cada), `intervalo` (padrão 0,5), `dur` 4,5–6.
- `formula`: `titulo`, `formula` (texto exato), `explica` [["trecho", "explicação curta"], ...] (máx. 4), `legenda` (opcional), `tamanho` (padrão 46; use 40 para fórmulas longas), `dur` 6–8.
- `tabela`: `titulo`, `colunas` (máx. 3), `larguras`, `linhas` (máx. 6, textos curtos), `busca` {`coluna`, `linha`, `retorno`, `valor`, `resultado`} (opcional, anima uma busca), `rotulo_busca`, `legenda`, `dur` 5,5–7.
- `grafico`: `titulo`, `barras` [{`rotulo`, `valor`}] (máx. 5), `prefixo`, `sufixo`, `decimais`, `destaque` (índice; se omitido, todas em lima), `legenda`, `dur` 5–6.
- `cta`: `texto`, `sub`, `dur` 3,5.

## Checklist antes de dar push
- [ ] `python3 engine/render.py roteiros/<arquivo>.json saida/teste.mp4 saida/preview` rodou sem erro
- [ ] Olhei os PNGs em `saida/preview/`: nenhum texto cortado ou sobreposto, nada abaixo de y≈1500 (área coberta pela interface do Shorts)
- [ ] Fórmulas e fatos conferidos
- [ ] `data_publicacao` é hoje às 20:00 -03:00 e o `id` bate com o nome do arquivo
- [ ] Commit só do JSON (vídeos não vão para o git)
