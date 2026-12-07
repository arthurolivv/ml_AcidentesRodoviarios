# Execução de referência do projeto

Esta pasta contém a reconstrução do projeto. Os materiais recebidos em `../colabs/` são fontes históricas e não devem ser sobrescritos pelos scripts desta pasta.

Para estudar a história das correções, entender os conceitos de classificação e métricas e preparar a defesa oral, leia o [guia didático do modelo](guia_didatico_modelo.md). Ele distingue o plano e os resultados antigos da execução final 02.

## Estado: modelo de pontuação de risco finalizado e testado em 2025; documentação acadêmica ainda a revisar

A referência de código para a correção é `../colabs/ml_AcidentesRodoviarios/Cópia de ml_AcidentesRodoviarios.ipynb`. Ela contém as etapas de preparação, integração, treinamento e avaliação relacionadas aos números do artigo. Isso não significa que os resultados estejam validados.

O notebook `ml_AcidentesRodoviarios.ipynb` é uma fonte complementar: contém outra execução e células de análise exploratória e correlação. Não combinar suas saídas com as da cópia como se fossem uma execução única. Algumas células exploratórias não têm execução registrada, embora haja gráficos salvos na pasta.

## Reconciliação dos materiais recebidos

| Material | Evidência observada | Uso nesta reconstrução |
| --- | --- | --- |
| Cópia do notebook | 4.662.540 linhas, 127.489 positivos; teste com 932.508 linhas; AUC RF 0,7629 | Referência de código e resultados históricos |
| Notebook sem “Cópia” | 4.640.040 linhas, 123.247 positivos; teste com 928.008 linhas; AUC RF 0,7571 | Fonte complementar de código e análises |
| dataset_final_modelo.csv | 4.640.040 linhas, 77.334 trechos, 60 meses; 123.247 positivos | Base histórica com erro de associação; não usar para novo treinamento |
| X_test.npy e y_test.npy | 932.508 exemplos; 25.498 positivos | Compatíveis em dimensão com a execução da cópia, incompatíveis com o CSV final salvo |
| prf_2021_2025.csv | 342.624 registros; 72.529 em 2025, janeiro a dezembro | Checkpoint a confrontar com os dados brutos |
| inmet_mensal_2021_2025.csv | 24.915 linhas, 449 estações, 60 meses; 2.541 temperaturas ausentes | Checkpoint da execução sem “Cópia”; refazer após auditoria |
| modelo_rf-001.pkl | Arquivo presente fora do caminho esperado pelo notebook | Modelo histórico; correspondência exata com a execução ainda não comprovada |

As contagens acima foram verificadas nas saídas dos notebooks e nos arquivos durante a análise. O inventário registra cabeçalhos, dimensões dos arrays e hashes; não recalcula todas essas contagens.

## Problemas que impedem validar os resultados históricos

- A base final salva não tem nenhum positivo em 2025, apesar dos acidentes presentes na PRF. A junção PRF–DNIT usa índices incompatíveis depois de filtrar linhas. Corrigir antes do treinamento.
- A identificação dos trechos perde a UF em vários agrupamentos.
- Os índices de pavimento são médias de todo o período; o clima é do próprio mês do resultado. Não representam informações disponíveis no início do mês previsto.
- A divisão de treino/teste é aleatória e o limite de alerta foi escolhido no teste.
- Os dados incluem 60 meses, enquanto o recorte proposto para a reconstrução termina em agosto de 2025 (56 meses).
- Há gráfico histórico com interpretação invertida do ICM.

## Como reproduzir o inventário

Na raiz do projeto, executar:

```sh
python3 projeto_revisado/scripts/inventariar.py
```

Usa apenas a biblioteca padrão do Python. Não executa notebooks, não carrega arquivos pickle e não altera as fontes. O resultado é `auditoria/inventario.json`. Os hashes SHA-256 permitem detectar alterações nos notebooks e checkpoints principais; os arquivos brutos são catalogados por caminho e tamanho.

## Regra para a próxima execução

Cada execução corrigida deverá ter uma pasta própria em `execucoes/`, com configuração, identificação das entradas, contagens por etapa, base produzida e resultados associados. O treino só será liberado após conferir as associações e a cobertura por mês e UF.

