"""Avalia estabilidade em 2024 e o efeito de duplicatas DNIT de setembro/2023."""
import csv
import datetime as dt
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from treinar_referencia import features, metrics, sigmoid

ROOT = Path(__file__).resolve().parents[2]
EXEC = ROOT / 'projeto_revisado' / 'execucoes'
DATA = ROOT / 'colabs' / 'ml_AcidentesRodoviarios'
BASE = EXEC / 'base_modelo_02' / 'dados.csv'
MODEL = EXEC / 'modelo_referencia_02' / 'resultado.json'
RAW = next((DATA / 'data_AcidentesRodoviarios' / 'qualidade_rodovias' / '2023').glob('icm-09*'))
OUT = EXEC / 'robustez_2024_02'


def predict(raw_features, model):
    x = [(raw_features[j] - mean) / scale
         for j, mean, scale in zip(range(len(raw_features)), model['media_treino'], model['desvio_treino'])]
    return sigmoid(model['pesos'][0] + sum(a * b for a, b in zip(x, model['pesos'][1:])))


def score(row, model):
    values = features(row)
    names = model['variaveis']
    all_names = ('icm', 'icm_idade_meses', 'log_chuva_anterior', 'temperatura_mes_anterior_c',
                 'log_acidentes_mes_anterior', 'mes_seno', 'mes_cosseno',
                 'chuva_imputada', 'temperatura_imputada')
    selected = tuple(values[all_names.index(name)] for name in names)
    return predict(selected, model)


def month_number(value):
    return int(value[:4]) * 12 + int(value[5:7]) - 1


def segment_key(uf, br, km1, km2, day):
    return uf, br, float(km1), float(km2), day


def cell_key(uf, br, lat, lon):
    return uf, br, math.floor(float(lat) / .05), math.floor(float(lon) / .05)


def date(value):
    value = value.strip()
    if value.isdigit() and 1000 < int(value) < 60000:
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(value))).isoformat()
    return dt.datetime.strptime(value, '%d/%m/%Y').date().isoformat()


