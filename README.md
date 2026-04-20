# Profit Assist

Claude analisa o Profit Chart Pro via screenshot. Você aperta uma hotkey, ele lê
o gráfico visível na tela, compara com a estratégia que você escreveu em
`strategy.md` e responde se o setup está presente.

Sem DLL, sem RTD, sem NTSL. Só screenshot + API da Anthropic.

## Setup (Windows)

1. Instale Python 3.10+ (https://www.python.org/downloads/).
2. Clone ou baixe este repo e abra um terminal na pasta.
3. Crie um ambiente virtual e instale dependências:
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Copie `.env.example` para `.env` e cole sua API key da Anthropic
   (pega em https://console.anthropic.com/).
5. Edite `strategy.md` com sua estratégia em detalhes.

## Uso

```powershell
python profit_assist.py
```

Deixe rodando. Com o Profit visível na tela, aperte **Ctrl+Shift+A**. A resposta
aparece no console e numa notificação do Windows.

## Custos estimados

- Sonnet 4.6 com uma screenshot ~1568px: ~$0,02-0,05 por análise.
- Com prompt caching (automático), a estratégia vira ~$0,002 nas chamadas
  seguintes dentro de 5 min.
- 100 análises/dia ≈ $2-5/dia.

Pra reduzir mais, troque `CLAUDE_MODEL` no `.env` para `claude-haiku-4-5-20251001`
(mais barato, resposta mais rápida, qualidade um pouco menor pra visão).

## Customização

- **Outra hotkey**: mude `HOTKEY` no `.env` (ex: `ctrl+shift+q`).
- **Capturar só a janela do Profit** (não a tela toda): editar `capture_screen()`
  em `profit_assist.py` pra usar `pygetwindow` e recortar só o bbox do Profit.
- **Alertas no Telegram** em vez de notificação Windows: trocar `notify()` por
  um `requests.post` na API do bot.

## Aviso

Isso é uma ferramenta de apoio à decisão. Nenhum sinal do Claude é garantia.
Decisões de trade são suas.