## Etapa 2: primeira auditoria da junção PRF–DNIT

Executar `python3 projeto_revisado/scripts/vincular_prf_dnit.py`. O script lê os checkpoints PRF e DNIT e grava `execucoes/auditoria_vinculo_01/vinculos.csv` (uma linha por acidente) e `resumo.json` (contagens anuais). O critério exige mesma UF e BR, prefere um intervalo de km correspondente e escolhe o ponto DNIT mais próximo até 5 km. `km_inicial` e `km_final` são ordenados porque há levantamentos no sentido decrescente.

Foram associados 165.924 dos 342.624 acidentes (48,4%), incluindo 35.514 em 2025. A regra estrita por UF, BR e km associou 100.215; a busca geográfica dentro da mesma UF e BR recuperou mais 65.709. O resultado corrige o desaparecimento artificial de 2025, mas a cobertura ainda é desigual: SP teve 5,8% e MG 28,2% dos acidentes associados. A diferença de km dos vínculos somente geográficos teve mediana de 8 km e percentil 90 de 96 km; há discrepâncias grandes que exigem inspeção antes de formar os rótulos do modelo.

O resultado é uma auditoria de candidatos, ainda não a base final de treino. A próxima verificação deve explicar a cobertura por UF e comparar amostras de vínculos por GPS com os marcos da PRF. A metodologia final e o artigo serão consolidados depois da validação do modelo.

### Diagnóstico da cobertura

`python3 projeto_revisado/scripts/diagnosticar_cobertura.py` produz `cobertura.json` a partir dos vínculos e do checkpoint DNIT. Dos 176.700 acidentes sem vínculo, 62.063 estão em uma BR ausente do DNIT para aquela UF, 68.409 estão em BR presente mas sem intervalo de km correspondente, e 46.228 têm intervalo correspondente mas não passam no limite GPS de 5 km. Exemplos relevantes: 16.405 acidentes na BR-116 em SP e 20.731 na BR-101 em SC estão em BRs ausentes do checkpoint DNIT nesses estados.

Esses números mostram que a população efetivamente estudável é a malha pavimentada com cobertura do levantamento DNIT e localização compatível com a PRF. A cobertura não é uniforme entre UFs e BRs. Antes do treino, verificar amostras das discrepâncias de km e GPS e explicitar a população final; não reclassificar acidentes sem vínculo como trechos sem acidente.

### Revisão da posição geográfica dos trechos

`examinar_amostras.py` mostrou que o checkpoint DNIT contém coordenadas `(0, 0)` e posições muito diferentes para o mesmo intervalo de km. Fazer a média dessas posições, como na primeira auditoria, deslocava trechos e reduzia artificialmente os vínculos. A segunda auditoria (`auditoria_vinculo_02`) descartou 52.297 linhas com coordenadas fora dos limites aproximados do Brasil e usou a mediana das posições por intervalo. Ela associou 203.213 acidentes (59,3%), dos quais 43.212 em 2025. O diagnóstico da segunda execução registra 62.063 acidentes em BRs ausentes no DNIT, 68.558 sem intervalo de km e 8.790 com intervalo mas GPS acima de 5 km.

A amostragem confirma lacunas reais de faixa quilométrica em algumas BRs, por exemplo MG/BR-040 e ES/BR-101. Também encontrou coordenadas incompatíveis mesmo em intervalos de km correspondentes, como PR/BR-277. A mediana melhora a associação, mas ainda não prova que todos os vínculos representam o trecho correto. A próxima etapa precisa inspecionar a dispersão das coordenadas por intervalo e escolher uma representação espacial estável antes de formar os rótulos finais.

### Auditoria da estabilidade dos trechos

`python3 projeto_revisado/scripts/auditar_coordenadas_dnit.py` mediu as posições de cada combinação UF, BR e faixa de km nos levantamentos DNIT. Entre 65.367 combinações com coordenadas brasileiras válidas, 43.189 apresentam percentil 90 de distância ao centro superior a 5 km; 28.019 ultrapassam 20 km. Houve 52.016 coordenadas exatamente `(0, 0)` e 52.298 linhas fora dos limites aproximados do Brasil. O relatório está em `execucoes/auditoria_coordenadas_01/resumo.json` e a tabela por trecho em `dispersao_trechos.csv`.

