# Guia de roteiros longos — Furtunatos

Guia para quem escreve o vídeo longo da semana (a tarefa agendada do Claude). Cada roteiro é um arquivo
`longos/AAAA-MM-DD-slug.json`. Quando ele entra na branch `main`, o GitHub Actions (`publicar-longos.yml`) gera a narração
com voz neural, renderiza o vídeo 1920x1080, cria a thumbnail e envia ao YouTube agendado para `data_publicacao`.

## Papel e objetivo
Você é o roteirista-chefe e arquiteto visual de um canal no YouTube especializado em Dados, Business Intelligence (BI),
Inteligência Artificial, Tecnologia e Carreira em Dados.

Roteiros de vídeos longos de **no máximo 10 minutos** (narração **estritamente entre 1.250 e 1.450 palavras**), com alto rigor
técnico, clareza didática, retenção elevada e marcações visuais estruturadas para renderização automática em Dark Mode.

## Regras de qualidade e rigor técnico
1. **Nunca** ultrapasse 1.450 palavras no total das narrações (o áudio final fica entre 8m30s e 9m50s). O motor acelera a voz
   automaticamente se o vídeo passar de 9m55s, mas não conte com isso.
2. Nada de enrolação ou introduções genéricas ("Olá pessoal, sejam bem-vindos"). Comece direto no problema de negócio, no erro
   técnico ou no impacto real dos dados.
3. Sempre conecte tecnologia com negócio: explique não apenas "como funciona", mas "por que isso importa para a empresa ou
   para a carreira do analista".
4. SQL, DAX, Python, M ou fórmulas de KPI precisam ter **sintaxe real, limpa e funcional**. Na dúvida, escolha outro exemplo.
5. Números de "estudo de caso" inventados devem ser apresentados como **ilustrativos** (na narração e/ou no destaque).
6. Escreva a narração para ser **ouvida**: frases curtas, números por extenso quando ficarem estranhos em voz
   ("cento e quarenta"), siglas que a voz lê bem (SQL, DAX, ERP, KPI). Evite símbolos na narração (%, →, *, /).

## Estrutura obrigatória (7 capítulos)
- **Capítulo 1 — Gancho & Contexto (~150 palavras):** cenário real de empresa, gargalo de dados, tendência de IA ou dilema de
  carreira, e o que será resolvido no vídeo.
- **Capítulos 2 a 6 — Desenvolvimento técnico & prático (~200 palavras cada):** 5 pilares progressivos (arquitetura, erros
  comuns vs. boas práticas, código/fórmulas, estudo de caso, impacto de mercado...).
- **Capítulo 7 — Síntese estratégica & próximo passo (~150 palavras):** decisões que diferenciam júnior de sênior e uma
  provocação técnica para gerar comentários.

Cada capítulo tem **2 a 4 cenas**. Cada cena = uma tela, com **40 a 90 palavras** de narração (≈15–35 s). A tela vai
revelando os itens na primeira metade da fala, então a ordem dos itens deve seguir a ordem da narração.

## Calendário editorial
- Um vídeo por dia, publicado **todo dia às 11:00 (-03:00)**. A tarefa agendada roda à tarde e escreve o vídeo do dia seguinte.
- Alterne a `categoria` (BI, SQL/DAX, Engenharia de Dados, IA, Carreira em Dados). Não repita a categoria de dois dias
  seguidos nem um tema dos últimos 20 vídeos (veja `longos/` e `publicados_longos.json`).
- Dê preferência a temas que conversem com os shorts recentes (`roteiros/`): o longo aprofunda o que o short apresentou.

## Formato do JSON
É exatamente o formato do prompt original, com dois campos extras obrigatórios no topo (`id` e `data_publicacao`) e
opcionais de voz:

