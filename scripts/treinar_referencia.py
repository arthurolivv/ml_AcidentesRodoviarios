"""Treina referencias binárias sem dependências externas; preserva 2025 para teste final."""
import csv
import json
import math
import os
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = os.environ.get('ACIDENTES_RUN', '01')
if RUN not in ('01', '02'):
    raise ValueError('ACIDENTES_RUN deve ser 01 ou 02')
SOURCE = ROOT / 'execucoes' / f'base_modelo_{RUN}' / 'dados.csv'
OUT = ROOT / 'execucoes' / f'modelo_referencia_{RUN}'

FEATURES = (
    'icm', 'icm_idade_meses', 'log_chuva_anterior', 'temperatura_mes_anterior_c',
    'log_acidentes_mes_anterior', 'mes_seno', 'mes_cosseno',
    'chuva_imputada', 'temperatura_imputada',
)
HISTORY_FEATURES = ('log_acidentes_mes_anterior',)


def features(row):
    month = int(row['mes_do_ano'])
    angle = 2 * math.pi * (month - 1) / 12
    rain = max(0.0, float(row['precipitacao_mes_anterior_mm']))
    return (
        float(row['icm']), float(row['icm_idade_meses']), math.log1p(rain),
        float(row['temperatura_mes_anterior_c']),
        math.log1p(int(row['acidentes_mes_anterior'])),
        math.sin(angle), math.cos(angle),
        float(row['chuva_imputada']), float(row['temperatura_imputada']),
    )


def read_data():
    data = {'treino': [], 'validacao': []}
    with SOURCE.open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            group = row['conjunto']
            if group in data:  # 2025 não é lido nem usado em escolhas do modelo.
                data[group].append((features(row), int(row['teve_acidente'])))
    return data


def standardize(train, valid, indexes):
    n = len(train)
    means = [sum(x[j] for x, _ in train) / n for j in indexes]
    scales = [math.sqrt(sum((x[j] - mu) ** 2 for x, _ in train) / n)
              for j, mu in zip(indexes, means)]
    scales = [s if s > 1e-12 else 1.0 for s in scales]

    def transform(rows):
        return [(tuple((x[j] - mu) / scale for j, mu, scale in
                       zip(indexes, means, scales)), y) for x, y in rows]

    return transform(train), transform(valid), means, scales


def sigmoid(z):
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


def fit(train, dimensions, prevalence):
    """Descida de gradiente em minibatches, ordem aleatória e semente fixas."""
    weights = [math.log(prevalence / (1 - prevalence))] + [0.0] * dimensions
    indices = list(range(len(train)))
    randomizer = random.Random(20261121)
    history = []
    for epoch in range(16):
        randomizer.shuffle(indices)
        learning_rate = 0.12 / (1 + 0.18 * epoch)
        for start in range(0, len(indices), 1024):
            batch = indices[start:start + 1024]
            gradient = [0.0] * (dimensions + 1)
            for i in batch:
                x, y = train[i]
                error = sigmoid(weights[0] + sum(a * b for a, b in zip(weights[1:], x))) - y
                gradient[0] += error
                for j in range(dimensions):
                    gradient[j + 1] += error * x[j]
            weights[0] -= learning_rate * gradient[0] / len(batch)
            for j in range(1, dimensions + 1):
                weights[j] -= learning_rate * (gradient[j] / len(batch) + 0.0001 * weights[j])
        history.append({'epoca': epoch + 1, 'taxa_aprendizado': learning_rate})
    return weights, history


def predict(rows, weights):
    return [sigmoid(weights[0] + sum(a * b for a, b in zip(weights[1:], x)))
            for x, _ in rows]


def metrics(labels, scores):
    n = len(labels)
    positives = sum(labels)
    negatives = n - positives
    order = sorted(range(n), key=lambda i: scores[i], reverse=True)
    tp = 0
    ap_sum = 0.0
    rank_sum = 0.0
    # Empates recebem ranking médio no cálculo da AUC ROC.
    ascending = sorted(range(n), key=lambda i: scores[i])
    at = 0
    while at < n:
        end = at + 1
        while end < n and scores[ascending[end]] == scores[ascending[at]]:
            end += 1
        rank_sum += sum(labels[ascending[i]] for i in range(at, end)) * (at + 1 + end) / 2
        at = end
    top_n = max(1, math.ceil(n * 0.1))
    # Agrupar escores iguais impede que a ordem original das linhas altere AP.
    at = 0
    while at < n:
        end = at + 1
        while end < n and scores[order[end]] == scores[order[at]]:
            end += 1
        group_tp = sum(labels[order[i]] for i in range(at, end))
        tp += group_tp
        ap_sum += group_tp * tp / end
        at = end
    cutoff = scores[order[top_n - 1]]
    above = sum(s > cutoff for s in scores)
    above_tp = sum(y for y, s in zip(labels, scores) if s > cutoff)
    tied = sum(s == cutoff for s in scores)
    tied_tp = sum(y for y, s in zip(labels, scores) if s == cutoff)
    # Expectativa sob desempate aleatório quando o corte atravessa um empate.
    top_tp = above_tp + (top_n - above) * tied_tp / tied
    return {
        'linhas': n, 'positivos': positives, 'prevalencia': positives / n,
        'auc_roc': (rank_sum - positives * (positives + 1) / 2) / (positives * negatives),
        'average_precision': ap_sum / positives,
        'brier': (sum((s - y) ** 2 for s, y in zip(scores, labels)) / n
                  if all(0 <= s <= 1 for s in scores) else None),
        'top_10_porcento': {'linhas': top_n, 'positivos_esperados': top_tp,
         'precisao': top_tp / top_n, 'captura': top_tp / positives,
         'ganho_sobre_prevalencia': (top_tp / top_n) / (positives / n),
         'desempate_aleatorio': tied > 1},
    }


def train_model(name, indexes, data, prevalence):
    train, valid, means, scales = standardize(data['treino'], data['validacao'], indexes)
    weights, history = fit(train, len(indexes), prevalence)
    scores = predict(valid, weights)
    labels = [y for _, y in valid]
    return {
        'variaveis': [FEATURES[j] for j in indexes],
        'media_treino': means, 'desvio_treino': scales,
        'pesos': weights, 'epocas': history,
        'validacao': metrics(labels, scores),
    }


def main():
    data = read_data()
    n_train = len(data['treino'])
    positives = sum(y for _, y in data['treino'])
    prevalence = positives / n_train
    labels = [y for _, y in data['validacao']]
    history_scores = [x[4] for x, _ in data['validacao']]
    results = {
        'fonte': str(SOURCE.relative_to(ROOT)),
        'alvo': 'ao menos um acidente PRF estritamente vinculado na celula durante o mes',
        'divisao': 'treino 2021-02 a 2023-12; validacao 2024; 2025 reservado',
        'treino': {'linhas': n_train, 'positivos': positives, 'prevalencia': prevalence},
        'referencias': {
            'prevalencia_constante_treino': metrics(labels, [prevalence] * len(labels)),
            'contagem_mes_anterior': metrics(labels, history_scores),
        },
        'modelos': {
            'historico_logistico': train_model('historico', [FEATURES.index(f) for f in HISTORY_FEATURES], data, prevalence),
            'completo_logistico': train_model('completo', list(range(len(FEATURES))), data, prevalence),
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'resultado.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'treino': results['treino'],
        'validacao': {k: {'average_precision': v['average_precision'],
                          'auc_roc': v['auc_roc'], 'top_10_porcento': v['top_10_porcento']}
                      for k, v in {**results['referencias'], **{k: v['validacao'] for k, v in results['modelos'].items()}}.items()},
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