Conclusão revisada: **nem a média nem a mediana de todas as observações por UF/BR/faixa de km constituem uma posição confiável para muitos trechos**. As auditorias de vínculo 01 e 02 demonstram o problema e quantificam perdas, mas seus vínculos não devem gerar rótulos de treino. O vínculo seguinte deverá comparar o acidente com observações geográficas individuais do DNIT, mantendo UF e BR, e registrar a faixa de km e a data do levantamento para avaliar discrepâncias. A definição final de segmento ainda depende dessa verificação.

### Vínculo com medições individuais

`python3 projeto_revisado/scripts/vincular_medicoes_dnit.py` gera `execucoes/auditoria_medicoes_01/vinculos.csv` e `resumo.json`. O processamento considera 2.579.153 linhas DNIT com coordenadas brasileiras válidas, reduzidas a 907.839 posições distintas por UF, BR, faixa de km e localização arredondada a cerca de 100 m. Cada posição preserva os anos em que foi observada. Busca candidatos da mesma UF e BR até 5 km; prefere uma medição cujo intervalo contém o km PRF.

Foram associados 209.403 dos 342.624 acidentes (61,1%): 193.103 com km e GPS compatíveis e 16.300 somente pelo GPS. Em 2025 foram 44.612 vínculos. Dos 16.300 vínculos só por GPS, 10.039 diferem mais de 10 km no marco informado; não devem ser aceitos automaticamente como rótulos finais. O relatório conserva também o ano da medição selecionada. Apenas 62.380 vínculos escolheram medição do mesmo ano do acidente; uma regra temporal precisa ser avaliada antes de associar qualidade do pavimento à ocorrência.

Validação: 342.624 IDs únicos, mesma UF e BR em todos os vínculos aceitos, distância GPS até 5 km e diferença de km zero em todos os vínculos estritos. A próxima decisão é estabelecer um segmento espacial estável e uma regra de data para obter o pavimento disponível antes do mês previsto.

### Unidade espacial e tempo disponíveis para previsão

`python3 projeto_revisado/scripts/auditar_segmentos_temporais.py` testa células geográficas fixas de 0,05 grau, identificadas por UF, BR e posição. Cada célula corresponde a aproximadamente 5 km de latitude; a largura em quilômetros varia com a latitude. O alvo continua sendo “ao menos um acidente registrado na célula durante o mês”. Para maior certeza espacial, o primeiro candidato de rótulo positivo usa somente os 171.735 acidentes com UF, BR e faixa de km compatíveis e distância PRF–DNIT até 1 km. Os 16.300 vínculos somente por GPS ficam fora desse candidato.

Para cada célula-mês entre janeiro de 2021 e agosto de 2025 (56 meses), a auditoria procura a última medição **real** do DNIT em mês anterior. Isso exclui as linhas sintéticas de 2023 e impede usar a qualidade do pavimento medida depois do momento previsto. Com prazo máximo de 24 meses, são elegíveis 557.904 células-mês, das quais 69.384 têm pelo menos um dos acidentes estritos. O prazo de 12 meses deixaria 463.766 células-mês e 60.379 positivas. A idade da medição será conservada como atributo e a comparação com prazo de 12 meses servirá como análise de sensibilidade.

O relatório está em `execucoes/auditoria_temporal_01/resumo.json`. Estes números definem um candidato de população, ainda sem variáveis climáticas e sem validação do rótulo zero. Próximo passo: construir uma tabela célula-mês rastreável com pavimento anterior, histórico de acidentes anterior e clima anterior; verificar cobertura, duplicatas e taxa de positivos antes do treino.

### Primeira base célula-mês para modelagem

`python3 projeto_revisado/scripts/construir_base_temporal.py` gera `execucoes/base_temporal_01/celula_mes.csv` e `resumo.json`. Período: fevereiro de 2021 a agosto de 2025, pois janeiro de 2021 não tem clima do mês anterior no checkpoint INMET. Cada célula-mês usa a mediana dos índices DNIT no último mês real anterior (até 24 meses de idade), precipitação e temperatura da estação mais próxima no mês anterior, além da contagem anterior de acidentes estritamente vinculados. Células cuja estação mais próxima fica além de 300 km são excluídas.

