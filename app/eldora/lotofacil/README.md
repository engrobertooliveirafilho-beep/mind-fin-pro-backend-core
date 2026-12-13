# Eldora Loteria - laborat�rio cient�fico experimental

Pacote local, reproduz�vel e sem depend�ncias externas para Lotof�cil e Mega-Sena. Ele valida arquivos hist�ricos, descreve os dados, compara baselines em ordem temporal, registra protocolos e oferece diversifica��o combinat�ria de bilhetes candidatos.

**O pacote n�o prev� resultados, n�o comprova vantagem e n�o permite apostas automatizadas.** O estado padr�o � explorat�rio. Powerball permanece bloqueada sem regras e dataset certificados. A camada qu�ntica � somente um ponto de extens�o desabilitado: n�o h� simulador nem QPU conectados.

Estado da verifica��o desta revis�o: [certifica��o t�cnica](CERTIFICACAO_TECNICA_001.md) e [evid�ncia estruturada](certification_evidence.json).

## Executar

Requer Python 3.11 ou superior. O pacote usa somente a biblioteca padr�o.

Na raiz do reposit�rio:

```powershell
python -m app.eldora.lotofacil --mode health
python -m app.eldora.lotofacil --mode capabilities --output reports/capabilities.json
python -m app.eldora.lotofacil --mode persist --game LOTOFACIL --dataset data/lotofacil.json --store-db data/eldora-research.sqlite
python -m app.eldora.lotofacil --mode odds --game LOTOFACIL
python -m app.eldora.lotofacil --mode certify --output reports/technical-certificate.json
python -m app.eldora.lotofacil --mode hypotheses --game LOTOFACIL --dataset data/lotofacil.json --simulations 100 --seed 20261213 --ledger reports/experiments.jsonl --output reports/lotofacil-null-battery.json
python -m app.eldora.lotofacil --mode describe --game LOTOFACIL --dataset data/lotofacil.json --output reports/lotofacil-descriptive.json
python -m app.eldora.lotofacil --mode compare --game LOTOFACIL --dataset data/lotofacil.json --initial-train-size 2500 --baseline-replicates 1000 --seed 20261212 --ledger reports/experiments.jsonl --output reports/lotofacil-exploratory.json
python -m app.eldora.lotofacil --mode portfolio --game LOTOFACIL --candidate-file app/eldora/lotofacil/examples/lotofacil_candidates.json --ticket-count 3 --objective pair_coverage
python -m app.eldora.lotofacil --mode quantum
```

O arquivo deve ser JSON/CSV local, conter concurso, data e dezenas em campos nomeados e estar em ordem cronol�gica crescente. O leitor n�o baixa dados da internet. `source-url`, se informado, � apenas metadado de proveni�ncia.

## Capacidades execut�veis nesta funda��o

- valida��o fail-closed de jogos, resultados, ordem temporal, IDs e lacunas;
- hash SHA-256 e manifesto do dataset, com vers�o do parser;
- frequ�ncias, atrasos, pares, paridade, soma, sequ�ncias consecutivas, entropia, transi��es e janelas;
- quatro baselines transparentes: uniforme, frequ�ncia hist�rica, rec�ncia exponencial e coocorr�ncia gulosa;
- chances te�ricas exatas por distribui��o hipergeom�trica, sem usar frequ�ncias passadas para alterar as odds;
- frequ�ncias conjuntas de pares a senas, distribui��o por faixas, concentra��o, dispers�o, ranking quente/frio e transi��es descritivas;
- bateria explorat�ria de Monte Carlo para frequ�ncias marginais, pares e sobreposi��o serial, com corre��o BH e or�amento computacional;
- walk-forward temporal sem expor o resultado-alvo ao preditor, comparado com bilhetes uniformes nos mesmos concursos;
- sementes determin�sticas separadas para o modelo aleat�rio e para o baseline de avalia��o;
- histogramas completos de acertos, diferen�a pareada, Monte Carlo, teste sign-flip explorat�rio e BH dentro da execu��o;
- protocolo congelado por hash, relat�rio JSON at�mico e ledger JSONL local encadeado por hash;
- persist�ncia SQLite local de bytes brutos versionados por SHA-256 e hist�rico de relat�rios vinculados aos datasets;
- diversifica��o de um conjunto de candidatos por cobertura de dezenas ou pares;
- cat�logo de 474 requisitos com estados conservadores de implementa��o.
- certificador t�cnico repet�vel com hashes do c�digo e v�nculo expl�cito entre requisitos cobertos e testes; valida somente contratos de software em fixtures sint�ticas. A sa�da separa essa certifica��o da valida��o cient�fica e da produ��o.

## Limites e gates

Os 474 requisitos s�o rastreados, mas n�o est�o todos implementados. O certificador registra contratos t�cnicos testados em fixtures sint�ticas; nenhum requisito est� cientificamente validado ou pronto para produ��o. N�o h� aqui ingest�o oficial autom�tica, API, scheduler, workers, execu��o aut�noma de agentes, Champion/Challenger, modelos Bayesianos/Markov preditivos, detec��o confirmat�ria de regimes, ledger WORM assinado, interface cloud, nem backend qu�ntico. M�todos citados em dossi�s sem f�rmula e contrato completos falham fechados e n�o s�o inventados.

As compara��es geradas s�o **explorat�rias**: a corre��o BH cobre apenas os modelos daquela chamada e n�o inclui tentativas hist�ricas n�o reconciliadas. O holdout hist�rico documentado foi reutilizado para ranking e n�o pode servir como confirma��o independente. Resultado n�o significativo significa apenas que o desenho n�o detectou o efeito; n�o prova que inexiste padr�o.

Antes de qualquer conclus�o confirmat�ria, � necess�rio reconciliar os dados oficiais e hashes atuais, congelar hip�tese e protocolo, reservar dados futuros/intocados, contabilizar a fam�lia completa de tentativas, reportar efeito e incerteza, e obter replica��o independente.
