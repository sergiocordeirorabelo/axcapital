# Profit IA: manual completo

O guia rápido está em **COMECE-AQUI.txt**. Este manual explica tudo em detalhe.

## O que é

Um operador de IA que lê o Profit **como um humano**: pela tela, com mouse e
teclado, sem DLL e sem data feed. Ele aplica a sua checklist (MACD, IFR e OBV
subindo no diário, juros caindo ou parados, dólar sem alta forte, S&P como
contexto) e mostra se a compra está liberada ou bloqueada, e por quê.

**Não existe função de enviar ordem.** A IA analisa; quem opera é você.

## Os dois jeitos de usar

| | Conector (sem API) | Modo automático (com API) |
|---|---|---|
| Quem dispara | você, conversando no app Claude | o próprio sistema, sozinho |
| Custo | só a sua assinatura do Claude | chave de API, cobrada à parte |
| Analisar ativos | sim | sim, em lote, a cada 15 min |
| Teste histórico | sim (a IA lê e calcula no chat) | sim (tela Histórico do app) |
| Aviso no Telegram | não | sim (opcional) |

Comece pelo conector. Se as leituras forem boas, vale ligar o automático.

## Instalação

1. Tenha o **app Claude para desktop** instalado e logado.
2. Extraia a pasta onde preferir (ex.: `C:\profit-ia`).
3. Abra o Profit (conta Simulador) com a tela montada e maximizada.
4. Dê dois cliques em **INSTALAR.bat**. Ele:
   - instala o Python, se faltar (se pedir, rode o INSTALAR.bat de novo depois);
   - instala os componentes;
   - liga o conector "profit" no app Claude (mantém seus outros conectores e faz backup);
   - cria o atalho **Profit IA** na Área de Trabalho e abre o app.
5. No app, clique em **Calibrar**.
6. Feche o app Claude por completo e abra de novo.

Se mudar a pasta de lugar, abra o app e clique em **Religar** no cartão "Conector no Claude".

## Calibração inteligente

Ensina ao sistema onde fica cada painel. Há dois jeitos:

- **Pelo app Profit IA (Início > Calibrar):** o app tira um print do Profit e **detecta
  as janelas sozinho**. As janelas acendem ao passar o mouse; é só **clicar** no painel
  pedido no topo. Também dá para arrastar um retângulo (as bordas grudam nas bordas
  detectadas), desfazer com Ctrl+Z, pular com Espaço e refazer qualquer item clicando
  nele na lista ao lado.
- **Pela IA, sem clicar em nada:** no app Claude, peça *"Calibra o Profit sozinho"*. A IA
  detecta as janelas, lê o título de cada uma (IRBR3 1D, DI1FUT, WDOFUT...) e grava a
  calibração.

Para refazer só um painel: Início > "Refazer um painel". Dica: deixe os gráficos do
ativo (diário, semanal e mensal) **vinculados** no Profit.

## Atualizações automáticas

O app verifica sozinho, toda vez que abre, se há versão nova. Quando há, aparece um
aviso no topo com as novidades e o botão **Atualizar agora**: ele baixa, guarda um
backup da versão atual e reinicia o app. **Sua calibração, suas regras, a chave e o
diário nunca são apagados.** Em Configurações > Sobre e atualizações dá para verificar
na hora ou voltar para a versão anterior. Depois de atualizar, feche e abra o app
Claude para o conector também usar a versão nova.

## Usando pelo app Claude (conector)

Exemplos de pedidos:
- "Usa o conector do Profit: lê minhas regras e analisa IRBR3."
- "Passa por PETR4, VALE3 e ITUB4 e me diz qual está alinhado."
- "Volta 80 candles no diário de IRBR3 e me explica onde subiu, onde caiu e por quê."
- "Faz o teste histórico de IRBR3 pela tela e calcula a estatística."
- "Roda o diagnóstico do Profit." (quando algo falhar)