A base contém 542.636 linhas únicas, 68.791 positivas (12,68%) e 117.929 acidentes vinculados aos casos positivos. Todas as linhas têm ICM de 1 a 24 meses antes do alvo. O arquivo conserva a idade da medição, distância da estação e contagens de acidentes anteriores. Há 86.041 temperaturas e 20.709 precipitações anteriores ausentes; qualquer imputação deve ser ajustada apenas no conjunto de treino após a divisão temporal. A contagem de 12 meses anteriores tem histórico incompleto no começo de 2021 e precisa ser acompanhada de um indicador de meses observados ou retirada das variáveis do primeiro modelo.

Os zeros ainda significam “nenhum acidente estritamente vinculado nesta célula-mês”; não provam ausência real de acidentes. A cobertura PRF–DNIT e a origem dos registros DNIT de 2023 marcados como reais seguem como limites a verificar. Esta é a primeira base temporal reproduzível, não um resultado final de modelo. A próxima etapa é auditar cobertura de rótulos e clima por ano/UF e definir o recorte de treino, validação e teste.

### Cobertura e divisão temporal

`python3 projeto_revisado/scripts/auditar_cobertura_base.py` gera `execucoes/auditoria_cobertura_01/por_ano_uf.csv` e `resumo.json`. No período fevereiro de 2021 a agosto de 2025, 311.897 acidentes constam da PRF; 156.498 cumprem o vínculo estrito de até 1 km, e 117.929 entram na base temporal após exigir pavimento prévio e estação INMET até 300 km. A cobertura varia por UF: em SP, 1.162 de 21.000 acidentes cumprem o vínculo estrito; em MG, 9.961 de 40.381. Por isso a população do modelo deve ser descrita como células cobertas pelas bases, sem extrapolar os resultados para toda a malha federal.

O clima anterior está incompleto em 86.041 linhas para temperatura (15,9%) e 20.709 para precipitação (3,8%). Em 2023, 50.400 de 124.195 linhas usam uma medição de ICM com mais de 12 meses. Esses padrões serão descritos e a imputação climática será ajustada somente no treino.

`execucoes/base_temporal_01/divisao_temporal.json` registra a divisão proposta: treino fevereiro de 2021 a dezembro de 2023 (304.174 linhas, 39.000 positivas); validação ano de 2024 (139.711, 18.188); teste janeiro a agosto de 2025 (98.751, 11.603). As variáveis iniciais são ICM, idade da medição, chuva e temperatura do mês anterior, acidentes do mês anterior e mês do ano. A contagem de acidentes dos 12 meses anteriores fica fora do primeiro modelo porque o histórico está incompleto em 2021. A divisão é provisória até verificar a origem das linhas DNIT de 2023 marcadas como reais e a interpretação dos zeros.

### Preparação da primeira base para treino

`python3 projeto_revisado/scripts/preparar_base_modelo.py` produz `execucoes/base_modelo_01/dados.csv` e `resumo.json`. Foram removidas 10.052 células-mês com rótulo zero que também receberam acidentes por uma regra de vínculo menos estrita (5.367 no treino, 2.500 na validação, 2.185 no teste). Os dados climáticos faltantes foram preenchidos com a mediana do mesmo mês do ano, calculada exclusivamente em 2021–2023 depois da exclusão; a mesma mediana é aplicada em 2024 e 2025. O arquivo conserva indicadores de preenchimento.

A base preparada tem 532.584 linhas: 298.807 de treino (39.000 positivas), 137.211 de validação (18.188) e 96.566 de teste (11.603). Foram conferidas unicidade das células-mês, separação cronológica e ausência de nulos climáticos. Esses números substituem os tamanhos provisórios da divisão acima para o primeiro modelo.

Sobre 2023: o arquivo bruto de novembro contém medições datadas de janeiro a outubro, por isso a data de publicação do arquivo não equivale à data da medição. O checkpoint contém aproximadamente 30,9 mil registros de 2023 marcados como reais, quase todos compatíveis com esse arquivo. O arquivo bruto de setembro foi auditado posteriormente, conforme a seção abaixo.

A referência de classificação da seção seguinte foi executada com esta base; seus resultados permanecem preliminares até a reconstrução do DNIT 2023.

### Primeira referência de classificação

