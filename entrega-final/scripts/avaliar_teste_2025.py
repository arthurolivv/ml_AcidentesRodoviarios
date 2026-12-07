"""Avalia uma única vez o teste temporal usando o protocolo fixado em 2024."""
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from avaliar_robustez_2024 import score
from treinar_referencia import metrics

ROOT = Path(__file__).resolve().parents[2]
EXEC = ROOT / 'projeto_revisado' / 'execucoes'
PROTOCOL = EXEC / 'protocolo_teste_2025_02.json'
OUT = EXEC / 'teste_2025_02'


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def summarize_band(name, items, all_positives):
    n = len(items)
    positive = sum(y for y, _ in items)
    return {'faixa': name, 'linhas': n, 'positivos': positive,
            'frequencia_observada': positive / n if n else None,
            'escore_medio': sum(p for _, p in items) / n if n else None,
            'proporcao_de_todos_positivos': positive / all_positives if all_positives else None}


def main():
    protocol = json.loads(PROTOCOL.read_text(encoding='utf-8'))
    for name, filename in protocol['arquivos'].items():
        actual = sha256(ROOT / filename)
        if actual != protocol['sha256'][name]:
            raise RuntimeError(f'Arquivo {name} difere do protocolo congelado')

    models = json.loads((ROOT / protocol['arquivos']['modelo']).read_text(encoding='utf-8'))['modelos']
    labels = []
    scores = {protocol['referencia']: [], protocol['modelo_candidato']: []}
    bands = defaultdict(list)
    low = protocol['faixas_risco']['baixo_ate']
    middle = protocol['faixas_risco']['intermediario_ate']
    with (ROOT / protocol['arquivos']['base']).open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if row['conjunto'] != 'teste':
                continue
            y = int(row['teve_acidente'])
            labels.append(y)
            for name in scores:
                scores[name].append(score(row, models[name]))
            risk = scores[protocol['modelo_candidato']][-1]
            band = 'baixo' if risk <= low else 'intermediario' if risk <= middle else 'alto'
            bands[band].append((y, risk))

    outcomes = {name: metrics(labels, values) for name, values in scores.items()}
    candidate = protocol['modelo_candidato']
    reference = protocol['referencia']
    band_summary = [summarize_band(name, bands[name], sum(labels))
                    for name in ('baixo', 'intermediario', 'alto')]
    report = {
        'protocolo': str(PROTOCOL.relative_to(ROOT)),
        'hashes_conferidos': True,
        'periodo': protocol['teste_reservado'],
        'modelos_sem_retreino': [reference, candidate],
        'metricas': outcomes,
        'diferenca_completo_menos_historico': {
            name: outcomes[candidate][name] - outcomes[reference][name]
            for name in ('average_precision', 'auc_roc', 'brier')},
        'faixas_risco_fixadas_em_2024': {'limite_baixo': low, 'limite_intermediario': middle,
                                        'grupos': band_summary},
        'limite_inferencial': 'somente celulas-mes cobertas por DNIT, INMET e vinculo PRF estrito; zero significa ausencia de acidente estritamente vinculado',
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'resultado.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (OUT / 'faixas_risco.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(band_summary[0]))
        writer.writeheader()
        writer.writerows(band_summary)
    print(json.dumps({'hashes_conferidos': True, 'periodo': report['periodo'],
                      'metricas': {name: {k: value[k] for k in ('linhas', 'positivos',
                                  'prevalencia', 'average_precision', 'auc_roc', 'brier')}
                                   for name, value in outcomes.items()},
                      'diferenca_completo_menos_historico': report['diferenca_completo_menos_historico'],
                      'faixas_risco': band_summary}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
