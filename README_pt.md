# Treinamento periódico do modelo de vazão

Este projeto agenda treinamento mensal no GitHub Actions. O Python consulta a telemetria histórica do ThingsBoard Cloud, treina uma árvore de decisão e salva um script candidato e métricas como artefato. Não há upload manual de CSV por leitura.

## Dados necessários no ThingsBoard

Cada evento de treinamento deve ser enviado em uma única mensagem, com timestamp compartilhado:

- session_id: identificador do ciclo.
- event: regime_change.
- flow_mean_lpm, flow_std_lpm.
- target_min_lpm, target_max_lpm.
- duration_prev_s.
- correct_action: increase, decrease ou hold, revisado conforme o processo/resultado.

O firmware atual ainda não envia event, session_id, duration_prev_s ou correct_action. Enquanto esses campos ou a quantidade mínima de exemplos estiverem faltando, o GitHub Actions termina como sucesso com o aviso “Treinamento pulado” e não gera um modelo. Isso é um resultado esperado: significa que a coleta pode continuar, mas ainda não existe base rotulada para aprender. Não copie automaticamente a recomendação antiga para correct_action; ela precisa representar a ação correta ou ser validada pelo resultado.

Para a futura automação, registre também o comando aplicado e o resultado (por exemplo, volume final, erro de enchimento, abertura da válvula e velocidade da esteira). O modelo atual não usa esses campos ainda.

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

## Baixar e usar o resultado

Quando a execução concluir, baixe o artefato modelo-vazao-candidato e examine metrics.json. Confira a matriz de confusão e o número de exemplos em cada classe. O script JavaScript candidato não é instalado automaticamente no ThingsBoard: revise as métricas e então atualize o nó Script Transformation do Rule Engine.

O job exige no mínimo 60 exemplos rotulados, 10 por ação e 4 sessões diferentes. São limites iniciais conservadores, configurados no workflow. O script usa uma divisão por sessões para avaliar dados de ciclos diferentes. O artefato só é publicado quando um candidato de modelo foi realmente treinado.

## Simulação física de recomendações de ângulo

O workflow manual **Simular recomendacoes de valvula** gera 7.200 eventos sintéticos em sessões independentes. O simulador parametriza uma curva de válvula rotativa, pressão, capacidade, atraso de resposta de primeira ordem e ruído de medição. Para cada evento, compara passos candidatos de −5°, −2°, −1°, 0°, +1°, +2° e +5° e escolhe o que reduz melhor o erro de vazão dentro do horizonte simulado, respeitando limites de 0° a 90°.

Os parâmetros e rótulos são explícitos e reprodutíveis por semente fixa; nenhum LLM inventa os dados. As sessões ficam separadas entre treino e validação. O artefato inclui CSV, modelo candidato e métricas, todos identificados como sintéticos. A validação mede apenas a capacidade de reproduzir esse simulador, não a precisão no equipamento real.

A simulação tem um perfil de bancada e outro cenário industrial hipotético de 1.000 a 5.000 L/h. O perfil industrial serve para estudar escalas, mas não amplia a faixa do sensor. O YF-S201 é especificado em torno de 1–30 L/min; portanto, ele não cobre o extremo de 5.000 L/h (83,3 L/min). O tipo de válvula, curva Cv, pressão e tempo de resposta precisam ser medidos e ajustados antes de interpretar ângulos como recomendações reais.

Para executar: abra Actions, selecione **Simular recomendacoes de valvula** e clique em **Run workflow**. Baixe o artefato `simulacao-valvula-nao-real`. Não envie seu CSV ao ThingsBoard nem instale o JavaScript de simulação no Rule Engine. Quando houver montagem real, colete ângulo, pressão, vazão e resposta após cada ajuste; esses dados calibrarão o modelo.

## Arquitetura e limites

- ThingsBoard recebe e guarda a telemetria.
- ThingsBoard executa a inferência ao vivo no Rule Engine e envia flowRecommendation por RPC.
- GitHub Actions faz o retreinamento em lote mensal, não decisões em tempo real.
- O script atual só prepara um candidato; ele não controla válvula ou esteira.
- Antes de ativar atuadores, implemente limites, intertravamentos, parada manual e comportamento seguro na perda de comunicação.