`python3 projeto_revisado/scripts/treinar_referencia.py` treina duas regressões logísticas com biblioteca padrão Python e grava pesos, parâmetros de padronização e métricas em `execucoes/modelo_referencia_01/resultado.json`. A regressão logística é um **algoritmo de classificação binária**: produz uma probabilidade estimada de a célula da rodovia registrar ao menos um acidente estritamente vinculado no mês. O primeiro modelo usa apenas acidentes do mês anterior; o segundo acrescenta ICM, idade da medição, chuva e temperatura anteriores, mês do ano e indicadores de clima preenchido. Chuva e histórico de acidentes passam por `log1p`, e a padronização usa somente médias e desvios do treino. As 16 épocas, a taxa de aprendizado e a regularização são fixas e reproduzíveis; nenhum ajuste foi escolhido olhando 2025.

O treino usa fevereiro de 2021 a dezembro de 2023 (298.807 células-mês, 39.000 positivas). Em 2024 há 137.211 células-mês e 18.188 positivas (13,26%). A referência de prevalência constante tem precisão média (AP) de 0,1326 e AUC ROC de 0,5; a contagem do mês anterior tem AP 0,3501 e AUC ROC 0,6804; o modelo logístico completo chega a AP 0,4239 e AUC ROC 0,7111. Em seleção dos 10% maiores escores, o modelo completo identifica aproximadamente 6.554 dos 18.188 casos positivos (36,03%); a contagem anterior identifica aproximadamente 6.548 (36,00%). Nessa faixa a melhora prática é pequena. Empates na nota de corte são desfeitos por expectativa de seleção aleatória, sem depender da ordem do arquivo.

O Brier do modelo só com histórico é 0,09579; o do completo é 0,09586. A leve piora nessa medida de qualidade das probabilidades impede afirmar que o modelo completo é melhor em todos os aspectos. A contagem bruta anterior serve apenas para ordenar casos, não é probabilidade. Os coeficientes da regressão são associações condicionais nesta base selecionada; não demonstram efeito causal do pavimento ou do clima. Os resultados ainda são **preliminares** por causa do arquivo de setembro de 2023 ausente no checkpoint, da cobertura desigual entre UFs e das limitações do rótulo zero. O conjunto de 2025 permanece fora deste script e reservado à avaliação final, depois de congelar a escolha do modelo e da regra de decisão.

### Origem da divergência do DNIT em setembro de 2023

`python3 projeto_revisado/scripts/auditar_dnit_2023.py` gera `execucoes/auditoria_dnit_2023_01/resumo.json`. O notebook sem “Cópia” registrou 2.342.363 linhas DNIT brutas; o notebook “Cópia” registrou 2.406.370. A diferença de **64.007 linhas** é exatamente o tamanho do arquivo bruto de setembro de 2023. Isso explica por que o checkpoint atual, oriundo da execução sem “Cópia”, não representa os arquivos presentes na pasta. Não é apenas uma questão de datas em formato Excel.

Das 64.007 linhas do arquivo, 64.005 têm campos essenciais e 62.136 têm coordenadas dentro dos limites aproximados do Brasil. Elas produzem 61.185 combinações únicas de UF, BR, intervalo de km e data; apenas 387 dessas combinações aparecem no checkpoint atual. Há 60.798 combinações válidas ausentes. Entre as linhas **já existentes** da base de modelagem, 13.861 estão em células onde uma medição de setembro seria mais recente que o pavimento usado (9.354 no treino, 4.437 na validação e 70 no teste). Outras 1.251 já usam alguma medição de setembro na célula e podem ter sua mediana alterada. A auditoria não conta novas células-mês que poderiam entrar na base.

Consequência: os números do primeiro modelo são apenas um diagnóstico da metodologia. Antes de selecionar modelo ou avaliar 2025, reconstruir o checkpoint DNIT com o arquivo de setembro, refazer os vínculos espaciais e a base temporal, e repetir o treino e a validação de 2024. Preservar os artefatos anteriores como referência da discrepância.

### Execução 02: base corrigida e novo treino