def duplicate_sensitivity():
    existing = set()
    all_values = defaultdict(list)
    without_overlap = defaultdict(list)
    with (DATA / 'dnit_2021_2025.csv').open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if row['icm_imputado'] != 'False' or row['data'][:7] != '2023-09':
                continue
            key = segment_key(row['uf'], row['rodovia'], row['km_inicial'], row['km_final'], row['data'][:10])
            existing.add(key)
            try:
                lat, lon, icm = (float(row[k]) for k in ('latitude', 'longitude', 'icm'))
                if not (-35 <= lat <= 6 and -75 <= lon <= -30):
                    continue
            except ValueError:
                continue
            cell = cell_key(row['uf'], row['rodovia'], lat, lon)
            all_values[cell].append(icm)
            without_overlap[cell].append(icm)

    counts = Counter()
    with RAW.open(newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            try:
                uf = row['UF'].strip().upper()
                br = re.search(r'\d+', row['Rodovia']).group()
                km1, km2 = (float(row[k].replace(',', '.')) for k in ('km inicial', 'km final'))
                lat, lon, icm = (float(row[k].replace(',', '.')) for k in ('Latitude', 'Longitude', 'ICM'))
                day = date(row['Data'])
                if not (-35 <= lat <= 6 and -75 <= lon <= -30) or day[:7] != '2023-09':
                    continue
            except (ValueError, AttributeError, TypeError):
                continue
            cell = cell_key(uf, br, lat, lon)
            all_values[cell].append(icm)
            counts['raw_valid'] += 1
            if segment_key(uf, br, km1, km2, day) in existing:
                counts['raw_overlap_rows'] += 1
            else:
                without_overlap[cell].append(icm)
    median_all = {key: statistics.median(values) for key, values in all_values.items()}
    median_dedup = {key: statistics.median(values) for key, values in without_overlap.items()}
    affected_cells = {key for key in median_all if median_all[key] != median_dedup.get(key)}
    counts['september_cells'] = len(median_all)
    counts['cells_with_changed_median'] = len(affected_cells)
    counts['max_absolute_median_change'] = max((abs(median_all[k] - median_dedup[k]) for k in affected_cells), default=0)
    return counts, median_all, median_dedup


def main():
    stored = json.loads(MODEL.read_text(encoding='utf-8'))['modelos']
    groups = defaultdict(list)
    data = []
    with BASE.open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if row['conjunto'] != 'validacao':
                continue
            label = int(row['teve_acidente'])
            history = score(row, stored['historico_logistico'])
            full = score(row, stored['completo_logistico'])
            item = (label, history, full)
            groups[('UF', row['uf'])].append(item)
            groups[('idade_icm', '1_a_12' if int(row['icm_idade_meses']) <= 12 else '13_a_24')].append(item)
            groups[('clima', 'preenchido' if row['chuva_imputada'] == '1' or row['temperatura_imputada'] == '1' else 'observado')].append(item)
            groups[('trimestre', f'T{(int(row["mes_do_ano"])-1)//3+1}')].append(item)
            data.append((row, label, history, full))

    summaries = []
    for (dimension, group), items in sorted(groups.items()):
        labels = [item[0] for item in items]
        if not 0 < sum(labels) < len(labels):
            continue
        old = metrics(labels, [item[1] for item in items])
        new = metrics(labels, [item[2] for item in items])
        summaries.append({
            'dimensao': dimension, 'grupo': group, 'linhas': len(labels),
            'positivos': sum(labels), 'prevalencia': old['prevalencia'],
            'ap_historico': old['average_precision'], 'ap_completo': new['average_precision'],
            'delta_ap': new['average_precision'] - old['average_precision'],
            'auc_historico': old['auc_roc'], 'auc_completo': new['auc_roc'],
            'brier_historico': old['brier'], 'brier_completo': new['brier'],
            'captura_top10_historico': old['top_10_porcento']['captura'],
            'captura_top10_completo': new['top_10_porcento']['captura'],
        })

    duplicate_counts, current_icm, dedup_icm = duplicate_sensitivity()
    affected = Counter()
    alternate_scores = []
    labels = []
    original_scores = []
    for row, label, _, full in data:
        key = (row['uf'], row['br'], int(row['lat_bin']), int(row['lon_bin']))
        prior = month_number(row['ano_mes']) - int(row['icm_idade_meses'])
        alternate = full
        if prior == month_number('2023-09') and key in current_icm:
            affected['validacao_usa_setembro'] += 1
            if current_icm[key] != dedup_icm[key]:
                affected['validacao_icm_mudaria'] += 1
                changed = dict(row)
                changed['icm'] = str(dedup_icm[key])
                alternate = score(changed, stored['completo_logistico'])
        labels.append(label)
        original_scores.append(full)
        alternate_scores.append(alternate)
    with BASE.open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if row['conjunto'] != 'treino':
                continue
            key = (row['uf'], row['br'], int(row['lat_bin']), int(row['lon_bin']))
            prior = month_number(row['ano_mes']) - int(row['icm_idade_meses'])
            if prior == month_number('2023-09') and key in current_icm:
                affected['treino_usa_setembro'] += 1
                if current_icm[key] != dedup_icm[key]:
                    affected['treino_icm_mudaria'] += 1
    original_metrics = metrics(labels, original_scores)
    alternate_metrics = metrics(labels, alternate_scores)
    report = {
        'escopo': 'somente validacao de 2024, modelos e parametros congelados da execucao 02',
        'grupos': summaries,
        'duplicatas_setembro': {**dict(duplicate_counts), **dict(affected),
                                 'regra': 'remove linhas brutas com mesma UF, BR, intervalo km e data ja presentes no checkpoint',
                                 'validacao_modelo_congelado': {
                                     'ap_atual': original_metrics['average_precision'],
                                     'ap_sem_sobreposicao': alternate_metrics['average_precision'],
                                     'auc_atual': original_metrics['auc_roc'],
                                     'auc_sem_sobreposicao': alternate_metrics['auc_roc'],
                                     'brier_atual': original_metrics['brier'],
                                     'brier_sem_sobreposicao': alternate_metrics['brier'],
                                 }},
        'limite': 'sensibilidade de duplicatas altera apenas ICM na validacao; nao reentreina modelo nem recalcula vinculos',
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'resumo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (OUT / 'por_grupo.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    print(json.dumps({'grupos': len(summaries), 'ufs_delta_ap_negativo': [s['grupo'] for s in summaries
                      if s['dimensao'] == 'UF' and s['delta_ap'] < 0],
                      'duplicatas_setembro': report['duplicatas_setembro']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
