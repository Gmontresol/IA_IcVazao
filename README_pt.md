# Treinamento de recomendações de válvula

O projeto separa a simulação do treinamento operacional. O workflow mensal consulta o ThingsBoard, aceita somente eventos marcados como reais e revisados, treina uma árvore de decisão e salva um candidato para recomendar passos discretos de válvula: fechar/abrir 1°, 2° ou 5°, ou manter. A recomendação é retornada como sugestão e nunca aplicada automaticamente.

## Campos necessários para treinamento real

Cada evento deve ser enviado em uma única mensagem MQTT/telemetria, com timestamp compartilhado:

| Campo | Significado |
| --- | --- |
| `session_id` | Identificador do ciclo ou lote observado. |
| `event` | `regime_change` quando a vazão entra em um novo estado estável. |
| `data_source` | Literal `real`; linhas sintéticas são excluídas pelo script. |
| `label_reviewed` | `true` somente depois de uma pessoa revisar a ação e o resultado. |
| `flow_mean_lpm`, `flow_std_lpm` | Média e variação medidas antes do ajuste. |
| `target_flow_lpm` | Vazão desejada nesse processo. |
| `valve_angle_deg` | Ângulo atual da válvula antes do ajuste, de 0° a 90°. |
| `duration_prev_s` | Tempo que o estado observado durou. |
| `correct_delta_deg` | Ajuste revisado: `-5`, `-2`, `-1`, `0`, `1`, `2` ou `5`. Negativo fecha; positivo abre. |
| `outcome_flow_lpm` | Vazão estável medida depois do ajuste. Serve para revisar o rótulo, não entra como entrada do modelo. |

Não crie `correct_delta_deg` só comparando vazão e alvo se a ideia é que o modelo aprenda com resultados reais: isso apenas repetiria uma regra escolhida. Registre o passo realmente aprovado e marque `label_reviewed=true` depois de observar a resposta. Se o sistema ainda não mede ângulo, posição ou ação aplicada, o treinamento de graus precisa esperar essa instrumentação.

O treinamento real filtra `data_source=real` e `label_reviewed=true`, separa sessões inteiras entre treino e validação, exige pelo menos 140 eventos, 10 exemplos por passo e 4 sessões. O candidato só é produzido se a balanced accuracy em sessões não usadas no treino atingir 0,70. Se não houver dados suficientes ou a validação falhar, o workflow termina com aviso e sem modelo. Entradas fora da faixa vista no treinamento recebem `abstain` (sem recomendação).

## Colocar no GitHub pelo navegador

1. Baixe e extraia GitHub_Treinamento_Vazao.zip.
2. Crie um repositório privado no GitHub, por exemplo vazao-treinamento.
3. Envie os arquivos mantendo a pasta .github/workflows/retrain-model.yml. Os arquivos principais são retrain_model.py, requirements.txt e README_pt.md.
4. No repositório, abra Settings > Secrets and variables > Actions > New repository secret.
5. Crie TB_URL com valor https://thingsboard.cloud e TB_DEVICE_ID com o UUID do dispositivo.
6. Use uma autenticação:
   - Preferida: TB_API_KEY, uma chave de API com permissão mínima de leitura.
   - Alternativa: TB_USERNAME e TB_PASSWORD, credenciais de uma conta ThingsBoard com acesso ao dispositivo.
7. Abra Actions, escolha Retreinar modelo de vazao e clique Run workflow para iniciar manualmente. Depois, ele roda todo dia 1 do mês às 09:00 no horário de Brasília.

O código prioriza TB_API_KEY quando preenchida. O token MQTT do dispositivo não serve para consultar o histórico pela API REST. Nunca escreva credenciais no código ou em logs. GitHub Actions permite guardar credenciais como secrets; limite as permissões da chave.

## Baixar e revisar o candidato real

Quando a execução concluir, baixe o artefato modelo-vazao-candidato e examine metrics.json. Confira a matriz de confusão, o erro angular e o número de exemplos por passo. O script JavaScript candidato não é instalado automaticamente no ThingsBoard. Revise-o e valide-o antes de qualquer uso.

O job de treinamento real produz artefato somente se os limites de volume e qualidade forem alcançados. A validação por sessões evita que eventos do mesmo ciclo apareçam ao mesmo tempo no treino e na avaliação.

## Simulação física de recomendações de ângulo

O workflow manual **Simular recomendacoes de valvula** gera 7.200 eventos sintéticos em sessões independentes. O simulador parametriza uma curva de válvula rotativa, pressão, capacidade, atraso de resposta de primeira ordem e ruído de medição. Para cada evento, compara passos candidatos de −5°, −2°, −1°, 0°, +1°, +2° e +5° e escolhe o que reduz melhor o erro de vazão dentro do horizonte simulado, respeitando limites de 0° a 90°.

Os parâmetros e rótulos são explícitos e reprodutíveis por semente fixa; nenhum LLM inventa os dados. As sessões ficam separadas entre treino e validação. O artefato inclui CSV, modelo candidato e métricas, todos identificados como sintéticos. A validação mede apenas a capacidade de reproduzir esse simulador, não a precisão no equipamento real.

A simulação tem um perfil de bancada e outro cenário industrial hipotético de 1.000 a 5.000 L/h. O perfil industrial serve para estudar escalas, mas não amplia a faixa do sensor. O YF-S201 é especificado em torno de 1–30 L/min; portanto, ele não cobre o extremo de 5.000 L/h (83,3 L/min). O tipo de válvula, curva Cv, pressão e tempo de resposta precisam ser medidos e ajustados antes de interpretar ângulos como recomendações reais.

Para executar: abra Actions, selecione **Simular recomendacoes de valvula** e clique em **Run workflow**. Baixe o artefato `simulacao-valvula-nao-real`. Não envie seu CSV ao ThingsBoard nem instale o JavaScript de simulação no Rule Engine. Quando houver montagem real, colete ângulo, pressão, vazão e resposta após cada ajuste; esses dados calibrarão o modelo.

## Como as simulações se relacionam com dados reais

O workflow de simulação gera exemplos plausíveis por um modelo matemático explícito e treina um candidato separado. Ele serve para exercitar a geração de dados, a estrutura das recomendações e o relatório de métricas. O treinamento real não mistura nem usa os rótulos simulados; aprende somente quando os eventos reais revisados descritos acima forem registrados.

## Arquitetura e limites

- ThingsBoard recebe e guarda a telemetria.
- ThingsBoard pode executar inferência no Rule Engine e enviar uma sugestão ao LCD depois da validação e integração.
- GitHub Actions faz o retreinamento em lote mensal, não decisões em tempo real.
- O script produz apenas um candidato e nunca controla válvula ou esteira.
- Antes de ativar atuadores, implemente limites, intertravamentos, parada manual e comportamento seguro na perda de comunicação.
