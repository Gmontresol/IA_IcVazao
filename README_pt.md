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

## Simular o pipeline antes de ter eventos reais

O workflow manual **Simular treinamento de vazao** gera eventos sintéticos com semente fixa e uma regra transparente: abaixo da faixa = increase; acima = decrease; dentro = hold. Ele divide as sessões de treino e avaliação para que eventos de uma mesma sessão não apareçam nos dois grupos.

Essa simulação serve para conferir a geração de dados, o treinamento e as métricas sem enviar nada ao ThingsBoard. O modelo resultante apenas aprende a imitar a regra usada para criar os rótulos; não descobre o comportamento de uma fábrica e não deve ser instalado no Rule Engine, ligado ao LCD como recomendação real, ou usado para comandar válvulas/esteiras. Para treinar recomendações reais, será necessário registrar e revisar a ação correta e o resultado do processo.

Para executar: abra Actions, selecione **Simular treinamento de vazao** e clique em **Run workflow**. Baixe o artefato `simulacao-vazao-nao-usar-em-operacao`; os nomes dos arquivos e as métricas identificam claramente que os dados são sintéticos.

## Arquitetura e limites

- ThingsBoard recebe e guarda a telemetria.
- ThingsBoard executa a inferência ao vivo no Rule Engine e envia flowRecommendation por RPC.
- GitHub Actions faz o retreinamento em lote mensal, não decisões em tempo real.
- O script atual só prepara um candidato; ele não controla válvula ou esteira.
- Antes de ativar atuadores, implemente limites, intertravamentos, parada manual e comportamento seguro na perda de comunicação.
