"""Acrescenta medições reais de setembro/2023 sem alterar o checkpoint histórico."""
import csv
import datetime as dt
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'colabs' / 'ml_AcidentesRodoviarios'
SOURCE = DATA / 'dnit_2021_2025.csv'
RAW = next((DATA / 'data_AcidentesRodoviarios' / 'qualidade_rodovias' / '2023').glob('icm-09*'))
OUT = ROOT / 'projeto_revisado' / 'execucoes' / 'dnit_corrigido_2023_02'
TARGET = OUT / 'dnit_2021_2025.csv'


def number(value):
    return float(value.replace(',', '.'))


def date(value):
    value = value.strip()
    if value.isdigit() and 1000 < int(value) < 60000:
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(value))).isoformat()
    return dt.datetime.strptime(value, '%d/%m/%Y').date().isoformat()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    with SOURCE.open(newline='', encoding='utf-8') as source, \
         RAW.open(newline='', encoding='utf-8-sig') as raw, \
         TARGET.open('w', newline='', encoding='utf-8') as target:
        reader = csv.DictReader(source)
        writer = csv.DictWriter(target, fieldnames=reader.fieldnames)
        writer.writeheader()
        for row in reader:
            writer.writerow(row)
            counts['linhas_preservadas'] += 1
        for row in csv.DictReader(raw):
            counts['linhas_setembro_brutas'] += 1
            try:
                uf = row['UF'].strip().upper()
                br = re.search(r'\d+', row['Rodovia']).group()
                km1, km2 = number(row['km inicial']), number(row['km final'])
                lat, lon = number(row['Latitude']), number(row['Longitude'])
                icm = number(row['ICM'])
                ic, ip = number(row['ICC']), number(row['ICP'])
                day = date(row['Data'])
                if not all(map(math.isfinite, (km1, km2, lat, lon, icm, ic, ip))):
                    raise ValueError('valor nao finito')
                if day[:7] != '2023-09':
                    raise ValueError('data fora de setembro')
            except (ValueError, TypeError, AttributeError, OverflowError):
                counts['rejeitadas_campos'] += 1
                continue
            if not (-35 <= lat <= 6 and -75 <= lon <= -30):
                counts['rejeitadas_gps'] += 1
                continue
            writer.writerow({
                'uf': uf, 'rodovia': br, 'km_inicial': km1, 'km_final': km2,
                'data': day, 'latitude': lat, 'longitude': lon,
                'extensao_km': row['Extensão (km)'].replace(',', '.'),
                'ic': ic, 'ip': ip, 'icm': icm,
                'observacao': row['Observação'], 'sentido': '', 'contrato': '',
                'icm_imputado': 'False',
            })
            counts['medicoes_setembro_adicionadas'] += 1
    report = {
        'fonte_checkpoint': str(SOURCE.relative_to(ROOT)),
        'fonte_setembro': str(RAW.relative_to(ROOT)),
        'saida': str(TARGET.relative_to(ROOT)),
        'regra': 'preserva checkpoint; acrescenta linhas setembro 2023 com ICM, IC, IP, data e GPS validos; sem deduplicacao entre fontes',
        'contagens': dict(counts),
    }
    (OUT / 'resumo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
