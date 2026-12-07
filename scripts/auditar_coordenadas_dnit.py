"""Mede dispersão GPS para cada UF/BR/intervalo de km do DNIT."""
import csv
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'colabs' / 'ml_AcidentesRodoviarios' / 'dnit_2021_2025.csv'
DEST = ROOT / 'projeto_revisado' / 'execucoes' / 'auditoria_coordenadas_01'


def km_distance(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 12742.0176 * math.asin(min(1, math.sqrt(h)))


def main():
    points = defaultdict(list)
    invalid = Counter()
    with SOURCE.open(newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            lat, lon = float(row['latitude']), float(row['longitude'])
            if not (-35 <= lat <= 6 and -75 <= lon <= -30):
                invalid['fora_brasil'] += 1
                if lat == lon == 0: invalid['zero_zero'] += 1
                continue
            lo, hi = sorted((float(row['km_inicial']), float(row['km_final'])))
            if hi-lo > 20:
                invalid['intervalo_maior_20km'] += 1
                continue
            points[(row['uf'], row['rodovia'], lo, hi)].append((lat, lon))

    DEST.mkdir(parents=True, exist_ok=True)
    distributions = Counter()
    top = []
    with (DEST / 'dispersao_trechos.csv').open('w', newline='', encoding='utf-8') as out:
        writer = csv.writer(out)
        writer.writerow(['uf','br','km_min','km_max','n_medicoes','raio_p90_km','raio_max_km'])
        for key, values in points.items():
            center = statistics.median(v[0] for v in values), statistics.median(v[1] for v in values)
            distances = sorted(km_distance(*center, *v) for v in values)
            p90 = distances[min(len(distances)-1, math.ceil(.9*len(distances))-1)]
            maximum = distances[-1]
            writer.writerow([*key, len(values), round(p90,3), round(maximum,3)])
            distributions['segments'] += 1
            distributions['observations'] += len(values)
            if len(values)>1:
                distributions['repeated_segments'] += 1
                for threshold in (1, 5, 20, 100):
                    if p90>threshold:distributions[f'p90_gt_{threshold}km'] += 1
                    if maximum>threshold:distributions[f'max_gt_{threshold}km'] += 1
            if maximum>20 and len(values)>1:
                top.append({'uf':key[0],'br':key[1],'km_min':key[2],'km_max':key[3],
                            'n':len(values),'p90_km':round(p90,2),'max_km':round(maximum,2)})
    top.sort(key=lambda v:v['p90_km'],reverse=True)
    report={'invalid_rows':dict(invalid),'distribution':dict(distributions),'examples':top[:20]}
    (DEST/'resumo.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