`python3 projeto_revisado/scripts/corrigir_dnit_2023.py` preserva o checkpoint antigo e grava `execucoes/dnit_corrigido_2023_02/dnit_2021_2025.csv`. Acrescenta 62.136 medições reais do arquivo bruto de setembro com campos e GPS válidos. Não deduplica linhas coincidentes entre os dois arquivos de origem; essa possível duplicação será examinada na análise de sensibilidade. O resumo da operação está na mesma pasta.

Os quatro comandos abaixo reproduzem a reconstrução e o treino. `ACIDENTES_RUN=02` direciona as saídas para pastas terminadas em `_02`, mantendo as da primeira execução:

```sh
ACIDENTES_RUN=02 python3 projeto_revisado/scripts/vincular_medicoes_dnit.py
ACIDENTES_RUN=02 python3 projeto_revisado/scripts/construir_base_temporal.py
ACIDENTES_RUN=02 python3 projeto_revisado/scripts/preparar_base_modelo.py
ACIDENTES_RUN=02 python3 projeto_revisado/scripts/treinar_referencia.py
```

No novo vínculo, as 306.980 linhas sintéticas de 2023 foram excluídas da busca espacial. Dos 342.624 acidentes PRF, 193.249 têm correspondência de km e GPS até 5 km; 171.975 também satisfazem o limite estrito de 1 km. A base temporal passou a 566.782 células-mês. Após remover zeros ambíguos e preencher o clima pelo treino, a base de modelagem tem 304.917 linhas de treino, 148.532 de validação e 103.171 de teste. Foram verificados unicidade das células-mês, divisão cronológica, ICM de 1 a 24 meses antes do alvo e ausência de clima nulo.

Na validação de 2024, há 18.501 células-mês positivas (12,46%). O modelo que usa apenas acidentes anteriores tem AP 0,3463, AUC ROC 0,6835 e Brier 0,09033. O modelo completo, com pavimento e clima, tem AP 0,4251, AUC ROC 0,7267 e Brier 0,09019. Nos 10% de maior pontuação, a captura passa de aproximadamente 6.968 para 6.993 casos positivos, uma diferença prática pequena nessa capacidade de seleção. A melhora em AP, AUC e Brier é observada **dentro da mesma execução 02**. Comparar diretamente os números da execução 01 com os da 02 confunde mudança de modelo com mudança de população e rótulos.

Esses resultados ainda não autorizam uma conclusão final sobre o efeito do pavimento e do clima. Antes de escolher o modelo e abrir o teste de 2025, avaliar estabilidade por ano, UF e idade da medição e a sensibilidade às linhas duplicadas de setembro. Os coeficientes não devem ser interpretados como relações causais.

### Robustez na validação de 2024

`python3 projeto_revisado/scripts/avaliar_robustez_2024.py` usa os modelos já treinados da execução 02 e somente linhas de validação de 2024. Os resultados por UF, idade da medição, trimestre e preenchimento climático estão em `execucoes/robustez_2024_02/por_grupo.csv`; o resumo completo está em `resumo.json`. Comparações de AP são feitas **dentro de cada grupo**, pois a taxa de acidentes varia entre grupos.

O modelo completo superou o modelo só com histórico em AP nas 27 UFs, mas quatro têm menos de 100 casos positivos (AM 79, AP 60, RR 1 e SP 50), tornando a leitura individual instável. Nas outras 23 UFs, o ganho de AP variou de 0,034 a 0,106. Também houve ganho de AP nos dois grupos de idade do ICM (até 12 meses: 0,342 para 0,421; 13 a 24 meses: 0,379 para 0,471), nos quatro trimestres e tanto nas linhas com clima observado quanto preenchido. Porém, entre as 23 UFs com pelo menos 100 positivos, o Brier piorou em sete e a captura nos 10% de maior pontuação piorou em 13. Assim, a melhoria de ordenação global não deve ser apresentada como melhora uniforme de alertas locais.

Entre os 62.136 registros válidos adicionados de setembro, 387 repetem uma combinação de UF, BR, intervalo de km e data já presente no checkpoint. Excluí-los hipoteticamente mudaria a mediana do ICM em 24 células. Na base atual, 70 linhas de treino e 29 de validação de 2024 usariam outro ICM. Com o modelo congelado, mudar apenas esse ICM na validação altera a AP de 0,42511427 para 0,42511454; AUC e Brier também quase não mudam. É uma análise de sensibilidade limitada: não refaz vínculos nem treina novamente. Ela indica que essa duplicação específica não explica o ganho de AP observado, sem encerrar todas as incertezas da base.

