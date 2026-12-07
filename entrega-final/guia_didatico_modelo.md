# Guia didático da reconstrução do modelo de acidentes

**Para quem é este guia:** uma pessoa sem formação em estatística ou ciência de dados que precisa entender, explicar e defender o que foi feito. Leia na ordem: os conceitos aparecem antes de serem usados nas decisões. Os números finais pertencem à **execução 02**. Os Colabs e a execução 01 são registros históricos e de auditoria.

**Pergunta que o trabalho efetivamente responde:** entre as partes de rodovias federais presentes nas bases utilizadas, conseguimos **ordenar células da rodovia e meses** conforme a possibilidade de registrar ao menos um acidente da PRF naquele mês, usando apenas informações disponíveis antes dele? O resultado foi um modelo de **classificação binária por regressão logística**: binária porque há dois resultados observados (houve ou não houve acidente vinculado) e regressão logística porque esse é o nome do algoritmo que calcula o escore entre 0 e 1. Neste trabalho, o escore serve principalmente para **ordenar risco**, não para afirmar uma chance individual exata.

> **Leitura curta dos resultados:** o modelo completo usa histórico de acidentes, condição do pavimento e clima anterior. No teste reservado de janeiro a agosto de 2025, sua precisão média (AP, medida da qualidade da ordenação dos casos com acidente) foi **0,410**, contra **0,333** para o modelo que usa só o histórico. Sua AUC ROC (chance de dar pontuação maior a um caso com acidente do que a um sem acidente, em um par sorteado) foi **0,725**, contra **0,680**. Isso sustenta uma melhora na ordenação geral **dentro da população coberta**. Não mostra que pavimento ou clima causem acidentes nem que a priorização dos 10% maiores escores melhore em cada estado.

## Como usar este documento

1. Leia o **vocabulário essencial** abaixo; ele responde às dúvidas sobre classificação, regressão, métricas e limiar.
2. Siga a **história cronológica**: problema antigo, auditorias, nova base, treino, validação, correção de 2023, teste final.
3. Consulte a tabela **“Por que este caminho?”** para explicar opções que existiam e por que não foram adotadas.
4. Use o **roteiro oral** e as **perguntas difíceis** para ensaiar a apresentação.

As referências entre colchetes apontam para scripts e relatórios reproduzíveis deste projeto. O artigo anterior está em [PDF](<../Previsão_de_acidentes_de_trânsito_baseado_em_qualidade_de_rodovias_federais_pavimentadas_e_variações_climáticas_no_Brasil-1.pdf>) e o registro técnico da reconstrução está no [README](README.md). **Este guia explica o trabalho; ainda não é a versão corrigida do artigo acadêmico.**

## 1. Vocabulário essencial, sem pressupor estatística

### 1.1 O que são dados, linha, variável e alvo?

Imagine uma tabela. Cada **linha** representa uma observação. A observação final do projeto é uma combinação de **UF + BR + célula geográfica + mês**, chamada aqui de *célula-mês*. Exemplo hipotético: um pedaço da BR-101 em Santa Catarina no mês de maio de 2024. Não é um acidente individual e não é necessariamente um segmento exato de 1 km.

Uma **variável** é uma coluna. Variáveis de entrada, também chamadas de **atributos** ou *features*, são o que o modelo recebe antes de prever: ICM anterior, chuva anterior, temperatura anterior, acidentes no mês anterior, mês do ano etc. O **alvo** ou **rótulo** é o resultado que queremos estimar: `1` se houve pelo menos um acidente PRF estritamente vinculado à célula naquele mês; `0` se não houve acidente *estritamente vinculado*. Essa ressalva importa: `0` **não prova** que nenhum acidente ocorreu ali.

| Exemplo didático: alvo em maio | Informação disponível antes de maio | Informação descoberta depois |
| --- | --- | --- |
| Célula da BR-101 em maio/2024 | ICM de medição anterior; chuva e temperatura de abril; acidentes de abril | Se houve acidente vinculado em maio: `1` ou `0` |

Uma **previsão** tenta usar apenas a coluna do meio para antecipar a da direita. Se usássemos a chuva de maio medida ao final do próprio maio para “prever” maio, estaríamos permitindo que o modelo consultasse o futuro.

### 1.2 Classificação, regressão e regressão logística

**Classificação** é prever uma categoria. Aqui as categorias são `0` e `1`, portanto é **classificação binária**. Uma **regressão numérica comum** prevê uma quantidade contínua, por exemplo a quantidade de acidentes, o preço de uma casa ou a temperatura. Uma **regressão logística**, apesar da palavra “regressão”, é normalmente usada para **classificar em duas categorias**: ela calcula um número entre 0 e 1, que pode ser comparado com um limite. O nome histórico do algoritmo não muda a natureza do nosso problema.

É possível imaginar outras tarefas, mas elas **não foram o alvo final**: prever o número exato de acidentes seria modelagem de contagem; prever três classes “baixo, médio e alto” seria classificação multiclasse. As três **faixas de escore** mostradas mais adiante foram criadas *depois* de treinar um modelo binário; elas não são três rótulos usados no treinamento.

### 1.3 Modelo, treino, validação e teste

Um **modelo** é uma regra matemática cujos números internos, chamados **parâmetros** ou *pesos*, são ajustados a partir de exemplos. **Treinar** é ajustar esses pesos usando observações com entradas e respostas conhecidas. **Validar** é conferir em um período posterior como o modelo se comporta e tomar decisões sobre o método. **Testar** é abrir um último período que não participou dessas escolhas, para verificar se o resultado se sustenta.

Neste projeto: **fev/2021–dez/2023 = treino; 2024 = validação; jan–ago/2025 = teste**. A ordem é temporal, pois o uso pretendido é prever meses futuros. Um sorteio aleatório misturaria meses futuros no treino e poderia fazer a avaliação parecer melhor do que uma previsão real.

**Sobreajuste** (*overfitting*) acontece quando o modelo aprende particularidades dos exemplos usados para ajustá-lo, mas não generaliza para novos meses. **Vazamento de dados** (*data leakage*) é uma forma grave de avaliação enganosa: uma informação do futuro, do próprio alvo ou do teste acaba entrando no treino ou na escolha do modelo. Por isso o clima faltante foi preenchido com valores calculados só no treino. A base de 2025 já havia sido preparada e suas contagens auditadas; **seus escores e métricas não foram usados para escolher o modelo ou os limites antes de congelar o protocolo**.

### 1.4 Pontuação, probabilidade, limiar e faixas

O modelo logístico devolve um **escore** de 0 a 1. Em um modelo perfeitamente **calibrado**, um grupo de 100 casos que recebe escore próximo de 0,30 teria cerca de 30 acidentes observados. **Calibração** é essa concordância entre o número previsto e a frequência real. Aqui ela varia entre UFs; por isso o escore é usado principalmente para **ordenar** células-mês da menor para a maior preocupação. Escore 0,40 não deve ser anunciado como “40% de chance exata naquele trecho”.

Um **limiar** (*threshold*) é um corte aplicado **depois** de calcular o escore: “acima deste valor, chamar de alerta”. Abaixo dele, “não alertar”. Mudar o limiar não altera os pesos treinados; muda quantos alertas serão emitidos. Um limiar baixo tende a capturar mais acidentes, mas também aumenta alertas sem acidente. No projeto final, **não escolhemos um limiar para uma operação real de fiscalização**. Usamos três faixas descritivas, com limites escolhidos em 2024 e mantidos no teste de 2025.

### 1.5 Antes de qualquer métrica: taxa de positivos e linha de base

Um **positivo** é uma célula-mês com rótulo `1`. A **prevalência** ou *taxa de positivos* é a fração de positivos na base. Em 2025: `11.897 / 103.171 = 11,53%`. Logo, `88,47%` são zeros segundo nosso rótulo. Um método tolo que sempre diga “não haverá acidente” teria **acurácia de 88,47%** — porcentagem total de acertos — e não identificaria nenhum positivo. Por isso acurácia isolada é pouco útil aqui.

