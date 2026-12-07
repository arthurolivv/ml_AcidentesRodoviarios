"""Audita o vínculo PRF-DNIT usando UF, BR, intervalo de km e GPS.

Usa somente bibliotecas padrão. Produz uma linha para cada acidente, inclusive
os não associados. Não modifica os checkpoints de origem.
"""
import csv
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'colabs' / 'ml_AcidentesRodoviarios'
OUT = ROOT / 'projeto_revisado' / 'execucoes' / 'auditoria_vinculo_02'
LIMIT_KM = 5.0
GRID = 0.05


def number(value):
    try:
        return float(value.replace(',', '.'))
    except (ValueError, AttributeError):
        return math.nan


def distance(lat1, lon1, lat2, lon2):
    a, b, c, d = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 6371.0088 * 2 * math.asin(min(1.0, math.sqrt(h)))


def main():
    segments = {}
    invalid_coordinates = 0
    with (DATA / 'dnit_2021_2025.csv').open(newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            lo, hi = sorted((number(row['km_inicial']), number(row['km_final'])))
            lat, lon = number(row['latitude']), number(row['longitude'])
            if not all(map(math.isfinite, (lo, hi, lat, lon))) or hi-lo > 20:
                continue
            if not (-35 <= lat <= 6 and -75 <= lon <= -30):
                invalid_coordinates += 1
                continue
            key = (row['uf'], row['rodovia'], lo, hi)
            # Mediana resiste a coordenadas isoladas incorretas.
            entry = segments.setdefault(key, [[], []])
            entry[0].append(lat)
            entry[1].append(lon)

    index = defaultdict(list)
    geo_index = defaultdict(list)
    for (uf, br, lo, hi), (lats, lons) in segments.items():
        segment = (uf, br, lo, hi, statistics.median(lats), statistics.median(lons))
        for bin_id in range(math.floor(lo), math.floor(hi)+1):
            index[(uf, br, bin_id)].append(segment)
        geo_index[(uf, br, math.floor(segment[4]/GRID), math.floor(segment[5]/GRID))].append(segment)

    OUT.mkdir(parents=True, exist_ok=True)
    counts = defaultdict(Counter)
    fieldnames = ['id', 'data_inversa', 'uf_prf', 'br_prf', 'km_prf',
                  'status', 'uf_dnit', 'br_dnit', 'km_min_dnit',
                  'km_max_dnit', 'distancia_km', 'km_fora_intervalo']
    with (DATA / 'prf_2021_2025.csv').open(newline='', encoding='utf-8') as src, \
         (OUT / 'vinculos.csv').open('w', newline='', encoding='utf-8') as target:
        writer = csv.DictWriter(target, fieldnames=fieldnames)
        writer.writeheader()
        for row in csv.DictReader(src):
            year = row['data_inversa'][:4]
            km, lat, lon = (number(row[k]) for k in ('km','latitude','longitude'))
            result = {'id': row['id'], 'data_inversa': row['data_inversa'],
                      'uf_prf': row['uf'], 'br_prf': row['br'], 'km_prf': row['km']}
            if not all(map(math.isfinite, (km, lat, lon))):
                result['status'] = 'coordenada_ou_km_invalido'
            else:
                candidates = [s for s in index.get((row['uf'], row['br'], math.floor(km)), ())
                              if s[2] <= km <= s[3]]
                near_km = [s for s in candidates if distance(lat, lon, s[4], s[5]) <= LIMIT_KM]
                if near_km:
                    segment = min(near_km, key=lambda s: distance(lat, lon, s[4], s[5]))
                    dist = distance(lat, lon, segment[4], segment[5])
                    result['status'] = 'associado_km_e_gps'
                else:
                    lat_bin, lon_bin = math.floor(lat/GRID), math.floor(lon/GRID)
                    nearby = [s for dx in range(-2, 3) for dy in range(-2, 3)
                              for s in geo_index.get((row['uf'], row['br'], lat_bin+dx, lon_bin+dy), ())]
                    nearby = [s for s in nearby if distance(lat, lon, s[4], s[5]) <= LIMIT_KM]
                    if nearby:
                        segment = min(nearby, key=lambda s: distance(lat, lon, s[4], s[5]))
                        dist = distance(lat, lon, segment[4], segment[5])
                        result['status'] = 'associado_so_gps'
                    else:
                        result['status'] = 'sem_trecho_uf_br_ate_5km'
                if result['status'].startswith('associado'):
                    result.update(uf_dnit=segment[0], br_dnit=segment[1],
                                  km_min_dnit=segment[2], km_max_dnit=segment[3],
                                  distancia_km=round(dist, 6),
                                  km_fora_intervalo=max(segment[2]-km, 0, km-segment[3]))
            counts[year][result['status']] += 1
            writer.writerow(result)

    report = {'method': 'mesma UF e BR; km no intervalo quando possível; GPS até 5 km',
              'gps_limit_km': LIMIT_KM, 'unique_segments': len(segments),
              'dnit_rows_with_invalid_coordinates': invalid_coordinates,
              'counts_by_year': {year: dict(values) for year, values in sorted(counts.items())}}
    (OUT / 'resumo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