Próxima decisão: usar o modelo completo como candidato de **pontuação de risco**, examinar calibração das probabilidades em 2024 e definir como o resultado será comunicado. A seleção dos 10% maiores escores não mostrou ganho consistente por UF; não apresentá-la como aplicação validada. O teste de 2025 segue intocado até fixar a análise final.

### Calibração em 2024 e protocolo congelado para 2025

`python3 projeto_revisado/scripts/avaliar_calibracao_2024.py` compara as probabilidades dos modelos com as frequências observadas apenas em 2024. Salva `execucoes/calibracao_2024_02/resumo.json`, `faixas_probabilidade.csv`, `faixas_risco.csv` e `calibracao_por_uf.csv`. O modelo completo previu em média 13,20% de chance por célula-mês, enquanto a frequência observada foi 12,46%. Na faixa de maior escore, previu 49,94% e observamos 47,08%. A diferença varia entre UFs: no RJ, 20,5% previsto contra 33,6% observado; no AC, 10,9% contra 5,3%. Essas comparações são descritivas para a população coberta, não validam probabilidades exatas para cada rodovia.

Decisão: usar a regressão logística completa como **modelo candidato de pontuação de risco**, comparada à regressão que usa apenas acidentes anteriores. O número de 0 a 1 ordena as células-mês; na apresentação, evitar interpretá-lo como chance individual precisa. Para comunicação agregada, 2024 sugere três faixas com limites fixados pelo percentil 50 e 90 do escore completo: baixo até 0,0879719634, intermediário até 0,3217546688 e alto acima disso. As frequências observadas foram 6,60%, 11,13% e 47,08%, respectivamente. Esses valores são **observações de 2024**, não previsões garantidas para 2025 nem evidência de que uma regra de alerta por UF funciona.

`execucoes/protocolo_teste_2025_02.json` congela os modelos e os limites acima com hashes SHA-256 dos arquivos. Antes de olhar os resultados de 2025, ficaram definidos: AP como métrica principal, AUC ROC, Brier, prevalência e frequência por faixa como medidas secundárias; relato de todos os resultados, mesmo se o modelo completo perder para o histórico; nenhum ajuste posterior de pesos ou faixas com base no teste. O conjunto de 2025 ainda não foi pontuado nem avaliado.

### Teste final de 2025 e artefato do modelo

`python3 projeto_revisado/scripts/avaliar_teste_2025.py` conferiu os três hashes do protocolo e aplicou os dois modelos sem novo treino nem ajuste. O resultado está em `execucoes/teste_2025_02/resultado.json`. No período janeiro a agosto de 2025, há 103.171 células-mês e 11.897 positivas (11,53%). A AP do modelo apenas com histórico foi 0,3330; a do modelo completo, **0,4099**. A AUC ROC passou de 0,6802 para 0,7254. O Brier foi 0,084929 no histórico e 0,084908 no completo, diferença muito pequena. A melhora na métrica principal sustenta a escolha do modelo completo para **ordenar risco** nessa população e nesse período; não comprova efeito causal das variáveis adicionais.

Aplicando os limites das faixas definidos em 2024, a faixa baixa reuniu 45.641 células-mês e teve frequência observada de 6,14%; a intermediária, 47.484 e 9,65%; a alta, 10.046 e 44,92%. A faixa alta continha 4.513 dos 11.897 casos positivos (37,93%). A separação entre faixas persistiu no teste, mas seus tamanhos mudaram porque os limites foram mantidos fixos. Na faixa alta o escore médio foi 49,35%, acima da frequência observada de 44,92%; por isso mantemos a interpretação de pontuação de risco, sem prometer probabilidade individual precisa.

`execucoes/modelo_final_02.json` reúne os pesos, médias e desvios do treino, transformação das variáveis, medianas climáticas usadas na preparação, limites das faixas, desempenho e limitações. Este é o artefato final do modelo. O próximo trabalho é atualizar o artigo e preparar uma explicação oral coerente com este alvo, esta população e estes números. Os resultados históricos do Colab e da execução 01 permanecem apenas como registro de auditoria e não devem ser misturados ao resultado final.
