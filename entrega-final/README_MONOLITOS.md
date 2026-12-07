# Código para apresentação na IDE

Os dois arquivos abaixo reúnem os scripts usados no projeto em blocos nomeados `etapa_...`. Cada bloco contém o código do script original, com duas adaptações mecânicas: o gatilho `if __name__ == '__main__'` passou a ser controlado pelo menu final do monólito, e as poucas funções antes importadas de outros scripts são passadas entre etapas. As constantes, fórmulas, regras, parâmetros e operações de escrita dos scripts foram preservados. O uso de uma função por etapa evita colisões entre nomes como `ROOT`, `OUT` e `main`.

- `scripts/monolito_fluxo_final.py`: reconstrução 02, modelos e teste final.
- `scripts/monolito_auditorias.py`: investigação histórica, execução 01 e correção de 2023.

## Execução

Na raiz do projeto:

```bash
python3 projeto_revisado/scripts/monolito_fluxo_final.py --etapa treinar_referencia
python3 projeto_revisado/scripts/monolito_fluxo_final.py --todas
python3 projeto_revisado/scripts/monolito_auditorias.py --etapa auditar_dnit_2023
python3 projeto_revisado/scripts/monolito_auditorias.py --todas
```

`--etapa` executa apenas o bloco escolhido, pressupondo que seus arquivos de entrada já existam. `--todas` percorre a ordem completa. As saídas vão para `projeto_revisado/execucoes/`, exceto o inventário, que vai para `projeto_revisado/auditoria/`. A reexecução substitui relatórios e CSVs das respectivas pastas; por isso, para apresentar na IDE, é possível navegar e explicar o código sem acionar `--todas` ao vivo. O fluxo final sempre usa `ACIDENTES_RUN=02`; a reconstrução histórica usa `01` quando necessário.

## Ordem para explicar na IDE

### Fluxo final

| Etapa | Entrada principal | Regra ou algoritmo | Saída principal |
|---|---|---|---|
| `corrigir_dnit_2023` | checkpoint DNIT e arquivo bruto de setembro de 2023 | valida campos e GPS; acrescenta medições reais | `dnit_corrigido_2023_02/dnit_2021_2025.csv` |
| `vincular_medicoes_dnit` | PRF e DNIT corrigido | busca por grade de 0,01 grau, distância de Haversine, mesma UF/BR e prioridade ao km compatível | `auditoria_medicoes_02/vinculos.csv` |
| `construir_base_temporal` | vínculos, DNIT e INMET | célula de 0,05 grau; última medição real anterior em até 24 meses; clima e acidentes anteriores | `base_temporal_02/celula_mes.csv` |
| `preparar_base_modelo` | base temporal e vínculos | remove zeros ambíguos; imputa clima por mediana ajustada no treino; separa períodos | `base_modelo_02/dados.csv` |
| `treinar_referencia` | base preparada | duas regressões logísticas, 16 épocas, minilotes de 1.024, taxa de aprendizado decrescente e L2 | `modelo_referencia_02/resultado.json` |
| `avaliar_robustez_2024` | modelo e validação | calcula métricas por grupos e sensibilidade a duplicatas | `robustez_2024_02/resumo.json` |
| `avaliar_calibracao_2024` | modelo e validação | compara escore médio à frequência observada; fixa percentis 50 e 90 | `calibracao_2024_02/resumo.json` |
| `avaliar_teste_2025` | protocolo congelado, modelo e teste | confere SHA-256; aplica pesos sem novo treino; calcula métricas e faixas | `teste_2025_02/resultado.json` |

**Dois tamanhos de grade:** 0,01 grau é um índice para acelerar a busca espacial no vínculo; 0,05 grau define a unidade de análise do modelo. **Dois limites espaciais:** a busca admite candidatos até 5 km; o rótulo positivo exige também km compatível e até 1 km.

### Auditorias e correções

A sequência do segundo arquivo é: inventário; primeira forma de vínculo PRF–DNIT; diagnóstico de cobertura; exame de amostras; auditoria das coordenadas; vínculo com medições individuais na execução 01; avaliação da unidade temporal; construção e preparação da base 01; auditoria da cobertura da base; investigação do arquivo DNIT de setembro de 2023. Esses resultados mostram por que o fluxo final precisou ser reconstruído. **Não misture métricas da execução 01 com o teste final da 02.**

O arquivo histórico `auditoria_vinculo_01` permanece no projeto como evidência antiga, mas o código-fonte dessa versão anterior do vínculo não está presente entre os scripts atuais. O monólito reúne o código-fonte disponível e reproduz as etapas que ele contém; não inventa uma implementação para esse resultado antigo.

## Equivalência verificada

Os monólitos foram executados em uma cópia isolada da estrutura do projeto. Todos os CSVs e JSONs das oito etapas da execução 02 tiveram SHA-256 idêntico ao dos artefatos originais, incluindo `resultado.json` do teste de 2025. O inventário, os relatórios das auditorias disponíveis, os vínculos e as bases da execução 01 também tiveram SHA-256 idêntico. Os bancos SQLite temporários de busca não foram comparados byte a byte; seus CSVs de vínculos e relatórios foram idênticos.

Para a defesa oral, percorra cada função na IDE com estas cinco perguntas: **o que recebe? qual regra aplica? por que esta regra? quais parâmetros controlam o comportamento? o que grava ou retorna?** O arquivo `guia_didatico_modelo.md` explica os conceitos e as decisões sem depender de slides.
