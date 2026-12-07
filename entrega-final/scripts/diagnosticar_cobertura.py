"""Explica a cobertura da junção por UF, BR e intervalo quilométrico."""
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'colabs' / 'ml_AcidentesRodoviarios'
OUT = ROOT / 'projeto_revisado' / 'execucoes' / 'auditoria_vinculo_02'


def main():
    roads = defaultdict(set)
    km_bins = defaultdict(set)
    unique = set()
    with (BASE / 'dnit_2021_2025.csv').open(newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            key = row['uf'], row['rodovia']
            roads[key[0]].add(key[1])
            try:
                lo, hi = sorted((float(row['km_inicial']), float(row['km_final'])))
            except ValueError:
                continue
            segment = (*key, lo, hi)
            if segment in unique or hi-lo > 20:
                continue
            unique.add(segment)
            for bin_id in range(math.floor(lo), math.floor(hi)+1):
                km_bins[(*key, bin_id)].add((lo, hi))

    by_uf = defaultdict(Counter)
    by_road = defaultdict(Counter)
    samples = defaultdict(list)
    with (OUT / 'vinculos.csv').open(newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            uf, br = row['uf_prf'], row['br_prf']
            if row['status'].startswith('associado'):
                reason = row['status']
            elif br not in roads[uf]:
                reason = 'br_ausente_dnit'
            else:
                km = float(row['km_prf'])
                candidates = km_bins.get((uf, br, math.floor(km)), ())
                reason = ('km_ausente_dnit' if not any(lo <= km <= hi for lo, hi in candidates)
                          else 'km_presente_gps_acima_5km')
            by_uf[uf][reason] += 1
            by_road[(uf, br)][reason] += 1
            if len(samples[reason]) < 5:
                samples[reason].append({'id': row['id'], 'uf': uf, 'br': br, 'km': row['km_prf']})

    report = {
        'totals': dict(sum((c for c in by_uf.values()), Counter())),
        'by_uf': {k: dict(v) for k, v in sorted(by_uf.items())},
        'top_unmatched_roads': [
            {'uf': uf, 'br': br, 'unmatched': sum(c.values())-c['associado_km_e_gps']-c['associado_so_gps'],
             'reasons': dict(c)}
            for (uf, br), c in sorted(by_road.items(),
                key=lambda kv: sum(kv[1].values())-kv[1]['associado_km_e_gps']-kv[1]['associado_so_gps'], reverse=True)[:20]
        ],
        'samples': dict(samples),
    }
    path = OUT / 'cobertura.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({'totals': report['totals'], 'SP': report['by_uf']['SP'],
                      'MG': report['by_uf']['MG'], 'top_roads': report['top_unmatched_roads'][:5]},
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