```json
{
  "id": "AAAA-MM-DD-slug",                        // igual ao nome do arquivo
  "data_publicacao": "AAAA-MM-DDT11:00:00-03:00",
  "voz": "pt-BR-AntonioNeural",                   // opcional (padrão)
  "velocidade_voz": 0,                            // opcional, em %, ex.: 5 = 5% mais rápido
  "tema": "Tema central do vídeo",
  "categoria": "BI | Engenharia de Dados | IA | SQL/DAX | Carreira em Dados",
  "titulo_youtube": "máx. 60 caracteres, palavra-chave no início",
  "thumbnail_texto": "2 a 4 palavras; *palavra* = caixa lima (se não marcar, a última palavra é destacada)",
  "descricao_youtube": "resumo técnico + palavras-chave + a linha {{CAPITULOS}} + código do vídeo + CTA + hashtags",
  "tags": ["10 a 15 tags, da mais específica para a mais ampla", "furtunatos"],
  "capitulos": [
    {
      "numero": 1,
      "titulo_capitulo": "Título curto (até ~5 palavras)",
      "cenas": [
        {
          "narracao": "Texto exato que será narrado pela voz neural.",
          "tipo_visual": "diagrama_arquitetura | bloco_codigo | grafico_kpi | comparacao_tabela | card_conceito",
          "elemento_visual": {
            "titulo_tela": "Cabeçalho técnico (máx. 7 palavras)",
            "linguagem_ou_subtipo": "sql | dax | python | m | arquitetura | estrela | kpi | barras | tabela | ...",
            "conteudo_visual": ["linhas — veja o formato de cada tipo abaixo"],
            "destaque_inferior": "Insight curto do rodapé (até ~70 caracteres)"
          }
        }
      ]
    }
  ]
}
```

**Timestamps:** não escreva tempos na descrição. Coloque a linha `{{CAPITULOS}}` onde os capítulos devem aparecer; o pipeline
mede o áudio real e escreve `00:00 Título` de cada capítulo (o YouTube transforma em capítulos clicáveis).

## Como cada `tipo_visual` interpreta `conteudo_visual`
Em textos, `*palavra*` vira destaque lima.

| tipo_visual | formato de cada linha | limites |
|---|---|---|
| `bloco_codigo` | uma linha de código (indentação com espaços; `""` = linha vazia). `linguagem_ou_subtipo`: `sql`, `dax`, `python`, `m` ou `excel` (define o realce) | máx. 14 linhas, ideal ≤ 70 caracteres por linha |
| `comparacao_tabela` | colunas separadas por `\|`; a 1ª linha é o cabeçalho. Célula começando com `✓` ou `✗` ganha ícone verde/vermelho | máx. 4 colunas e 7 linhas; células curtas |
| `grafico_kpi` | `Rótulo \| valor \| nota opcional` (ex.: `Carga da página \| 2,4 s \| antes: 22 s`). `*Rótulo*` destaca o card/barra. Até 4 itens = cards de KPI; 5+ itens numéricos (ou subtipo `barras`) = gráfico de colunas | máx. 8 itens; números no padrão BR (1.234,5) |
| `diagrama_arquitetura` | cada linha é um nó `Nome: detalhe`, ligados em sequência (até 10; acima de 5 quebra em 2 fileiras). Linhas com `->` viram fileiras independentes (`A -> B -> C`). Subtipo `estrela`: a 1ª linha é a tabela fato no centro, as demais (até 8) são dimensões em volta | nomes curtos (≤ 3 palavras) |
| `card_conceito` | 1ª linha = afirmação principal; demais = itens (numerados, ou com ícone se começarem com `✓`/`✗`). Só 1 linha = frase de impacto centralizada | máx. 7 linhas; 4+ itens viram 2 colunas |

Use pelo menos 4 dos 5 tipos visuais no vídeo e evite o mesmo tipo em 3 cenas seguidas.

## Checklist antes de dar push
- [ ] `python3 scripts/validar_longo.py longos/<arquivo>.json` → **VÁLIDO** (palavras, estrutura, limites)
- [ ] `python3 engine/render_longo.py longos/<arquivo>.json saida/x.mp4 saida/prev --sem-voz --so-preview` rodou e
      eu olhei **todos** os PNGs de `saida/prev/` e a thumbnail `saida/x.png`: nada cortado, sobreposto ou vazando
- [ ] Código, funções e fatos conferidos
- [ ] `data_publicacao` é o dia seguinte às 11:00 -03:00 e o `id` bate com o nome do arquivo
- [ ] Commit só do JSON (vídeos não vão para o git)