O que a IA consegue fazer: ver a tela inteira ou cada painel, trocar de ativo,
arrastar o gráfico para o passado, clicar, rolar, apertar teclas, digitar, ler as
regras, gravar e consultar o diário e calcular a estatística do teste histórico.

## O app Profit IA

| Tela | O que faz | Precisa de API? |
|---|---|---|
| Início | situação do Profit, da calibração, do conector e da chave; calibrar; pedidos prontos para o app Claude | não |
| Analisar | lista de ativos; "Analisar agora"; "Modo pregão" a cada 5, 10, 15 ou 30 min; resultados coloridos (dois cliques abre o detalhe item por item) | sim |
| Histórico | teste pela tela (IA) ou por planilha CSV (exato); relatórios anteriores | tela: sim · CSV: não |
| Diário | todas as leituras, filtros, detalhe, prints e conferência de sinais | conferência: sim |
| Regras | editor da checklist e limites de juros e dólar | não |
| Configurações | chave de API, modelo, horário do pregão, Telegram, teclas bloqueadas | não |

Embaixo fica o painel de atividade, com o andamento de cada tarefa e o botão
**Parar**. Enquanto o modo automático roda, o mouse é dele.

## Teste histórico: o que o relatório mostra

- **Sinal x qualquer dia:** quanto o ativo andou 1, 3, 5 e 10 pregões depois de um
  sinal de compra, comparado com um dia qualquer. O sinal só vale se for claramente melhor.
- **Juros x ação no mesmo dia:** testa o ciclo "juros cai, ação sobe": quanto a ação
  andou nos dias de juros caindo, parado e subindo.
- Com menos de ~30 sinais, o resultado ainda pode ser sorte. Custos não estão descontados.

Pela tela, os valores são lidos por imagem e são **aproximados**. Pelo CSV (opção 4),
o cálculo é exato: o arquivo precisa das colunas "Data" e "Fechamento" (e "Volume" no
do ativo), com `;` ou `,` e vírgula decimal.

## As regras (regras.md)

A checklist fica em `regras.md`, em português. Itens ainda **provisórios**, que você
precisa definir:
- dólar "subindo muito": deixei acima de +0,50% no dia;
- S&P: só informa, não bloqueia;
- venda: espelho da compra.

Juros "parado" = variação do dia entre −0,20% e +0,20%. Os limites de juros e dólar
são ajustados na tela **Regras** do app.

## config.json (ajustes avançados; a tela Configurações cobre o principal)

| Campo | Para que serve |
|---|---|
| `lista_ativos` | ativos do modo automático |
| `modelo` | modelo da IA no modo automático |
| `horario_inicio` / `horario_fim` | janela do modo a cada 15 min (horário do computador) |
| `espera_apos_trocar` | segundos de espera após trocar o ativo |
| `px_por_candle` / `candles_por_janela` | quanto arrastar o gráfico no histórico |
| `limite_juros_parado` / `limite_dolar_sobe` | limites da checklist |
| `teclas_bloqueadas` | atalhos que a IA nunca pode apertar (ex.: atalhos de boleta) |
| `telegram_token` / `telegram_chat_id` | aviso no Telegram (modo automático) |

## O diário

Tudo fica em `diario`: as leituras (`leituras.jsonl`), os prints (`capturas`), os
relatórios dos testes e das conferências. É a memória do sistema: com o tempo, mostra
se a leitura da IA acerta.

## Problemas comuns

- **Conector não aparece no app Claude:** no app Profit IA, clique em **Religar** e feche o app Claude por
  completo (inclusive o ícone perto do relógio) antes de abrir de novo.
- **"Janela do Profit não encontrada":** o Profit precisa estar aberto e não minimizado.
- **Recortes errados:** refaça a calibração com o Profit maximizado (ou use "Refazer um painel").
- **Troca de ativo não funciona:** na calibração, marque o campo "Ticker" da barra de
  ferramentas, ou aumente `espera_apos_trocar`.
- **Escala do Windows (125%, 150%):** já é tratada; se os recortes saírem deslocados,
  refaça a calibração.
