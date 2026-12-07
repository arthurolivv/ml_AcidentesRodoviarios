"""Explica a diferença entre os checkpoints DNIT e mede o alcance de setembro/2023."""
import csv
import datetime as dt
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'colabs' / 'ml_AcidentesRodoviarios'
RAW = next((DATA / 'data_AcidentesRodoviarios' / 'qualidade_rodovias' / '2023').glob('icm-09*'))
OUT = ROOT / 'projeto_revisado' / 'execucoes' / 'auditoria_dnit_2023_01'


def date(value):
    value = value.strip()
    if value.isdigit() and 1000 < int(value) < 60000:
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(value))).isoformat()
    return dt.datetime.strptime(value, '%d/%m/%Y').date().isoformat()


def num(value):
    return float(value.replace(',', '.'))


def month_index(value):
    return int(value[:4]) * 12 + int(value[5:7]) - 1


def notebook_count(name):
    nb = json.loads((DATA / name).read_text(encoding='utf-8'))
    for cell in nb['cells']:
        source = ''.join(cell.get('source', []))
        if 'DNIT: Leitura, limpeza e checkpoint' in source:
            output = ''.join(''.join(o.get('text', [])) for o in cell.get('outputs', []))
            match = re.search(r'DNIT bruto: ([\d,]+) registros', output)
            return int(match.group(1).replace(',', '')) if match else None
    return None


def main():
    counts = Counter()
    raw_keys = set()
    cells = defaultdict(list)
    with RAW.open(newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            counts['linhas_brutas'] += 1
            try:
                icm = num(row['ICM'])
                latitude, longitude = num(row['Latitude']), num(row['Longitude'])
                date_iso = date(row['Data'])
                br = re.search(r'\d+', row['Rodovia']).group()
                km1, km2 = num(row['km inicial']), num(row['km final'])
                uf = row['UF'].strip().upper()
                if not all(map(math.isfinite, (icm, latitude, longitude, km1, km2))):
                    raise ValueError('valor nao finito')
            except (ValueError, AttributeError, TypeError, OverflowError):
                counts['sem_campos_essenciais'] += 1
                continue
            counts['campos_essenciais_validos'] += 1
            if not (-35 <= latitude <= 6 and -75 <= longitude <= -30):
                counts['gps_fora_brasil'] += 1
                continue
            counts['gps_valido'] += 1
            if date_iso[:7] != '2023-09':
                counts['fora_setembro_2023'] += 1
                continue
            raw_keys.add((uf, br, km1, km2, date_iso))
            cells[(uf, br, math.floor(latitude / .05), math.floor(longitude / .05))].append(icm)

    matched = set()
    real_months = Counter()
    with (DATA / 'dnit_2021_2025.csv').open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if row['icm_imputado'] != 'False' or not row['data'].startswith('2023'):
                continue
            real_months[row['data'][:7]] += 1
            key = (row['uf'], row['rodovia'], float(row['km_inicial']),
                   float(row['km_final']), row['data'][:10])
            if key in raw_keys:
                matched.add(key)

    affected = Counter()
    by_group = defaultdict(Counter)
    with (ROOT / 'projeto_revisado' / 'execucoes' / 'base_modelo_01' / 'dados.csv').open(
            newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            key = (row['uf'], row['br'], int(row['lat_bin']), int(row['lon_bin']))
            if key not in cells or row['ano_mes'] <= '2023-09':
                continue
            prior = month_index(row['ano_mes']) - int(row['icm_idade_meses'])
            if prior < month_index('2023-09'):
                affected['medicao_setembro_mais_recente'] += 1
                by_group[row['conjunto']]['medicao_setembro_mais_recente'] += 1
            elif prior == month_index('2023-09'):
                affected['ja_usa_medicao_setembro_na_celula'] += 1
                by_group[row['conjunto']]['ja_usa_medicao_setembro_na_celula'] += 1

    previous = notebook_count('ml_AcidentesRodoviarios.ipynb')
    copy = notebook_count('Cópia de ml_AcidentesRodoviarios.ipynb')
    report = {
        'arquivo_setembro': str(RAW.relative_to(ROOT)),
        'notebooks_dnit_bruto': {'sem_copia': previous, 'copia': copy,
                                'diferenca': copy - previous},
        'setembro_bruto': {**dict(counts), 'chaves_unicas_validas': len(raw_keys),
                           'chaves_unicas_presentes_checkpoint': len(matched),
                           'chaves_unicas_ausentes_checkpoint': len(raw_keys - matched),
                           'celulas_com_icm': len(cells)},
        'checkpoint_2023_meses_reais': dict(sorted(real_months.items())),
        'base_atual_linhas_existentes_em_celulas_setembro': dict(affected),
        'por_conjunto': {k: dict(v) for k, v in sorted(by_group.items())},
        'limite': 'impacto em linhas existentes; novas celulas que surgiriam nao foram contadas',
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'resumo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n',
                                     encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
