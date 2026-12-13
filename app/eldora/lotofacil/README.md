# Eldora Loteria - base cientifica experimental

Requer Python 3.11 ou superior. O pacote usa somente a biblioteca padrao.

## Comandos

Na raiz do repositorio:

```powershell
python -m app.eldora.lotofacil --mode health
python -m app.eldora.lotofacil --mode capabilities --output reports/capabilities.json
python -m app.eldora.lotofacil --mode odds --game LOTOFACIL
python -m app.eldora.lotofacil --mode certify --output reports/technical-certificate.json
python -m app.eldora.lotofacil --mode hypotheses --game LOTOFACIL --dataset data/lotofacil.json --simulations 100 --seed 20261213 --ledger reports/experiments.jsonl --output reports/lotofacil-null-battery.json
python -m app.eldora.lotofacil --mode describe --game LOTOFACIL --dataset data/lotofacil.json --output reports/lotofacil-descriptive.json
python -m app.eldora.lotofacil --mode compare --game LOTOFACIL --dataset data/lotofacil.json --initial-train-size 2500 --baseline-replicates 1000 --seed 20261212 --ledger reports/experiments.jsonl --output reports/lotofacil-exploratory.json
python -m app.eldora.lotofacil --mode quantum
```

O arquivo deve ser JSON/CSV local, conter concurso, data e dezenas em campos nomeados e estar em ordem cronologica crescente. O leitor nao baixa dados da internet; `source-url`, se informado, e apenas metadado de proveniencia.

## Capacidades executaveis

- Validacao fail-closed de jogos, resultados, ordem temporal, IDs e lacunas; hash SHA-256 e manifesto do dataset.
- Frequencias, atrasos, pares, paridade, soma, sequencias, entropia, transicoes e janelas.
- Entropia de permutacao, aproximada e amostral em serie univariada, com regra de empate, dimensao, tolerancia, distancia e casos indefinidos registrados.
- Informacao mutua, informacao conjunta e transferencia de informacao com estimador plug-in, lag e limitacoes explicitas de amostra.
- Detector exploratorio de um ponto de mudanca na media por permutacao do maior contraste, com controle da busca do ponto de corte, semente e orcamento.
- Teste de entropia de permutacao observado contra sequencias completas simuladas pelas regras uniformes dos jogos.
- Seis baselines: uniforme, frequencia historica, recencia exponencial, coocorrencia gulosa, frequencia suavizada Beta-Binomial e transicao Markov de presenca de primeira ordem.
- Atualizacao incremental do posterior Beta-Binomial, com verificacao contra o resultado em lote.
- Odds exatas por distribuicao hipergeometrica para apostas simples e selecoes com dezenas adicionais; combinacoes observadas de pares a senas; bateria Monte Carlo com correcao BH.
- Walk-forward cronologico com informacao passada, baseline uniforme nos mesmos concursos, histograma de acertos e testes exploratorios.
- Resumo por janelas de desempenho, estabilidade e degradacao no walk-forward, sem escolha automatica de campeao.
- Protocolo congelado por hash, relatorio JSON atomico, ledger JSONL com hash encadeado e persistencia SQLite local por SHA-256.
- Leaderboard exploratorio com regra de ordenacao explicita, correcao BH no conjunto corrente e nenhum modelo promovido automaticamente.
- Certificador tecnico repetivel com hashes do codigo e vinculo entre requisitos e testes. Certifica somente contratos de software em fixtures sinteticas.

## Estado e limites

O catalogo tem 474 requisitos. Nesta versao, 124 tem caminho de codigo, 120 estao ligados a testes sinteticos, 9 sao parciais e 341 nao foram implementados nesta fundacao. Nenhum requisito esta cientificamente validado ou pronto para producao. Todos os estados `certified` cientifico/producao permanecem falsos.

Os modelos Bayesiano e Markov sao baselines exploratorios marginais; nao provam previsibilidade. Nao ha ingestao oficial automatica, API, scheduler, workers, agentes autonomos, Champion/Challenger, modelo HMM/regime confirmatorio, ledger WORM assinado, interface cloud ou backend quantico. Metodos dos dossies sem formula e contrato completos falham fechados.

Resultados nao significativos nao provam inexistencia de padrao. O holdout R4 foi reutilizado para ranking e nao pode ser usado como confirmacao independente. Antes de qualquer conclusao confirmatoria, validar datasets oficiais e hashes, congelar hipotese/protocolo, reservar dados intocados, contar todas as tentativas e obter replicacao independente.