Quando uma classe é bem menos frequente que a outra, dizemos que os dados são **desbalanceados**. Uma **linha de base** é uma regra simples contra a qual julgamos um modelo. Comparamos uma previsão constante baseada na prevalência e, principalmente, um modelo logístico que usa somente a contagem de acidentes no mês anterior. A pergunta é: *pavimento e clima acrescentam algo ao que o histórico já conta?* A comparação entre modelos deve usar **as mesmas linhas e o mesmo período**.

### 1.6 Precisão, recall, F1 e matriz de confusão

Se aplicarmos um limiar e gerarmos alertas, cada caso cairá em uma de quatro caixas:

| Resultado real \ Alerta | Alerta emitido | Sem alerta |
| --- | ---: | ---: |
| Acidente vinculado | **Verdadeiro positivo (VP):** alerta correto | **Falso negativo (FN):** acidente não alertado |
| Sem acidente estritamente vinculado | **Falso positivo (FP):** alerta sem positivo registrado | **Verdadeiro negativo (VN):** ausência corretamente não alertada |

Essa tabela é a **matriz de confusão**. **Precisão** responde: “entre os alertas, quantos tinham positivo?” É `VP / (VP + FP)`. **Recall**, também chamado **revocação**, **sensibilidade** ou *recuperação*, responde: “entre todos os positivos, quantos foram alertados?” É `VP / (VP + FN)`. Os dois respondem perguntas diferentes: um sistema pode alertar tudo e obter recall de 100%, mas precisão baixa. **F1** resume precisão e recall em um número, usando a média harmônica: `2 × precisão × recall / (precisão + recall)`. Ele exige um limiar definido.

**Exemplo real, apenas para entender a conta:** se tratássemos a faixa “alta” fixada em 2024 como alerta em 2025, teríamos VP = 4.513, FP = 5.533, FN = 7.384 e VN = 85.741. Assim, precisão = `4.513 / 10.046 = 44,92%`; recall = `4.513 / 11.897 = 37,93%`; F1 ≈ `0,411`. Essa é uma ilustração do limiar da faixa, **não uma regra operacional aprovada** nem a métrica usada para escolher o modelo.

### 1.7 AUC ROC, precisão média (AP) e Brier

**Curva ROC** mostra como a taxa de verdadeiros positivos e a taxa de falsos positivos mudam quando percorremos vários limiares. A primeira taxa é o **recall** `VP/(VP+FN)`; a segunda é `FP/(FP+VN)`, a fração dos negativos que recebeu alerta errado. **AUC ROC** é a área sob essa curva. Uma forma intuitiva de ler: ao sortear uma célula-mês positiva e uma negativa, qual a chance de o modelo dar escore maior à positiva? `0,5` é próximo de sorteio; `1,0` seria ordenação perfeita. Em 2025, a AUC ROC do modelo completo foi `0,725`. Ela usa **todos** os limiares, portanto não é a precisão de um alerta específico.

**Curva precisão–recall** mostra como precisão e recall variam conforme o limiar. **Precisão média** (*Average Precision*, **AP**) resume essa curva e foi nossa **métrica principal**, porque se concentra em encontrar positivos quando eles são minoria. Às vezes se fala em “área sob a curva PR” (*PR-AUC*); AP é uma forma específica de resumir essa curva, que pode diferir de outras formas de calcular área. Intuição com 10 observações e 2 positivos: se os positivos aparecerem nas posições 1 e 4 da lista ordenada, a precisão ao encontrar o primeiro é `1/1 = 100%` e ao encontrar o segundo é `2/4 = 50%`; a média dessas precisões é `(1 + 0,5)/2 = 0,75`. Uma ordenação sem informação tem AP próxima à prevalência, nesse exemplo `2/10 = 0,20`. O cálculo real trata empates de escores sem depender da ordem do arquivo.

**Brier** mede a qualidade numérica das probabilidades: para cada caso calcula `(escore − resultado real)²` e tira a média. **Menor é melhor.** Se o modelo disser `0,8` e ocorrer acidente (`1`), o erro é `(0,8−1)² = 0,04`; se não ocorrer (`0`), o erro é `(0,8−0)² = 0,64`. Brier responde a algo diferente de AP e AUC: um modelo pode ordenar melhor e ainda fornecer probabilidades mal calibradas. Os Brier dos dois modelos em 2025 foram praticamente iguais.

**Resumo para falar sem se perder:** AP = qualidade da lista dos positivos; AUC ROC = qualidade da ordenação de pares positivo–negativo; Brier = qualidade dos números de 0 a 1; precisão/recall/F1 = qualidade de uma decisão depois de escolher um limiar. Nenhuma dessas medidas, isoladamente, prova causalidade.

## 2. A história do projeto, na ordem em que corrigimos

### Etapa 0 — O plano original e o que já existia no Colab

O [artigo anterior](<../Previsão_de_acidentes_de_trânsito_baseado_em_qualidade_de_rodovias_federais_pavimentadas_e_variações_climáticas_no_Brasil-1.pdf>) propunha integrar PRF (acidentes), DNIT (pavimento) e INMET (clima) para 2021–2025. Sua metodologia descrevia três classes de risco por quartis de frequência, regressão logística, Random Forest, XGBoost ou Gradient Boosting, LightGBM no resumo e K-Means exploratório. **Isso era um plano, não uma lista de métodos comprovadamente executados.** O artigo também dizia que a separação seria cronológica, mas a execução antiga no Colab dividia treino e teste aleatoriamente. A seção de resultados trazia um experimento binário preliminar de Random Forest com AUC ROC `0,7629`; não era a avaliação final das três classes prometidas.

**Random Forest** é um conjunto de árvores de decisão; cada árvore divide os dados por regras e o conjunto combina as respostas. **XGBoost/LightGBM** também combinam árvores, mas as acrescentam progressivamente para corrigir erros anteriores. **K-Means** agrupa observações parecidas sem usar o resultado “acidente ou não”. Eles poderiam ser estudos complementares; nenhum deles faz parte do modelo corrigido final. Não devemos dizer que “testamos quatro algoritmos” ou que “Random Forest venceu” no estudo final.

