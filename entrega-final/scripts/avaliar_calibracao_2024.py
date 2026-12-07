"""Confere probabilidades e fixa faixas de risco em 2024, sem ler o teste de 2025."""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from avaliar_robustez_2024 import score

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'execucoes' / 'base_modelo_02' / 'dados.csv'
MODEL = ROOT / 'execucoes' / 'modelo_referencia_02' / 'resultado.json'
OUT = ROOT / 'execucoes' / 'calibracao_2024_02'
EDGES = (0.0, .05, .10, .20, .30, .50, .70, 1.0)


def summarize(items, label):
    n = len(items)
    positives = sum(y for y, _ in items)
    predicted = sum(p for _, p in items) / n
    observed = positives / n
    return {'grupo': label, 'linhas': n, 'positivos': positives,
            'previsto_medio': predicted, 'observado': observed,
            'diferenca_observado_menos_previsto': observed - predicted}


def probability_bins(rows):
    groups = defaultdict(list)
    for y, p in rows:
        index = next(i for i in range(len(EDGES) - 1)
                     if EDGES[i] <= p < EDGES[i + 1] or i == len(EDGES) - 2)
        groups[index].append((y, p))
    return [summarize(groups[i], f'{EDGES[i]:.2f} a {EDGES[i+1]:.2f}')
            for i in range(len(EDGES) - 1) if groups[i]]


def quantile(values, fraction):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(len(ordered) * fraction) - 1)]


def main():
    models = json.loads(MODEL.read_text(encoding='utf-8'))['modelos']
    items = {'historico_logistico': [], 'completo_logistico': []}
    by_uf = defaultdict(list)
    by_age = defaultdict(list)
    with BASE.open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if row['conjunto'] != 'validacao':
                continue
            y = int(row['teve_acidente'])
            for name, model in models.items():
                predicted = score(row, model)
                items[name].append((y, predicted))
                if name == 'completo_logistico':
                    by_uf[row['uf']].append((y, predicted))
                    by_age['1_a_12' if int(row['icm_idade_meses']) <= 12 else '13_a_24'].append((y, predicted))

    reports = {}
    bins = []
    for name, rows in items.items():
        cells = probability_bins(rows)
        ece = sum(b['linhas'] * abs(b['diferenca_observado_menos_previsto']) for b in cells) / len(rows)
        total = summarize(rows, 'todos')
        reports[name] = {
            'total': total, 'erro_medio_absoluto_por_faixa': ece,
            'brier': sum((p - y) ** 2 for y, p in rows) / len(rows),
            'faixas_probabilidade': cells,
        }
        bins.extend({'modelo': name, **b} for b in cells)

    full = items['completo_logistico']
    low_cut = quantile([p for _, p in full], .50)
    high_cut = quantile([p for _, p in full], .90)
    bands = defaultdict(list)
    for y, p in full:
        label = 'baixo' if p <= low_cut else 'intermediario' if p <= high_cut else 'alto'
        bands[label].append((y, p))
    risk_bands = [summarize(bands[name], name) for name in ('baixo', 'intermediario', 'alto')]
    uf_calibration = [summarize(by_uf[uf], uf) for uf in sorted(by_uf)]
    age_calibration = [summarize(by_age[age], age) for age in ('1_a_12', '13_a_24')]
    report = {
        'escopo': 'somente validacao de 2024; 2025 nao lido',
        'comparacao': reports,
        'faixas_risco_candidato': {'limite_baixo': low_cut, 'limite_alto': high_cut,
                                   'regra': 'baixo ate percentil 50; intermediario ate percentil 90; alto acima do percentil 90 do escore completo em 2024',
                                   'grupos': risk_bands},
        'calibracao_por_uf': uf_calibration,
        'calibracao_por_idade_icm': age_calibration,
        'nota': 'faixas sao descritivas e limites fixados em 2024; desempenho fora de 2024 ainda nao testado',
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'resumo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (OUT / 'faixas_probabilidade.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(bins[0]))
        writer.writeheader()
        writer.writerows(bins)
    with (OUT / 'faixas_risco.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(risk_bands[0]))
        writer.writeheader()
        writer.writerows(risk_bands)
    with (OUT / 'calibracao_por_uf.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(uf_calibration[0]))
        writer.writeheader()
        writer.writerows(uf_calibration)
    print(json.dumps({'comparacao': {name: {'total': r['total'],
                                             'erro_medio_absoluto_por_faixa': r['erro_medio_absoluto_por_faixa'],
                                             'brier': r['brier']}
                                      for name, r in reports.items()},
                      'faixas_risco_candidato': report['faixas_risco_candidato']},
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