Havia duas versões do notebook e arquivos salvos de execuções distintas. A versão “Cópia” registrava **4.662.540 linhas**, 127.489 positivas e AUC ROC `0,7629` para Random Forest; a versão sem “Cópia” registrava **4.640.040 linhas**, 123.247 positivas e AUC `0,7571`. O CSV final salvo corresponde às dimensões da versão sem “Cópia”, enquanto alguns arrays salvos correspondiam à outra. O problema não era apenas escolher a maior AUC: **não havia uma única execução coerente que ligasse todos os arquivos, códigos e números**. A [tabela de reconciliação](README.md#reconciliação-dos-materiais-recebidos) explica as fontes históricas.

### Etapa 1 — Inventário: primeiro descobrir o que era cada arquivo

O script [inventariar.py](scripts/inventariar.py) catalogou notebooks, CSVs, modelos e arrays sem modificá-los. O [inventário](auditoria/inventario.json) registra nomes, dimensões e hashes. **Hash** é uma impressão digital do conteúdo: se o arquivo mudar, o hash muda. Isso permite detectar se um resultado está associado a um arquivo específico. Foi a primeira proteção contra misturar versões do projeto.

Encontramos obstáculos que impediam validar a AUC antiga como resultado final:

- A junção PRF–DNIT no Colab tinha **índices incompatíveis** depois de filtrar linhas. Na base salva, nenhum caso de 2025 tinha rótulo positivo, apesar de existir PRF em 2025. Esse é um erro de ligação, não evidência de que não houve acidentes.
- A chave de trecho perdia a **UF** em agrupamentos: BR e km sem estado podem identificar locais diferentes.
- A condição do pavimento era uma **média de todo o período** para o trecho. Isso permite que medições futuras influenciem meses anteriores. O clima também vinha do próprio mês do resultado.
- O sorteio aleatório de treino/teste e a escolha do limiar no teste tornavam a avaliação menos confiável para previsão futura.
- O produto antigo continha **60 meses até dezembro de 2025**, embora o recorte defendido para o modelo corrigido terminasse em agosto de 2025. O checkpoint PRF histórico continha registros até dezembro; o modelo reconstruído selecionou explicitamente apenas até agosto.
- Um gráfico antigo invertia a interpretação do ICM. No [dicionário DNIT](<../colabs/ml_AcidentesRodoviarios/data_AcidentesRodoviarios/qualidade_rodovias/dicionario-de-dados-icm.pdf>), **ICM menor indica condição melhor**: abaixo de 30 é “bom”; valores maiores passam por regular, ruim e péssimo. O dicionário chama ICM de *Índice de Condição de Manutenção*. IC/ICC e IP/ICP são indicadores de conservação e pavimento presentes na fonte; o modelo final usa **ICM**, não IC e IP como entradas separadas.

**Efeito da etapa:** os números antigos passaram a ser tratados como **histórico de desenvolvimento**, não como evidência do modelo corrigido. Não é correto comparar a AUC `0,7629` da Random Forest antiga com a AUC `0,725` do teste final como se ambas viessem da mesma base e do mesmo teste.

### Etapa 2 — Como associar um acidente a uma medição do DNIT?

PRF e DNIT não compartilham uma chave universal de trecho. A PRF informa UF, BR, km e coordenadas do acidente; o DNIT informa UF, BR, faixa de km e coordenadas do levantamento. **Latitude e longitude** localizam pontos na superfície; **distância geográfica** mede quão próximos estão. Usamos distância calculada a partir das coordenadas com a fórmula de *haversine*, apropriada para pontos na Terra. Não é preciso decorar a fórmula: o papel dela é dizer se dois pontos estão, por exemplo, a 800 m ou a 8 km.

A primeira tentativa buscou a mesma UF e BR, preferiu faixa de km compatível e exigiu proximidade de até **5 km**. Associou **165.924 de 342.624** acidentes no checkpoint completo. A taxa era desigual: em algumas UFs faltavam BRs inteiras no DNIT. Isso nos ensinou que o estudo não cobre automaticamente “todas as rodovias federais do Brasil”. Uma ocorrência sem vínculo deve ficar **fora da população modelável**, não virar um caso negativo.

Depois percebemos que mais de **52 mil** medições DNIT tinham coordenada `(0, 0)`, no oceano perto da África, e que a mesma combinação UF+BR+faixa de km podia aparecer em posições muito distantes entre anos. Tirar a **média** das coordenadas criava um “ponto médio” que podia não estar na rodovia. Trocar pela **mediana** — o valor central ordenado, menos sensível a extremos — melhorou o vínculo para **203.213**, mas não resolveu o problema estrutural: algumas faixas continuavam com posições incoerentes. A [auditoria de coordenadas](execucoes/auditoria_coordenadas_01/resumo.json) quantifica essa dispersão.

A solução foi comparar cada acidente com **medições geográficas individuais**, sem inventar uma localização média para todo o histórico da faixa. O script [vincular_medicoes_dnit.py](scripts/vincular_medicoes_dnit.py) organiza candidatos por pequenas células de busca para não comparar cada acidente com milhões de linhas. Dentro da mesma UF e BR, considera candidatos até 5 km e **prefere a faixa de km que contém o km informado pela PRF**. Essa é uma combinação de evidência administrativa (UF, BR, km) e evidência espacial (GPS), pois qualquer uma sozinha pode falhar.

Na primeira execução desse método, **193.103** acidentes tinham km e GPS compatíveis até 5 km; **16.300** encontravam um ponto próximo apenas pelo GPS. Para o **rótulo positivo** exigimos uma regra mais cuidadosa: km compatível **e até 1 km** de distância. Ela encontrou **171.735 acidentes** no checkpoint PRF inteiro. O limite de 5 km serve para procurar/auditar candidatos; o de 1 km serve para formar positivos mais confiáveis. Ambos são **escolhas metodológicas**, não garantias de associação perfeita. Esses totais foram recalculados na execução 02 após corrigir setembro de 2023.

> **Exemplo de defesa:** “Um acidente na BR-101 pode estar perto de um levantamento da BR-116 num entroncamento. Por isso não bastou pegar o ponto GPS mais próximo: mantivemos UF e BR, conferimos o km e usamos um limite de distância.”

### Etapa 3 — Definir uma unidade espacial que exista ao longo do tempo

Como a faixa quilométrica e suas coordenadas não eram estáveis entre levantamentos, definimos uma **célula geográfica fixa** de `0,05°` em latitude e longitude, combinada com UF e BR. `0,05°` de latitude corresponde a aproximadamente **5,5 km**; a largura em quilômetros da longitude muda conforme a latitude. A célula é uma unidade de análise, não uma afirmação de que a rodovia foi dividida em segmentos físicos exatos de 5 km. Um acidente estritamente vinculado entra na célula da medição DNIT associada.

Para cada **célula-mês**, o alvo é `1` se houver pelo menos um acidente vinculado naquele mês. Se houver três acidentes na mesma célula-mês, o alvo continua `1`; a contagem `3` é preservada para auditoria. Isso explica por que o número de acidentes não é igual ao número de linhas positivas. Uma alternativa seria prever a contagem, mas seria uma pergunta diferente e precisaria lidar melhor com exposição ao tráfego, que não está na base.

```mermaid
flowchart LR
  PRF[PRF: acidente, UF, BR, km, GPS] --> V[Vínculo espacial auditado]
  DNIT[DNIT: ICM, data, UF, BR, km, GPS] --> V
  V --> C[Célula UF + BR + grade GPS]
  C --> T[Uma linha por célula e mês]
  INMET[INMET: chuva e temperatura] --> T
  T --> M[Modelo: escore de risco]
  M --> A[Avaliação em meses posteriores]
```

### Etapa 4 — Não deixar o modelo consultar o futuro

Para um mês a prever, buscamos o **último levantamento real do DNIT em mês anterior**, com idade máxima de **24 meses**. Guardamos a idade da medição como entrada. O ICM de um levantamento feito depois do mês-alvo seria vazamento. Também deixamos de usar as linhas **sintéticas** de 2023, criadas no Colab como média de 2022 e 2024: uma linha “de março de 2023” calculada com 2024 não era uma medição disponível em março de 2023.

Para clima, escolhemos a **estação INMET mais próxima** da célula, limitada a 300 km, e usamos **precipitação e temperatura do mês anterior**. “Mais próxima” é uma aproximação espacial; uma estação a 200 km não descreve exatamente a chuva na rodovia. Usar o mês anterior evita olhar o resultado futuro, mas significa que o modelo **não sabe a previsão meteorológica do mês que virá**. O clima anterior funciona como sinal de contexto temporal, não como previsão de chuva do mês-alvo.

Para histórico, usamos a **contagem de acidentes estritamente vinculados no mês anterior**. Uma contagem dos 12 meses anteriores existia na tabela, mas foi retirada do primeiro modelo: no início de 2021, esses 12 meses não estão completos. Sem um indicador do tempo observado, poderíamos confundir “não houve acidente” com “não temos dados de 2020”.

**Por que 24 meses para o DNIT?** Medições reais são esparsas. A auditoria inicial mostrou que limitar a 12 meses reduziria a cobertura de 557.904 para 463.766 células-mês elegíveis antes da integração climática. Vinte e quatro meses preservam mais locais, mas o ICM pode ficar antigo; por isso registramos sua idade e analisamos separadamente os grupos de 1–12 e 13–24 meses. **Por que 300 km para o INMET?** Para evitar associar uma célula a uma estação extremamente distante, reconhecendo que a rede de estações é desigual. Esses limites devem ser descritos como decisões práticas com limitações, não como valores naturais universais.

O período da tabela começa em **fevereiro de 2021**, pois janeiro não tinha clima do mês anterior no checkpoint, e termina em **agosto de 2025**. O script [construir_base_temporal.py](scripts/construir_base_temporal.py) registra as regras.

### Etapa 5 — Construir a base e tratar ausências sem vazar informação

Na primeira reconstrução, **antes de descobrir o arquivo DNIT de setembro ausente**, a tabela temporal tinha **542.636 células-mês**, das quais **68.791** eram positivas. Antes do treino, removemos **10.052 linhas rotuladas zero** que também tinham acidentes ligados por uma regra espacial menos estrita. Em vez de afirmar que eram negativas seguras ou transformá-las automaticamente em positivas incertas, retiramos esses casos ambíguos. A base preparada da **execução 01** ficou com **532.584 linhas**. Os números finais mudariam após a correção de 2023, descrita adiante.

Havia clima faltante. **Imputar** é preencher um valor ausente por uma regra explícita. Usamos a **mediana do mesmo mês-alvo do ano calculada apenas nas linhas de treino**; por exemplo, a chuva anterior ausente para um alvo em julho recebe a mediana da coluna “chuva do mês anterior” entre as linhas de julho do treino (em geral, leituras de junho). A mesma regra aprendida no treino foi aplicada a 2024 e 2025. As colunas `chuva_imputada` e `temperatura_imputada` avisam ao modelo quando houve preenchimento. Uma alternativa seria buscar outra estação; seria mais complexa e também exigiria validação cuidadosa. A mediana é simples e não cria um valor extremo.

O script [preparar_base_modelo.py](scripts/preparar_base_modelo.py) e o [resumo da base 01](execucoes/base_modelo_01/resumo.json) permitem conferir essa primeira versão. O procedimento de imputação climática foi mantido na execução final. **A base não é uma amostra aleatória de todas as rodovias federais**: entra somente onde há pavimento anterior utilizável, estação INMET suficientemente próxima e possibilidade de construir o rótulo PRF–DNIT.

### Etapa 6 — Treinar uma referência simples antes de tomar decisões maiores

Treinamos duas **regressões logísticas binárias**, com os mesmos períodos e o mesmo alvo. A primeira usa **somente acidentes no mês anterior**. A segunda, chamada **modelo completo**, acrescenta as entradas abaixo. Isso é um teste mais honesto da contribuição conjunta dos novos dados do que comparar somente com um palpite constante. **Não mede separadamente a contribuição causal ou preditiva do pavimento e do clima**: os dois entram juntos no modelo completo.

| Entrada do modelo completo | O que representa | Por que entrou / cuidado |
| --- | --- | --- |
| `icm` | Condição do pavimento da última medição real anterior | Hipótese de associação com acidentes; ICM menor significa condição melhor |
| `icm_idade_meses` | Há quantos meses ocorreu a medição | Um ICM de 23 meses pode ser menos atual que um de 2 meses |
| `log_chuva_anterior` | Chuva do mês anterior transformada | Evita que valores muito altos dominem a escala; não é chuva prevista para o mês-alvo |
| `temperatura_mes_anterior_c` | Temperatura média do mês anterior | Contexto meteorológico anterior |
| `log_acidentes_mes_anterior` | Histórico do mês anterior transformado | Referência local importante; não usa o mês que será previsto |
| `mes_seno`, `mes_cosseno` | Mês do ano representado como ciclo | Dezembro e janeiro ficam próximos, ao contrário dos números 12 e 1 |
| `chuva_imputada`, `temperatura_imputada` | Se o clima foi preenchido | Permite distinguir valor observado de valor estimado |

**`log1p`** é a transformação `log(1 + valor)`. No histórico de acidentes, ela mantém zero como zero e comprime valores altos: passar de 0 para 1 continua importante, mas 20 não precisa pesar vinte vezes mais que 1. **Padronização** significa subtrair a média do treino e dividir pelo desvio típico do treino, deixando entradas de escalas distintas mais comparáveis. Média e desvio foram calculados **só no treino**. A regressão combina as entradas padronizadas com pesos e converte o resultado para 0–1 pela função logística; não precisamos decorar essa função para defender a escolha.

O treino ocorreu em **16 passagens** pelos exemplos, chamadas *épocas*. Em cada grupo pequeno de linhas, os pesos foram ajustados para reduzir o erro; isso se chama **descida de gradiente em minibatches**. Uma penalização pequena contra pesos exagerados, chamada **regularização L2**, ajuda a evitar ajuste excessivo. Os valores de treino foram fixados no script [treinar_referencia.py](scripts/treinar_referencia.py), sem pesquisar variantes olhando 2025. A implementação usa Python padrão para ser reproduzível neste ambiente. Isso não prova que as 16 épocas sejam matematicamente ótimas; o teste posterior é que informa o desempenho fora do treino.

**Por que não reusar a Random Forest antiga?** Seu número vinha da base e da divisão antigas, com os problemas da etapa 1. Reutilizá-lo misturaria dois experimentos. Poderíamos treinar uma nova floresta ou XGBoost com a base corrigida, mas isso aumentaria código, parâmetros a escolher e esforço de explicação. Para concluir uma pergunta mais simples e defensável, comparamos dois modelos do **mesmo tipo**, mudando as entradas. Essa é uma escolha de escopo, não prova de que regressão logística é o melhor algoritmo possível.

Na **primeira base**, ainda incompleta quanto a setembro de 2023, a validação de 2024 deu AP `0,3501` para o histórico e `0,4239` para o completo. A AUC ROC passou de `0,6804` para `0,7111`, mas o Brier do completo ficou ligeiramente pior (`0,09586` contra `0,09579`). Entre os 10% maiores escores, a melhora em positivos capturados foi pequena. Essa foi uma evidência **provisória**, registrada no [resultado 01](execucoes/modelo_referencia_01/resultado.json). Não olhamos 2025 para decidir ajustes.

### Etapa 7 — Encontrar a peça ausente: setembro de 2023 no DNIT

Uma auditoria comparou o arquivo bruto de setembro com o checkpoint de pavimento. O notebook sem “Cópia” registrava **2.342.363** linhas DNIT brutas e o “Cópia”, **2.406.370**. A diferença de **64.007** é exatamente o número de linhas do arquivo de setembro. O arquivo misturava datas escritas como `04/09/2023` e números de série do Excel; convertê-las era necessário, mas o problema principal era que a execução usada para o checkpoint **não incorporava quase todo o arquivo**. Havia **60.798 combinações únicas válidas** de UF, BR, faixa de km e data ausentes do checkpoint.

O script [auditar_dnit_2023.py](scripts/auditar_dnit_2023.py) produziu o [relatório](execucoes/auditoria_dnit_2023_01/resumo.json). Entre as linhas **já existentes** na primeira base, 13.861 estavam em células nas quais uma medição de setembro seria mais recente que a usada. O efeito total ainda podia ser maior, pois o arquivo também trazia novas células. Portanto, não bastava corrigir uma frase no artigo; era preciso **reconstruir a base e retreinar**.

O script [corrigir_dnit_2023.py](scripts/corrigir_dnit_2023.py) preservou o checkpoint antigo e acrescentou **62.136 medições reais** de setembro com campos essenciais e coordenadas plausíveis. Na nova busca espacial foram excluídas **306.980 linhas sintéticas** de 2023 que a execução antiga havia gerado. A publicação de um arquivo em novembro não significa que todas as suas medições tenham ocorrido em novembro: ele contém datas reais de meses anteriores. Para escolher pavimento anterior, importa a **data da medição**, não o nome do arquivo.

### Etapa 8 — Execução 02: refazer vínculo, base, treino e validação

Reexecutamos os scripts com `ACIDENTES_RUN=02`, criando pastas novas e preservando a execução 01. O vínculo final encontrou **193.249** acidentes com UF, BR, km e GPS compatíveis até 5 km; **171.975** também estavam até 1 km e passaram na regra estrita para formar positivos. Esses totais se referem ao checkpoint PRF completo; o recorte da tabela de modelagem usa apenas fevereiro de 2021 a agosto de 2025 e exige mais condições de elegibilidade.

A tabela temporal nova teve **566.782** células-mês e **69.771** positivas. Depois de remover **10.162 zeros ambíguos** e preencher o clima faltante com regras calculadas no treino, a base final ficou com **556.620 linhas**. Nenhuma linha positiva foi removida nessa limpeza. Os relatórios são [base temporal 02](execucoes/base_temporal_02/resumo.json) e [base preparada 02](execucoes/base_modelo_02/resumo.json).

| Parte da base final | Período | Células-mês | Positivas | Uso |
| --- | --- | ---: | ---: | --- |
| Treino | fev/2021–dez/2023 | 304.917 | 39.373 | Ajustar pesos, médias e medianas |
| Validação | jan–dez/2024 | 148.532 | 18.501 | Comparar métodos e definir comunicação |
| Teste | jan–ago/2025 | 103.171 | 11.897 | Conferir o resultado após congelar decisões |

Foram conferidos: nenhuma célula-mês repetida, cada linha no conjunto temporal correto, nenhum clima ausente depois da preparação e ICM com idade de 1 a 24 meses. No treino final, a **prevalência** foi `39.373 / 304.917 ≈ 12,91%`; em 2024 foi `18.501 / 148.532 ≈ 12,46%`.

| Validação em 2024 | Só histórico | Modelo completo | Como ler |
| --- | ---: | ---: | --- |
| AP, **maior melhor** | 0,3463 | **0,4251** | Melhor lista geral dos positivos |
| AUC ROC, **maior melhor** | 0,6835 | **0,7267** | Melhor ordenação de pares positivo–negativo |
| Brier, **menor melhor** | 0,09033 | **0,09019** | Diferença numérica pequena |
| Positivos no topo de 10% | ≈ 6.968 | ≈ 6.993 | Ganho de apenas ≈ 25 nesse recorte |

A AP de uma referência sem informação em 2024 é próxima da prevalência, `0,1246`. O modelo completo foi melhor que essa referência e que o histórico, mas **a diferença no topo de 10% continuou modesta**. O [resultado da validação 02](execucoes/modelo_referencia_02/resultado.json) preserva pesos e métricas. Não compare `0,4239` da execução 01 diretamente com `0,4251` da 02 como “melhoria do algoritmo”: a população e alguns rótulos mudaram. Compare modelos **dentro da mesma execução**.

![Barras de AP dos dois modelos na validação e no teste](guia_figuras/ap_validacao_teste.svg)

*Leitura do gráfico:* a AP compara a qualidade da ordenação. Barras maiores são melhores. O gráfico usa a mesma base para os dois modelos em cada período; 2025 foi avaliado somente após congelar as escolhas.

### Etapa 9 — Perguntar se a melhora aparece em grupos diferentes

**Robustez** significa verificar se uma conclusão depende de um único recorte. Usamos somente a validação de 2024 e comparamos os dois modelos por UF, pela idade do ICM, por trimestre e conforme o clima tivesse sido observado ou preenchido. O [relatório por grupo](execucoes/robustez_2024_02/por_grupo.csv) registra as métricas. A AP do modelo completo foi maior nas **27 UFs**, nos quatro trimestres e nos dois grupos de idade do ICM. Porém, AM, AP, RR e SP tinham **menos de 100 linhas positivas** cada; em RR havia apenas **uma**. Uma métrica calculada sobre tão poucos positivos pode oscilar muito.

Entre as **23 UFs com pelo menos 100 positivos**, o ganho de AP variou de `0,034` a `0,106`. Isso apoia a melhora de ordenação, mas não significa que todas as outras medidas melhoraram: o Brier piorou em **7** dessas UFs e a captura de positivos no **topo de 10%** piorou em **13**. Portanto, a frase correta é **“o modelo completo melhorou a ordenação geral na base avaliada”**, não “o modelo sempre melhora os alertas de cada estado”. A cobertura desigual do DNIT ajuda a explicar por que não se deve generalizar automaticamente.

Também testamos uma pequena sobreposição entre os dois arquivos de 2023. **387** linhas brutas de setembro repetiam a mesma UF, BR, faixa de km e data presentes no checkpoint. Se elas fossem removidas, a mediana do ICM mudaria em **24 células**; na base usada, isso atingiria **70 linhas de treino** e **29 de validação**. Recalculando somente os escores dessas linhas de validação com os pesos congelados, a AP mudaria de `0,42511427` para `0,42511454`, uma diferença desprezível. Essa análise **não retreinou** o modelo nem refez os vínculos; mostra apenas que essa duplicação específica não explica o ganho global.

### Etapa 10 — Verificar calibração e decidir como comunicar o escore

Depois de ver que a ordenação melhorou, fizemos outra pergunta: **o número do modelo pode ser lido literalmente como chance?** Em 2024, o modelo completo deu escore médio de **13,20%**, enquanto a frequência positiva observada foi **12,46%**. Na faixa de maior escore, previu em média **49,94%** e a frequência observada foi **47,08%**. A diferença muda bastante por UF: no RJ, a média prevista foi 20,5% e a observada 33,6%; no AC, 10,9% prevista e 5,3% observada. Isso é **descalibração**: o modelo pode ordenar utilmente sem fornecer um percentual exato em toda UF. O [relatório de calibração](execucoes/calibracao_2024_02/resumo.json) guarda as contas.

Por esse motivo, o produto final foi descrito como **pontuação de risco**. Para torná-lo comunicável, usamos a distribuição de escores de 2024: metade inferior = faixa baixa; os próximos 40% = intermediária; os 10% superiores = alta. Os limites numéricos do **escore** ficaram em `0,0879719634` e `0,3217546688`. Esses valores **não são limites oficiais de segurança viária**; são cortes descritivos escolhidos em 2024. Naquele ano as frequências observadas foram 6,60%, 11,13% e 47,08% nas faixas baixa, intermediária e alta.

### Etapa 11 — Congelar o protocolo antes de abrir 2025

Uma avaliação honesta exige que não escolhamos depois do teste apenas o resultado que ficou bonito. O [protocolo congelado](execucoes/protocolo_teste_2025_02.json) guardou: o modelo completo como candidato, o histórico como comparação, AP como **métrica principal**, AUC ROC/Brier/prevalência/frequências por faixa como secundárias e os dois limites de faixa escolhidos em 2024. Guardou também **hashes SHA-256** dos arquivos de modelo, calibração e base; o script de teste falha se algum deles tiver mudado. O protocolo determinou relatar todos os resultados, mesmo se o modelo completo perdesse. Nenhum peso ou limite foi reajustado depois de olhar 2025.

### Etapa 12 — Teste temporal final: janeiro a agosto de 2025

O script [avaliar_teste_2025.py](scripts/avaliar_teste_2025.py) conferiu os hashes e pontuou as **103.171 células-mês** reservadas; **11.897** tinham rótulo positivo, prevalência de **11,53%**. O [resultado completo](execucoes/teste_2025_02/resultado.json) contém as métricas. Os pesos dos modelos eram os mesmos treinados em 2021–2023; 2024 serviu para decidir a apresentação; 2025 apenas para testar.

| Métrica no teste 2025 | Só histórico | Modelo completo | Conclusão permitida |
| --- | ---: | ---: | --- |
| AP, maior melhor | 0,3330 | **0,4099** | Melhora na métrica principal de ordenação dos positivos |
| AUC ROC, maior melhor | 0,6802 | **0,7254** | Melhora na ordenação de pares positivo–negativo |
| Brier, menor melhor | 0,084929 | 0,084908 | Praticamente igual; não anunciar grande ganho de calibração |
| Positivos no topo exato de 10% | ≈ 4.598 | ≈ 4.604 | Ganho de cerca de **6** nesse corte específico |

A AP `0,4099` não significa “40,99% dos acidentes previstos corretamente” nem “40,99% de chance de acidente”. É um resumo da **ordenação em vários limiares**. O desempenho dos dois modelos foi medido nas **mesmas linhas de 2025**, por isso a comparação é válida. A AP de uma lista sem informação ficaria próxima da prevalência, `0,1153`.

Os limites de faixa definidos em 2024 foram aplicados **sem mudança** em 2025:

| Faixa | Células-mês | Positivas | Frequência observada | Parte de todos os positivos |
| --- | ---: | ---: | ---: | ---: |
| Baixa | 45.641 | 2.802 | **6,14%** | 23,55% |
| Intermediária | 47.484 | 4.582 | **9,65%** | 38,51% |
| Alta | 10.046 | 4.513 | **44,92%** | 37,93% |

![Comparação das frequências observadas nas faixas de risco em 2024 e 2025](guia_figuras/frequencia_por_faixa.svg)

*Leitura do gráfico:* a faixa alta continuou com frequência maior no período novo. Como os cortes de escore ficaram fixos, as proporções de linhas em cada faixa não precisam repetir exatamente 50%/40%/10% em 2025. A faixa alta de 2025 ficou com cerca de **9,7% das linhas** e **37,9% dos positivos**. Seu escore médio foi 49,35%, enquanto a frequência observada foi 44,92%: mais um motivo para falar em **pontuação**, não chance exata.

**Decisão final:** escolher o **modelo logístico completo como pontuador de risco**, pois ele superou a referência simples na AP principal e na AUC do teste temporal. O ganho no Brier e no topo de 10% foi pequeno; isso limita aplicações de alerta com capacidade fixa. Os parâmetros, o preparo necessário, os resultados e as limitações estão no [artefato final](execucoes/modelo_final_02.json). **Não houve Random Forest final, três classes treinadas ou limiar operacional validado.**

## 3. Por que fizemos assim? Alternativas reais e o que ainda não sabemos

Esta tabela não diz que a escolha final é a única correta. Ela mostra **qual problema levou à escolha**, a alternativa possível e o custo da alternativa. Saber isso costuma dar mais segurança na defesa do que memorizar uma métrica.

| Pergunta | Escolha final e motivo | Outra opção possível | O que não foi demonstrado |
| --- | --- | --- | --- |
| O que prever? | **Houve ≥1 acidente vinculado no mês?** Duas classes fáceis de definir e explicar. | Três classes de frequência ou número exato de acidentes. | Não mostramos qual método seria melhor para contagem; sem volume de tráfego, comparar contagens de locais com fluxos diferentes é delicado. |
| Como localizar acidente e pavimento? | Mesma UF/BR, faixa de km compatível e GPS próximo. As fontes não têm identificador comum. | Só km ou só GPS. | Nenhum vínculo espacial é infalível; GPS e marcos podem ter erro. |
| Por que busca até 5 km e rótulo até 1 km? | 5 km amplia a auditoria; 1 km exige mais certeza para o positivo. | Um único limite para tudo. | O efeito de variar sistematicamente esses limites no **modelo final** não foi medido. |
| Por que célula de 0,05°? | Mantém uma área identificável entre anos quando a localização das faixas de km oscila. | Faixa de 1 km do DNIT. | A célula não equivale a um trecho rodoviário físico exato. |
| Por que ICM real anterior de até 24 meses? | Evita medições futuras e preserva cobertura em um levantamento esparso. | Usar só até 12 meses ou imputar meses ausentes com valores futuros. | Um ICM antigo pode não refletir o estado atual; o modelo final não foi retreinado só com até 12 meses. |
| Por que clima do mês anterior? | A informação já existiria antes do mês-alvo. | Clima do próprio mês ou previsão meteorológica para o próximo mês. | O clima anterior não informa exatamente a chuva que ocorrerá durante o mês previsto. |
| Por que estação até 300 km? | Evita associar uma rodovia a clima absurdamente distante sem excluir toda região pouco instrumentada. | Limite mais curto, várias estações ou interpolação espacial. | Não medimos a melhor distância para cada região; 300 km ainda pode ser grande. |
| Por que mediana para clima ausente? | Regra simples, menos influenciada por extremos, calculada só no treino. | Outra estação, interpolação ou modelo de imputação. | Um valor preenchido não recupera o clima verdadeiro; faltantes podem não ser aleatórios. |
| Por que divisão cronológica? | Simula aprender do passado e avaliar em meses posteriores. | Sorteio aleatório. | O teste de meses futuros não prova desempenho em **rodovias nunca vistas**; as mesmas células podem reaparecer. |
| Por que duas regressões logísticas? | Compara o histórico com histórico+pavimento+clima usando um algoritmo simples e reproduzível. | Random Forest, XGBoost, LightGBM ou rede neural. | Não demonstramos que a logística seja o melhor algoritmo possível. |
| Por que não dar peso extra aos positivos? | A primeira comparação usou probabilidades sem ponderação artificial e prevalência próxima de 13% no treino. | `class_weight='balanced'` ou reamostragem. | Não testamos se ponderação ajudaria AP; ela também pode exigir nova calibração. |
| Por que AP como medida principal? | Foca na ordenação dos positivos em uma base com muitos zeros. | Só acurácia, só AUC ROC ou F1 em um limiar. | AP não descreve sozinha a precisão de uma ação operacional com capacidade fixa. |
| Por que não escolher limiar por F1? | O produto final é **pontuação**, sem decisão real de fiscalização. Limites de faixa foram fixados antes de 2025. | Otimizar F1 na validação se houver custo de alertas e objetivo operacional definido. | Não existe custo de falso alerta ou de acidente perdido informado pelo órgão gestor para defender um limiar de ação. |

### O que as entradas adicionais realmente demonstraram?

A comparação **completo versus só histórico** mostra que o **conjunto** de entradas extras se associou a melhor ordenação no teste temporal. Ela **não isola** quanto desse ganho vem do ICM, quanto vem do clima, quanto vem do mês do ano ou da idade do ICM. Para atribuições preditivas separadas seria necessário treinar e validar modelos adicionais, por exemplo histórico+pavimento e histórico+clima, mantendo o mesmo protocolo. Para afirmar **causalidade**, isso ainda não bastaria: seriam necessários controles e desenho de pesquisa apropriados. Portanto, a frase “pavimento e clima causaram a melhora” é forte demais. A frase defensável é: **“o modelo que incluiu essas informações, em conjunto, ordenou melhor os casos do que o modelo só com histórico nesta base e neste teste.”**

## 4. Limites do estudo: o que dizer antes que a banca pergunte

1. **População restrita.** O modelo cobre células com medição DNIT utilizável, estação INMET a até 300 km e rótulo PRF associável pela regra espacial. A cobertura é desigual por UF e BR; SP teve poucos positivos na validação regional. O resultado não descreve toda a malha federal pavimentada, muito menos todas as vias do Brasil.
2. **Rótulo imperfeito.** `0` significa ausência de acidente **estritamente vinculado**, não certeza de ausência real. Acidentes sem vínculo ficam de fora do alvo; 10.162 zeros ambíguos foram retirados da base final, mas outros erros de registro ou localização podem permanecer.
3. **Observações não independentes.** A mesma célula pode aparecer em muitos meses. A separação temporal reduz vazamento do resultado futuro, mas não é teste de generalização para locais inteiramente novos.
4. **Mapeamento retrospectivo.** O vínculo espacial entre PRF e DNIT usou o conjunto de medições geográficas disponível no projeto, inclusive levantamentos de anos posteriores, para localizar retrospectivamente acidentes. As **entradas temporais do modelo** usam somente pavimento e clima anteriores; mesmo assim, o experimento não comprova que toda a infraestrutura de mapeamento estaria disponível exatamente do mesmo modo em uma operação ao vivo.
5. **Clima anterior e medição antiga.** Chuva/temperatura do mês anterior não são previsão do clima do mês-alvo; o ICM pode ter até 24 meses. Esses sinais podem capturar padrões de local e estação do ano, mas não substituem informação atual de tráfego ou previsão meteorológica.
6. **Exposição não observada.** Não temos volume de veículos, velocidade, comportamento de condutores, geometria detalhada nem todas as intervenções na via. Mais acidentes podem refletir simplesmente mais veículos circulando. Não afirmamos que ICM ou chuva **causem** os acidentes observados.
7. **Probabilidades variam por UF.** O escore separa faixas, mas a calibração não é uniforme. A melhora de AP não se traduz em melhora consistente da seleção dos 10% maiores escores em cada UF. O produto é um **apoio à análise**, não uma ordem automática de fiscalização ou manutenção.
8. **Um único período final.** O teste cobre apenas janeiro–agosto de 2025. O desempenho após agosto de 2025 ou sob mudanças de coleta e clima ainda não foi medido. Também não foi feita uma busca extensa de hiperparâmetros nem comparação final com florestas/boosting.

## 5. O que o artigo acadêmico precisará mudar

Este guia não edita o PDF anterior. A revisão do artigo deve partir das evidências da execução 02, sem reaproveitar gráficos e métricas incompatíveis:

| Trecho do artigo antigo | Correção necessária |
| --- | --- |
| Resumo e metodologia falam em três classes por quartis | Descrever alvo **binário** `teve_acidente`; as três faixas são descrições posteriores do escore, não classes de treino. |
| Unidade “UF + BR + faixa de km + mês” | Atualizar para **UF + BR + célula geográfica de 0,05° + mês**; explicar o vínculo PRF–DNIT por km e GPS. |
| Janeiro de 2021 como início analítico | Modelo começa em **fevereiro de 2021** por exigir clima do mês anterior. |
| Imputação de ICM em dez meses de 2023 com média de 2022/2024 | Explicar a auditoria do arquivo de setembro, a correção da fonte e o uso de **última medição real anterior** até 24 meses; linhas sintéticas não são preditores do modelo final. |
| Clima ainda “em processamento” e clima do próprio mês | Descrever INMET já integrado, estação mais próxima até 300 km, **chuva e temperatura do mês anterior**, faltantes preenchidos pela mediana do treino. |
| Random Forest, XGBoost, LightGBM e K-Means como modelos comparados | Separar **plano histórico** de execução final: foram comparadas **duas regressões logísticas** na base corrigida. Não alegar treino final de métodos não executados. |
| Divisão cronológica prometida, mas número antigo de split aleatório | Relatar treino 2021–2023, validação 2024 e teste 2025, sem misturar resultados do Colab antigo. |
| AUC `0,7629`, F1 `0,210`, limiar `0,130` e Figura 8 antigos | Esses números pertencem à execução histórica com base problemática. Substituir por AP/AUC/Brier e faixas **da execução 02**; explicar que não há limiar operacional final. |
| Figuras com setembro–dezembro de 2025 | Corrigir ou retirar os pontos fora do recorte janeiro–agosto de 2025. |
| Interpretação ou nome do ICM | Seguir o dicionário DNIT: ICM menor = condição melhor; não tratar importância/coeficiente como efeito causal. |
| Conclusão sobre “Brasil” em geral | Restringir à população coberta pelas três fontes e pela regra de associação; expor cobertura desigual, rótulo imperfeito, falta de tráfego e calibração regional. |

## 6. Mapa dos arquivos: onde conferir cada afirmação

| Etapa | Código | Evidência gerada |
| --- | --- | --- |
| Inventário dos materiais | [inventariar.py](scripts/inventariar.py) | [inventário](auditoria/inventario.json) |
| Auditorias de vínculo iniciais | [vincular_prf_dnit.py](scripts/vincular_prf_dnit.py), [auditar_coordenadas_dnit.py](scripts/auditar_coordenadas_dnit.py) | [vínculo 01](execucoes/auditoria_vinculo_01/resumo.json), [coordenadas](execucoes/auditoria_coordenadas_01/resumo.json) |
| Vínculo com medições individuais | [vincular_medicoes_dnit.py](scripts/vincular_medicoes_dnit.py) | [vínculo final 02](execucoes/auditoria_medicoes_02/resumo.json) |
| Base temporal e limpeza | [construir_base_temporal.py](scripts/construir_base_temporal.py), [preparar_base_modelo.py](scripts/preparar_base_modelo.py) | [base temporal 02](execucoes/base_temporal_02/resumo.json), [base preparada 02](execucoes/base_modelo_02/resumo.json) |
| Investigação e correção de 2023 | [auditar_dnit_2023.py](scripts/auditar_dnit_2023.py), [corrigir_dnit_2023.py](scripts/corrigir_dnit_2023.py) | [auditoria](execucoes/auditoria_dnit_2023_01/resumo.json), [correção](execucoes/dnit_corrigido_2023_02/resumo.json) |
| Treino e validação | [treinar_referencia.py](scripts/treinar_referencia.py) | [modelos 02](execucoes/modelo_referencia_02/resultado.json) |
| Robustez e calibração | [avaliar_robustez_2024.py](scripts/avaliar_robustez_2024.py), [avaliar_calibracao_2024.py](scripts/avaliar_calibracao_2024.py) | [robustez](execucoes/robustez_2024_02/resumo.json), [calibração](execucoes/calibracao_2024_02/resumo.json) |
| Protocolo, teste e modelo final | [avaliar_teste_2025.py](scripts/avaliar_teste_2025.py) | [protocolo](execucoes/protocolo_teste_2025_02.json), [teste](execucoes/teste_2025_02/resultado.json), [modelo final](execucoes/modelo_final_02.json) |

Para entender sem mexer nos dados, leia primeiro os **resumos JSON** (relatórios em texto estruturado) dessa tabela. Os CSVs de base são grandes e não precisam ser abertos integralmente para estudar a metodologia. O gerador dos dois gráficos didáticos está em [gerar_graficos_guia.py](scripts/gerar_graficos_guia.py).

## 7. Roteiro de defesa oral: uma história que você consegue contar

O texto abaixo é um **roteiro de fala**, não uma obrigação de decorar palavra por palavra. Em uma apresentação de 8–10 minutos, use uma ideia central por slide. Mostre apenas números que consegue explicar; deixe os relatórios completos disponíveis para perguntas.

| Tópico/slide | Tempo aproximado | Fala sugerida |
| --- | ---: | --- |
| 1. Problema e objetivo | 1 min | “Queríamos saber se dados públicos de acidentes, pavimento e clima ajudariam a identificar células de rodovias e meses com maior ocorrência registrada. Nosso objetivo final foi **ordenar risco**, não provar a causa dos acidentes.” |
| 2. Fontes e unidade | 1 min | “A PRF fornece acidentes; o DNIT, medições de condição da via; o INMET, chuva e temperatura. Como as bases têm escalas diferentes, construímos uma linha para cada UF, BR, célula geográfica e mês. O resultado observado é se houve ao menos um acidente PRF vinculado naquela linha.” |
| 3. O problema da ligação | 1 min | “O Colab antigo ligava parte dos registros de forma incorreta e chegou a perder os positivos de 2025 na base salva. Auditamos UF, rodovia, km e coordenadas. Coordenadas zeradas e instabilidade das faixas impediram usar um ponto médio; passamos a comparar medições individuais. Para o rótulo positivo exigimos km compatível e GPS até 1 km.” |
| 4. Informação disponível no tempo | 1 min | “Para prever um mês, usamos ICM de medição real anterior, até 24 meses; clima e acidentes do mês anterior. Dividimos cronologicamente: 2021–2023 para treino, 2024 para validar e 2025 para testar. Isso reduz o risco de ensinar ao modelo uma informação que só existiria no futuro.” |
| 5. Modelo e comparação justa | 1 min | “A regressão logística é um classificador binário: calcula um escore entre 0 e 1 para ‘houve ao menos um acidente vinculado’. Treinamos uma versão só com histórico anterior e outra com histórico, pavimento e clima. Assim medimos se as novas fontes acrescentam algo ao histórico, na mesma base.” |
| 6. Correção de setembro de 2023 | 1 min | “Encontramos 64.007 linhas em um arquivo do DNIT que não estavam representadas no checkpoint usado. Acrescentamos as medições válidas, removemos linhas sintéticas da busca espacial, reconstruímos a base e repetimos o treino. Isso mostra por que não seria correto reaproveitar resultados antigos.” |
| 7. Resultado e leitura das métricas | 1–1,5 min | “No teste reservado de 2025, a AP foi de 0,333 no histórico e 0,410 no completo; a AUC ROC foi de 0,680 para 0,725. A AP avalia a lista dos casos positivos e foi nossa medida principal. O Brier quase não mudou, então o ganho principal foi na **ordenação**, não na precisão exata das probabilidades.” |
| 8. Faixas, limites e conclusão | 1–1,5 min | “Os cortes escolhidos em 2024 mantiveram separação em 2025: a faixa baixa teve 6,14% de positivos e a alta 44,92%. Mas a cobertura das bases é desigual e o zero pode ocultar acidentes não vinculados. Não concluímos que pavimento e clima causem acidentes; concluímos que o modelo com essas entradas em conjunto ordenou melhor os casos cobertos do que o histórico sozinho.” |

### Versão de 45 segundos para começar ou responder “qual foi o resultado?”

> “Construímos uma base mensal que cruza acidentes da PRF, condição do pavimento do DNIT e clima do INMET por localização. Corrigimos erros de vínculo e evitamos usar medições futuras. O alvo final é binário: houve ou não ao menos um acidente PRF vinculado naquela célula da rodovia e naquele mês. Treinamos em 2021–2023, validamos em 2024 e reservamos 2025. No teste de 2025, o modelo com histórico, pavimento e clima teve AP 0,410, contra 0,333 do histórico sozinho. Isso melhora a ordenação dos casos na população coberta, mas não prova causalidade nem fornece uma chance exata para cada trecho.”

### Cinco âncoras para não se perder na fala

1. **Alvo:** “ao menos um acidente vinculado por célula-mês”, `0` ou `1`.
2. **Tempo:** treino até 2023; validação em 2024; teste reservado em 2025.
3. **Comparação:** histórico sozinho versus histórico + ICM + clima anterior + contexto temporal.
4. **Resultado principal:** AP `0,333 → 0,410` no teste de 2025; melhora de **ordenação**.
5. **Limite:** cobertura seletiva, rótulo imperfeito, sem causalidade nem chance individual exata.

## 8. Perguntas prováveis e respostas honestas

**1. O trabalho é regressão ou classificação? Por que “regressão logística”?**  
É **classificação binária**, porque a resposta observada é `0` ou `1`. “Regressão logística” é o nome do algoritmo escolhido para calcular um escore de classe positiva. Não estamos prevendo o número exato de acidentes.

**2. O que exatamente é uma observação?**  
Uma linha é uma **célula-mês**: UF + BR + grade geográfica de 0,05° + mês. Se três acidentes vinculados ocorrerem nessa combinação, o rótulo continua `1`.

**3. Por que não usar a faixa de km como unidade final?**  
A mesma UF/BR/faixa podia ter coordenadas muito divergentes entre levantamentos. A grade geográfica fixa fornece uma localização mais estável para acompanhar os meses, embora não represente um trecho físico perfeito.

**4. Como PRF e DNIT foram ligados?**  
Buscamos medições da mesma UF e BR, com GPS próximo, preferindo a faixa que contém o km informado. O positivo final exige km compatível e distância até 1 km. Isso reduz vínculos incertos, mas também restringe a população estudada.

**5. Por que 5 km na busca e 1 km no rótulo?**  
Até 5 km serviu para auditar candidatos e entender cobertura; para chamar um acidente de positivo usamos o limite mais restritivo de 1 km, junto com o km compatível. São escolhas práticas, não distâncias comprovadas como ideais em todo lugar.

**6. Um `0` significa que não houve acidente?**  
Significa que **não identificamos acidente PRF pela regra estrita naquela célula-mês**. Um acidente real pode faltar na PRF ou não ter sido vinculado. Por isso retiramos zeros que recebiam vínculos menos estritos e descrevemos o restante como rótulo imperfeito.

**7. Por que o ICM menor é melhor?**  
É a direção indicada no dicionário do DNIT: ICM abaixo de 30 é condição “boa”; faixas maiores representam condição pior. O gráfico antigo que tratou ICM alto como melhor precisa ser corrigido. O modelo não prova que a variação do ICM cause a variação dos acidentes.

**8. Se o projeto fala de clima, por que não usou a chuva do próprio mês?**  
Ao iniciar o mês-alvo, sua chuva observada ainda não existe. Usamos o mês anterior para evitar consultar o futuro. Isso limita o alcance: o modelo não substitui uma previsão meteorológica operacional.

**9. Por que não usaram as linhas de ICM “preenchidas” de 2023?**  
Elas foram calculadas a partir de 2022 e **2024**. Usá-las como se fossem medições reais disponíveis em 2023 vazaria informação futura. O modelo usa somente o último levantamento real anterior, até 24 meses.

**10. Por que corrigir setembro de 2023 mudou o estudo?**  
O arquivo tinha 64.007 linhas brutas e a maior parte não estava no checkpoint que alimentava a primeira reconstrução. Incorporamos 62.136 medições válidas com GPS, refizemos os vínculos, a base e o treino. Sem isso, o modelo usaria pavimento mais antigo em várias células e perderia cobertura.

**11. Por que a divisão não foi aleatória?**  
Queremos testar previsão de meses posteriores. Misturar meses aleatoriamente põe observações futuras no treino e não representa essa situação. A divisão cronológica é mais fiel ao uso pretendido, embora as mesmas localidades possam aparecer em vários períodos.

**12. Por que comparar com o histórico sozinho?**  
Um local com acidentes recentes já tem informação útil. Se o modelo completo não superasse essa referência simples nas **mesmas linhas**, a adição de pavimento e clima teria pouca justificativa preditiva.

**13. Por que AP, e não apenas acurácia?**  
Só 11,53% das linhas do teste são positivas. Dizer sempre “não” teria 88,47% de acurácia sem encontrar nenhum positivo. AP avalia a qualidade da lista dos positivos ao variar o corte; por isso foi a medida principal.

**14. O que significa AUC ROC de 0,725?**  
Ao sortear um caso positivo e um negativo do teste, o modelo completo dá escore maior ao positivo em aproximadamente 72,5% dos pares, considerando empates. Não significa que “acertou 72,5% dos acidentes” nem que a chance individual seja 72,5%.

**15. O que são precisão, recall e F1? Por que não foram o resultado principal?**  
Precisão é a parcela de alertas que são positivos; recall é a parcela dos positivos capturada; F1 combina as duas. Todas dependem de um **limiar de alerta**. Não havia custo operacional definido para escolher esse corte. Exemplificamos com a faixa alta, mas julgamos o modelo principalmente pela AP em todos os cortes.

**16. Por que não mantiveram o Random Forest que tinha AUC 0,7629?**  
O `0,7629` veio de uma base e de um teste antigos com problemas identificados; não é comparável à AUC `0,725` da execução final. O projeto corrigido escolheu um modelo mais simples e uma comparação justa. Não afirmamos que a regressão logística ganharia de uma floresta **retreinada na mesma base**.

**17. O modelo prova que pavimento ruim ou chuva causam acidentes?**  
Não. Volume de tráfego, comportamento, velocidade e outros fatores não foram controlados. A comparação mostra apenas que as entradas adicionais **em conjunto** ajudaram a ordenar os rótulos na população estudada. Nem separa a contribuição isolada de pavimento e clima.

**18. Por que chamam de pontuação se regressão logística gera probabilidade?**  
O algoritmo devolve um número com forma de probabilidade, mas o grupo de casos com certo número nem sempre teve a mesma frequência observada, principalmente entre UFs. Como a **calibração** variou, usamos o número para ordenar risco e reportamos frequências agregadas das faixas, sem prometer chance exata para cada trecho.

**19. O que significa AP `0,410` no teste?**  
É a precisão média ao percorrer a lista ordenada, somando o desempenho nos pontos em que encontramos positivos. É melhor que `0,333` da referência de histórico e que a prevalência `0,115`, mas não é “41% dos acidentes previstos corretamente”.

**20. A faixa alta encontra todos os acidentes?**  
Não. Em 2025 ela continha 4.513 de 11.897 positivos, ou **37,93%**. Havia **7.384** positivos fora dela. A faixa só descreve uma priorização possível, não uma garantia de proteção.

**21. O resultado vale para uma BR ou UF não coberta pelo DNIT?**  
Não há evidência para isso. O teste avalia meses futuros **na população coberta e vinculável**; a cobertura é desigual e algumas UFs tinham poucos positivos. Não generalizamos para toda a malha federal ou para rodovias nunca vistas.

**22. Se a banca pedir outra métrica, podemos escolhê-la agora?**  
Podemos **relatar métricas adicionais como exploração**, deixando claro que AP era a medida principal definida antes do teste. Não devemos mudar a conclusão central ou ajustar os pesos/limites porque um novo número em 2025 ficou mais favorável.

**23. O que ainda falta para implantar o modelo?**  
Uma implementação operacional teria de atualizar dados em tempo útil, garantir o mapeamento espacial, medir cobertura por região, monitorar calibração, definir o custo de alertas e validar o processo com gestores. Este trabalho é uma **avaliação retrospectiva de pesquisa**, não um sistema de fiscalização implantado.

### Autoteste rápido antes de apresentar

Tente responder sem olhar acima; depois confira as respostas na própria frase:

1. Se há dois acidentes na mesma célula-mês, o alvo é **1**, pois pergunta se ocorreu *ao menos um*.
2. Para prever maio, chuva de **abril** é entrada permitida; chuva observada de **maio** não estava disponível no início do mês.
3. Em uma base com 11,53% de positivos, sempre prever zero dá **88,47% de acurácia**, mas **recall zero**.
4. AP maior no teste significa **melhor ordenação geral dos positivos**, não efeito causal.
5. Um escore 0,40 para uma célula **não garante 40% de chance exata**, pois a calibração variou.
6. O número antigo de AUC da floresta **não é comparável** ao teste final, porque base e avaliação mudaram.






