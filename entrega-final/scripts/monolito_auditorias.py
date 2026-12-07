"""Monólito de apresentação. Os blocos abaixo preservam o código dos scripts originais.
A única adaptação interna é eliminar o bloco __main__ de cada script e passar
as funções antes importadas entre as etapas. Cada função mantém seu escopo,
para que constantes e nomes iguais de scripts diferentes não colidam.
Execute a partir de qualquer diretório: os caminhos vêm de __file__.
"""
import argparse
import os


# ==========================================================================
# ETAPA: inventariar.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_inventariar(executar=True):
    """Registra as fontes recebidas sem executar notebooks ou carregar modelos pickle."""
    import ast
    import csv
    import hashlib
    import json
    from pathlib import Path

    ROOT = Path(__file__).resolve().parents[2]
    SOURCE = ROOT / 'colabs'
    DEST = ROOT / 'projeto_revisado' / 'auditoria' / 'inventario.json'


    def sha256(path):
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b''):
                digest.update(chunk)
        return digest.hexdigest()


    def main():
        records = []
        for path in sorted(SOURCE.rglob('*')):
            if not path.is_file():
                continue
            record = {'path': str(path.relative_to(ROOT)), 'bytes': path.stat().st_size}
            # Fingerprints dos notebooks e checkpoints; dados brutos ficam catalogados.
            principal = path.parent == SOURCE / 'ml_AcidentesRodoviarios' or path.parent == SOURCE
            if principal:
                record['sha256'] = sha256(path)
            if principal and path.suffix == '.ipynb':
                notebook = json.loads(path.read_text())
                record['cells'] = []
                for index, cell in enumerate(notebook['cells']):
                    text = ''.join(cell.get('source', []))
                    outputs = []
                    for output in cell.get('outputs', []):
                        value = output.get('text', output.get('data', {}).get('text/plain', []))
                        outputs.append(''.join(value))
                    record['cells'].append({
                        'index': index, 'type': cell['cell_type'],
                        'execution_count': cell.get('execution_count'),
                        'source_sha256': hashlib.sha256(text.encode()).hexdigest(),
                        'outputs_text': outputs,
                    })
            if principal and path.suffix == '.csv':
                with path.open(encoding='utf-8-sig', newline='') as stream:
                    record['columns'] = next(csv.reader(stream))
            if principal and path.suffix == '.npy':
                with path.open('rb') as stream:
                    magic = stream.read(8)
                    if magic[:6] != b'\x93NUMPY':
                        raise ValueError(f'Arquivo NPY inválido: {path}')
                    size = int.from_bytes(stream.read(2 if magic[6] == 1 else 4), 'little')
                    record['array_header'] = ast.literal_eval(stream.read(size).decode('latin1'))
            records.append(record)
        DEST.parent.mkdir(parents=True, exist_ok=True)
        DEST.write_text(json.dumps({'files': records}, ensure_ascii=False, indent=2) + '\n')
        print(f'{len(records)} arquivos catalogados em {DEST}')

    if executar:
        main()


# ==========================================================================
# ETAPA: vincular_prf_dnit.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_vincular_prf_dnit(executar=True):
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

    if executar:
        main()


# ==========================================================================
# ETAPA: diagnosticar_cobertura.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_diagnosticar_cobertura(executar=True):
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

    if executar:
        main()


# ==========================================================================
# ETAPA: examinar_amostras.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_examinar_amostras(executar=True):
    """Compara marcos e GPS em exemplos de acidentes sem vínculo."""
    import csv
    import json
    import math
    import random
    from collections import defaultdict
    from pathlib import Path

    ROOT = Path(__file__).resolve().parents[2]
    DATA = ROOT / 'colabs' / 'ml_AcidentesRodoviarios'
    OUT = ROOT / 'projeto_revisado' / 'execucoes' / 'auditoria_vinculo_02'
    GROUPS = [('MG','381','km_ausente_dnit'),('ES','101','km_ausente_dnit'),
              ('MG','40','km_ausente_dnit'),('PR','277','km_presente_gps_acima_5km'),
              ('MT','163','km_presente_gps_acima_5km')]


    def distance(a,b,c,d):
        a,b,c,d = map(math.radians,(a,b,c,d))
        h=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
        return 12742.0176*math.asin(min(1,math.sqrt(h)))


    def main():
        rng=random.Random(42)
        chosen=defaultdict(list)
        seen=defaultdict(int)
        with (OUT/'vinculos.csv').open(newline='',encoding='utf-8') as f:
            for row in csv.DictReader(f):
                key=(row['uf_prf'],row['br_prf'])
                for uf,br,reason in GROUPS:
                    if key==(uf,br) and row['status']=='sem_trecho_uf_br_ate_5km':
                        # A categoria detalhada virá do relatório: filtrar por cobertura km abaixo.
                        seen[(uf,br)]+=1
                        bucket=chosen[(uf,br)]
                        if len(bucket)<3:bucket.append(row)
                        else:
                            i=rng.randrange(seen[(uf,br)])
                            if i<3:bucket[i]=row
                        break
        selected={r['id'] for bucket in chosen.values() for r in bucket}
        prf={}
        with (DATA/'prf_2021_2025.csv').open(newline='',encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['id'] in selected:prf[row['id']]=row
        segments=defaultdict(dict)
        with (DATA/'dnit_2021_2025.csv').open(newline='',encoding='utf-8') as f:
            for row in csv.DictReader(f):
                key=(row['uf'],row['rodovia'])
                if key not in chosen:continue
                lo,hi=sorted((float(row['km_inicial']),float(row['km_final'])))
                skey=(lo,hi)
                entry=segments[key].setdefault(skey,[0.,0.,0])
                entry[0]+=float(row['latitude']);entry[1]+=float(row['longitude']);entry[2]+=1
        results=[]
        for key,bucket in chosen.items():
            points=[(lo,hi,v[0]/v[2],v[1]/v[2]) for (lo,hi),v in segments[key].items()]
            for link in bucket:
                row=prf[link['id']]
                km=float(row['km']);lat=float(row['latitude']);lon=float(row['longitude'])
                by_gps=min(points,key=lambda s:distance(lat,lon,s[2],s[3]))
                by_km=min(points,key=lambda s:max(s[0]-km,0,km-s[1]))
                km_gap=lambda s:max(s[0]-km,0,km-s[1])
                results.append({'id':row['id'],'date':row['data_inversa'],'uf':key[0],'br':key[1],
                                'prf_km':km,'prf_lat':lat,'prf_lon':lon,
                                'nearest_gps_km_range':[by_gps[0],by_gps[1]],
                                'nearest_gps_distance_km':round(distance(lat,lon,by_gps[2],by_gps[3]),2),
                                'nearest_gps_km_gap':round(km_gap(by_gps),2),
                                'nearest_km_range':[by_km[0],by_km[1]],
                                'nearest_km_gap':round(km_gap(by_km),2),
                                'nearest_km_gps_distance_km':round(distance(lat,lon,by_km[2],by_km[3]),2)})
        path=OUT/'amostras.json'
        path.write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(results,ensure_ascii=False,indent=2))

    if executar:
        main()


# ==========================================================================
# ETAPA: auditar_coordenadas_dnit.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_auditar_coordenadas_dnit(executar=True):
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

    if executar:
        main()


# ==========================================================================
# ETAPA: vincular_medicoes_dnit.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_vincular_medicoes_dnit(executar=True):
    """Vincula acidentes a medições individuais DNIT, com auditoria espacial.

    Usa SQLite para consultar candidatos por UF, BR e grade GPS. Não usa a média
    ou mediana de coordenadas de diferentes levantamentos. Preserva as fontes.
    """
    import csv
    import json
    import math
    import os
    import sqlite3
    from collections import Counter, defaultdict
    from pathlib import Path

    ROOT = Path(__file__).resolve().parents[2]
    BASE = ROOT / 'colabs' / 'ml_AcidentesRodoviarios'
    RUN = os.environ.get('ACIDENTES_RUN', '01')
    if RUN not in ('01', '02'):
        raise ValueError('ACIDENTES_RUN deve ser 01 ou 02')
    OUT = ROOT / 'projeto_revisado' / 'execucoes' / f'auditoria_medicoes_{RUN}'
    DNIT = (ROOT / 'projeto_revisado' / 'execucoes' / 'dnit_corrigido_2023_02' / 'dnit_2021_2025.csv'
            if RUN == '02' else BASE / 'dnit_2021_2025.csv')
    GRID = 0.01
    RADIUS_KM = 5.0


    def number(value):
        try: return float(value.replace(',', '.'))
        except (ValueError, AttributeError): return math.nan


    def haversine(a,b,c,d):
        a,b,c,d=map(math.radians,(a,b,c,d))
        h=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
        return 12742.0176*math.asin(min(1.,math.sqrt(h)))


    def main():
        OUT.mkdir(parents=True, exist_ok=True)
        db=sqlite3.connect(OUT/'medicoes.sqlite')
        db.execute('PRAGMA journal_mode=OFF')
        db.execute('PRAGMA synchronous=OFF')
        db.execute('CREATE TABLE IF NOT EXISTS medicoes (uf TEXT, br TEXT, km_min REAL, km_max REAL, lat REAL, lon REAL, ano INTEGER, lat_bin INTEGER, lon_bin INTEGER)')
        db.execute('DROP INDEX IF EXISTS idx_medicoes_grade')
        db.execute('DELETE FROM medicoes')
        invalid=Counter(); n=0; batch=[]
        with DNIT.open(newline='',encoding='utf-8') as source:
            for row in csv.DictReader(source):
                if RUN == '02' and row['icm_imputado'] == 'True':
                    invalid['medicao_sintetica_excluida'] += 1
                    continue
                lo,hi=sorted((number(row['km_inicial']),number(row['km_final'])))
                lat,lon=number(row['latitude']),number(row['longitude'])
                if not all(map(math.isfinite,(lo,hi,lat,lon))) or hi-lo>20:
                    invalid['km_ou_coordenada_invalido']+=1;continue
                if not (-35<=lat<=6 and -75<=lon<=-30):
                    invalid['coordenada_fora_brasil']+=1;continue
                batch.append((row['uf'],row['rodovia'],lo,hi,lat,lon,int(row['data'][:4]),math.floor(lat/GRID),math.floor(lon/GRID)))
                n+=1
                if len(batch)==10000:
                    db.executemany('INSERT INTO medicoes VALUES (?,?,?,?,?,?,?,?,?)',batch);batch.clear()
        if batch:db.executemany('INSERT INTO medicoes VALUES (?,?,?,?,?,?,?,?,?)',batch)
        db.commit()
        db.execute('CREATE INDEX IF NOT EXISTS idx_medicoes_grade ON medicoes (uf,br,lat_bin,lon_bin)')
        db.commit()

        sites=defaultdict(list)
        # Cada grupo retém uma observação real; arredondamento só remove posições
        # repetidas dentro de aproximadamente 100 metros do mesmo intervalo.
        for uf,br,lo,hi,lat,lon,years in db.execute('''
            SELECT uf,br,km_min,km_max,lat,lon,GROUP_CONCAT(DISTINCT ano) FROM medicoes
            GROUP BY uf,br,km_min,km_max,round(lat,3),round(lon,3)
        '''):
            sites[(uf,br,math.floor(lat/GRID),math.floor(lon/GRID))].append((lo,hi,lat,lon,tuple(map(int,years.split(',')))))
        unique_sites=sum(map(len,sites.values()))
        counts=defaultdict(Counter); gap_bins=Counter(); candidates_count=Counter()
        columns=['id','data_inversa','uf_prf','br_prf','km_prf','status','uf_dnit','br_dnit','km_min_dnit','km_max_dnit','lat_dnit','lon_dnit','ano_dnit','distancia_km','km_fora_intervalo','n_candidatos_5km']
        with (BASE/'prf_2021_2025.csv').open(newline='',encoding='utf-8') as source, \
             (OUT/'vinculos.csv').open('w',newline='',encoding='utf-8') as target:
            writer=csv.DictWriter(target,fieldnames=columns);writer.writeheader()
            for row in csv.DictReader(source):
                km,lat,lon=(number(row[k]) for k in ('km','latitude','longitude'))
                result={'id':row['id'],'data_inversa':row['data_inversa'],'uf_prf':row['uf'],'br_prf':row['br'],'km_prf':row['km']}
                if not all(map(math.isfinite,(km,lat,lon))):
                    result['status']='prf_invalido';writer.writerow(result);counts[row['data_inversa'][:4]][result['status']]+=1;continue
                lb,ob=math.floor(lat/GRID),math.floor(lon/GRID)
                near=[]
                for dx in range(-6,7):
                    for dy in range(-6,7):
                        for lo,hi,dlat,dlon,years in sites.get((row['uf'],row['br'],lb+dx,ob+dy),()):
                            if abs(lat-dlat)>0.05 or abs(lon-dlon)>0.06:
                                continue
                            dist=haversine(lat,lon,dlat,dlon)
                            if dist<=RADIUS_KM:
                                gap=max(lo-km,0,km-hi)
                                year=min(years,key=lambda y:abs(y-int(row['data_inversa'][:4])))
                                near.append((gap==0,dist,abs(year-int(row['data_inversa'][:4])),lo,hi,dlat,dlon,year,gap))
                if not near:result['status']='sem_medicao_ate_5km'
                else:
                    # Km correspondente tem prioridade; depois distância GPS e ano.
                    chosen=min(near,key=lambda p:(not p[0],p[1],p[2]))
                    match,dist,_,lo,hi,dlat,dlon,year,gap=chosen
                    result.update(status='associado_km_e_gps' if match else 'associado_so_gps',
                                  uf_dnit=row['uf'],br_dnit=row['br'],
                                  km_min_dnit=lo,km_max_dnit=hi,lat_dnit=dlat,lon_dnit=dlon,
                                  ano_dnit=year,distancia_km=round(dist,6),
                                  km_fora_intervalo=round(gap,3),n_candidatos_5km=len(near))
                    candidates_count['multiple' if len(near)>1 else 'one']+=1
                    if not match:
                        gap_bins['ate_1km' if gap<=1 else '1_a_10km' if gap<=10 else 'acima_10km']+=1
                counts[row['data_inversa'][:4]][result['status']]+=1
                writer.writerow(result)
        report={'method':'medições DNIT individuais, mesma UF e BR, GPS <=5 km; preferência por km correspondente',
                'dnit_valid_rows':n,'unique_spatial_sites':unique_sites,'dnit_invalid_rows':dict(invalid),
                'counts_by_year':{y:dict(v) for y,v in sorted(counts.items())},
                'gps_only_km_gap':dict(gap_bins),'candidate_multiplicity':dict(candidates_count)}
        (OUT/'resumo.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(report,ensure_ascii=False,indent=2))
        db.close()

    if executar:
        main()


# ==========================================================================
# ETAPA: auditar_segmentos_temporais.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_auditar_segmentos_temporais(executar=True):
    """Audita células UF/BR/GPS e disponibilidade anterior de pavimento."""
    import bisect
    import csv
    import json
    import math
    from collections import Counter, defaultdict
    from datetime import date
    from pathlib import Path

    ROOT=Path(__file__).resolve().parents[2]
    DATA=ROOT/'colabs'/'ml_AcidentesRodoviarios'
    LINK=ROOT/'projeto_revisado'/'execucoes'/'auditoria_medicoes_01'/'vinculos.csv'
    OUT=ROOT/'projeto_revisado'/'execucoes'/'auditoria_temporal_01'
    GRID=.05


    def month_index(value):
        return int(value[:4])*12+int(value[5:7])-1


    def cell(uf,br,lat,lon):
        return (uf,br,math.floor(float(lat)/GRID),math.floor(float(lon)/GRID))


    def main():
        measurements=defaultdict(set)
        with (DATA/'dnit_2021_2025.csv').open(newline='',encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['icm_imputado']=='True':continue
                lat,lon=float(row['latitude']),float(row['longitude'])
                if not(-35<=lat<=6 and -75<=lon<=-30):continue
                measurements[cell(row['uf'],row['rodovia'],lat,lon)].add(month_index(row['data']))
        measurements={k:sorted(v) for k,v in measurements.items()}
        positive=defaultdict(set)
        linked=Counter()
        with LINK.open(newline='',encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['status']!='associado_km_e_gps' or float(row['distancia_km'])>1:continue
                key=cell(row['uf_prf'],row['br_prf'],row['lat_dnit'],row['lon_dnit'])
                m=month_index(row['data_inversa'])
                positive[(key,m)].add(row['id'])
                linked['accidents']+=1
        months=[year*12+month-1 for year in range(2021,2026) for month in range(1,13)
                if year<2025 or month<=8]
        stats=defaultdict(Counter)
        age=Counter()
        for m in months:
            year=str(m//12)
            for key, observed in measurements.items():
                prior=bisect.bisect_left(observed,m)-1
                if prior<0:continue
                gap=m-observed[prior]
                p=int((key,m) in positive)
                stats[year]['cells_with_prior_icm']+=1
                stats[year]['positive_cells_with_prior_icm']+=p
                if gap<=12:
                    stats[year]['cells_with_icm_age_le_12m']+=1
                    stats[year]['positive_cells_icm_age_le_12m']+=p
                if gap<=24:
                    stats[year]['cells_with_icm_age_le_24m']+=1
                    stats[year]['positive_cells_icm_age_le_24m']+=p
                if p:age[gap]+=1
        total_positive_by_year=Counter()
        for (_,m) in positive:total_positive_by_year[str(m//12)]+=1
        report={'grid_degrees':GRID,'months':len(months),'unique_cells_with_real_dnit':len(measurements),
                'strict_accidents_within_1km':linked['accidents'],
                'positive_cells_by_year_before_eligibility':dict(total_positive_by_year),
                'availability_by_year':{y:dict(v) for y,v in sorted(stats.items())},
                'age_months_of_positive_cells':dict(sorted(age.items()))}
        OUT.mkdir(parents=True,exist_ok=True)
        (OUT/'resumo.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps({k:v for k,v in report.items() if k!='age_months_of_positive_cells'},ensure_ascii=False,indent=2))

    if executar:
        main()


# ==========================================================================
# ETAPA: construir_base_temporal.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_construir_base_temporal(executar=True):
    """Constrói base célula-mês com entradas disponíveis antes do mês previsto."""
    import bisect
    import csv
    import json
    import math
    import os
    import statistics
    from collections import Counter, defaultdict
    from pathlib import Path

    ROOT=Path(__file__).resolve().parents[2]
    DATA=ROOT/'colabs'/'ml_AcidentesRodoviarios'
    RUN=os.environ.get('ACIDENTES_RUN','01')
    if RUN not in ('01','02'):raise ValueError('ACIDENTES_RUN deve ser 01 ou 02')
    EXEC=ROOT/'projeto_revisado'/'execucoes'
    LINK=EXEC/f'auditoria_medicoes_{RUN}'/'vinculos.csv'
    OUT=EXEC/f'base_temporal_{RUN}'
    DNIT=(EXEC/'dnit_corrigido_2023_02'/'dnit_2021_2025.csv'
          if RUN=='02' else DATA/'dnit_2021_2025.csv')
    GRID=.05


    def month(value):return int(value[:4])*12+int(value[5:7])-1
    def name(value):return f'{value//12:04d}-{value%12+1:02d}'
    def cell(uf,br,lat,lon):return (uf,br,math.floor(float(lat)/GRID),math.floor(float(lon)/GRID))
    def number(v):
        try:return float(v)
        except (TypeError,ValueError):return math.nan
    def haversine(a,b,c,d):
        a,b,c,d=map(math.radians,(a,b,c,d))
        h=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
        return 12742.0176*math.asin(min(1,math.sqrt(h)))


    def main():
        pavement=defaultdict(lambda:[[],[],[]])
        source_months=defaultdict(set)
        with DNIT.open(newline='',encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if r['icm_imputado']=='True':continue
                lat,lon=number(r['latitude']),number(r['longitude'])
                if not(-35<=lat<=6 and -75<=lon<=-30):continue
                key=cell(r['uf'],r['rodovia'],lat,lon);m=month(r['data'])
                features=pavement[(key,m)]
                for i,col in enumerate(('icm','ic','ip')):
                    value=number(r[col])
                    if math.isfinite(value):features[i].append(value)
                source_months[key].add(m)
        monthly={k:tuple(statistics.median(v) if v else math.nan for v in values)
                 for k,values in pavement.items()}
        del pavement
        source_months={k:sorted(v) for k,v in source_months.items()}

        accidents=Counter()
        with LINK.open(newline='',encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if r['status']=='associado_km_e_gps' and float(r['distancia_km'])<=1:
                    accidents[(cell(r['uf_prf'],r['br_prf'],r['lat_dnit'],r['lon_dnit']),month(r['data_inversa']))]+=1

        climate={};stations={}
        with (DATA/'inmet_mensal_2021_2025.csv').open(newline='',encoding='utf-8') as f:
            for r in csv.DictReader(f):
                code=r['codigo_estacao'];stations[code]=(float(r['latitude_estacao']),float(r['longitude_estacao']))
                climate[(code,month(r['ano_mes']))]=(number(r['precipitacao_mm']),number(r['temperatura_media']))
        nearest={}
        for key in source_months:
            lat=(key[2]+.5)*GRID;lon=(key[3]+.5)*GRID
            code=min(stations,key=lambda c:haversine(lat,lon,*stations[c]))
            dist=haversine(lat,lon,*stations[code])
            nearest[key]=(code,dist)

        OUT.mkdir(parents=True,exist_ok=True)
        columns=['uf','br','lat_bin','lon_bin','ano_mes','icm','ic','ip','icm_idade_meses',
                 'estacao_inmet','dist_estacao_km','precipitacao_mes_anterior_mm',
                 'temperatura_mes_anterior_c','acidentes_mes_anterior','acidentes_12m_anteriores',
                 'num_acidentes','teve_acidente']
        counts=defaultdict(Counter);missing=Counter();duplicates=set()
        with (OUT/'celula_mes.csv').open('w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
            for m in range(month('2021-02'),month('2025-08')+1):
                for key,observed in source_months.items():
                    index=bisect.bisect_left(observed,m)-1
                    if index<0:continue
                    prior=observed[index];age=m-prior
                    if age>24:continue
                    values=monthly[(key,prior)]
                    if not math.isfinite(values[0]):continue
                    code,dist=nearest[key]
                    rain,temp=climate.get((code,m-1),(math.nan,math.nan))
                    if dist>300:missing['estacao_acima_300km']+=1;continue
                    if not math.isfinite(rain):missing['precipitacao_ausente']+=1
                    if not math.isfinite(temp):missing['temperatura_ausente']+=1
                    identity=(*key,m)
                    assert identity not in duplicates
                    duplicates.add(identity)
                    count=accidents[(key,m)]
                    row={'uf':key[0],'br':key[1],'lat_bin':key[2],'lon_bin':key[3],
                         'ano_mes':name(m),'icm':values[0],'ic':values[1],'ip':values[2],
                         'icm_idade_meses':age,'estacao_inmet':code,'dist_estacao_km':round(dist,3),
                         'precipitacao_mes_anterior_mm':rain if math.isfinite(rain) else '',
                         'temperatura_mes_anterior_c':temp if math.isfinite(temp) else '',
                         'acidentes_mes_anterior':accidents[(key,m-1)],
                         'acidentes_12m_anteriores':sum(accidents[(key,t)] for t in range(max(month('2021-01'),m-12),m)),
                         'num_acidentes':count,'teve_acidente':int(count>0)}
                    writer.writerow(row)
                    counts[name(m)[:4]]['rows']+=1
                    counts[name(m)[:4]]['positive']+=int(count>0)
                    counts[name(m)[:4]]['accidents']+=count
        summary={'unit':'UF + BR + célula de 0,05 grau + mês',
                 'features_time':'ICM/IC/IP de mês anterior ou mais antigo até 24 meses; INMET e acidentes anteriores',
                 'period':'2021-02 a 2025-08','rows':sum(c['rows'] for c in counts.values()),
                 'positive':sum(c['positive'] for c in counts.values()),
                 'counts_by_year':{y:dict(v) for y,v in sorted(counts.items())},
                 'missing_climate':dict(missing),'stations':len(stations)}
        (OUT/'resumo.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(summary,ensure_ascii=False,indent=2))

    if executar:
        main()


# ==========================================================================
# ETAPA: preparar_base_modelo.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_preparar_base_modelo(executar=True):
    """Remove zeros ambíguos e ajusta clima ausente somente no treino."""
    import csv
    import json
    import math
    import os
    import statistics
    from collections import Counter, defaultdict
    from pathlib import Path

    ROOT=Path(__file__).resolve().parents[2]
    RUN=ROOT/'projeto_revisado'/'execucoes'
    VERSION=os.environ.get('ACIDENTES_RUN','01')
    if VERSION not in ('01','02'):raise ValueError('ACIDENTES_RUN deve ser 01 ou 02')
    SOURCE=RUN/f'base_temporal_{VERSION}'/'celula_mes.csv'
    LINK=RUN/f'auditoria_medicoes_{VERSION}'/'vinculos.csv'
    OUT=RUN/f'base_modelo_{VERSION}'
    CLIMATE=('precipitacao_mes_anterior_mm','temperatura_mes_anterior_c')


    def key_link(row):
        return (row['uf_prf'],row['br_prf'],math.floor(float(row['lat_dnit'])/.05),
                math.floor(float(row['lon_dnit'])/.05),row['data_inversa'][:7])


    def key_base(row):
        return (row['uf'],row['br'],int(row['lat_bin']),int(row['lon_bin']),row['ano_mes'])


    def split(month):
        return 'treino' if month<='2023-12' else 'validacao' if month<='2024-12' else 'teste'


    def main():
        questionable=set()
        with LINK.open(newline='',encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['status']=='associado_so_gps' or (row['status']=='associado_km_e_gps' and float(row['distancia_km'])>1):
                    questionable.add(key_link(row))

        train_values=defaultdict(list)
        train_global=defaultdict(list)
        removed=Counter()
        with SOURCE.open(newline='',encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['teve_acidente']=='0' and key_base(row) in questionable:
                    removed[split(row['ano_mes'])]+=1
                    continue
                if split(row['ano_mes'])!='treino':continue
                season=row['ano_mes'][5:7]
                for col in CLIMATE:
                    if row[col]:
                        value=float(row[col]);train_values[(season,col)].append(value);train_global[col].append(value)
        medians={f'{season}_{col}':statistics.median(values)
                 for (season,col),values in train_values.items()}
        global_medians={col:statistics.median(values) for col,values in train_global.items()}

        OUT.mkdir(parents=True,exist_ok=True)
        counts=defaultdict(Counter)
        with SOURCE.open(newline='',encoding='utf-8') as source, \
             (OUT/'dados.csv').open('w',newline='',encoding='utf-8') as target:
            reader=csv.DictReader(source)
            fields=reader.fieldnames+['conjunto','mes_do_ano','chuva_imputada','temperatura_imputada']
            writer=csv.DictWriter(target,fieldnames=fields);writer.writeheader()
            for row in reader:
                period=split(row['ano_mes'])
                if row['teve_acidente']=='0' and key_base(row) in questionable:continue
                row['conjunto']=period;row['mes_do_ano']=int(row['ano_mes'][5:7])
                for col,flag in zip(CLIMATE,('chuva_imputada','temperatura_imputada')):
                    missing=not bool(row[col]);row[flag]=int(missing)
                    if missing:
                        row[col]=medians.get(f'{row["ano_mes"][5:7]}_{col}',global_medians[col])
                        counts[period][flag]+=1
                counts[period]['rows']+=1
                counts[period]['positive']+=int(row['teve_acidente'])
                writer.writerow(row)
        summary={'rule':'remover zeros tocados por acidente de vinculo menos estrito; clima imputado pela mediana do mes do ano ajustada somente no treino',
                 'removed_ambiguous_zeros':dict(removed),
                 'train_climate_monthly_medians':medians,'train_climate_global_medians':global_medians,
                 'counts':{p:dict(v) for p,v in counts.items()}}
        (OUT/'resumo.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps({'removed_ambiguous_zeros':summary['removed_ambiguous_zeros'],
                          'counts':summary['counts']},ensure_ascii=False,indent=2))

    if executar:
        main()


# ==========================================================================
# ETAPA: auditar_cobertura_base.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_auditar_cobertura_base(executar=True):
    """Resume cobertura PRF-DNIT e dados faltantes da base temporal por ano e UF."""
    import csv
    import json
    from collections import Counter, defaultdict
    from pathlib import Path

    ROOT=Path(__file__).resolve().parents[2]
    DATA=ROOT/'colabs'/'ml_AcidentesRodoviarios'
    RUN=ROOT/'projeto_revisado'/'execucoes'
    OUT=RUN/'auditoria_cobertura_01'


    def year_month(value):return value[:7]
    def in_scope(value):return '2021-02'<=year_month(value)<='2025-08'


    def main():
        prf=defaultdict(Counter)
        with (DATA/'prf_2021_2025.csv').open(newline='',encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if in_scope(r['data_inversa']):prf[(r['data_inversa'][:4],r['uf'])]['all']+=1
        linked=defaultdict(Counter)
        with (RUN/'auditoria_medicoes_01'/'vinculos.csv').open(newline='',encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if not in_scope(r['data_inversa']):continue
                target=linked[(r['data_inversa'][:4],r['uf_prf'])]
                if r['status']=='associado_km_e_gps':
                    target['strict_5km']+=1
                    if float(r['distancia_km'])<=1:target['strict_1km']+=1
                elif r['status']=='associado_so_gps':target['gps_only_5km']+=1
        base=defaultdict(Counter)
        with (RUN/'base_temporal_01'/'celula_mes.csv').open(newline='',encoding='utf-8') as f:
            for r in csv.DictReader(f):
                c=base[(r['ano_mes'][:4],r['uf'])]
                c['cells_months']+=1
                c['positive_cells_months']+=int(r['teve_acidente'])
                c['linked_accidents_in_base']+=int(r['num_acidentes'])
                c['missing_rain']+=not bool(r['precipitacao_mes_anterior_mm'])
                c['missing_temperature']+=not bool(r['temperatura_mes_anterior_c'])
                c['icm_age_gt_12']+=int(r['icm_idade_meses'])>12
        keys=sorted(set(prf)|set(linked)|set(base))
        rows=[]
        for y,uf in keys:
            rows.append({'year':y,'uf':uf,**dict(prf[(y,uf)]),**dict(linked[(y,uf)]),**dict(base[(y,uf)])})
        cols=['year','uf','all','strict_5km','strict_1km','gps_only_5km','cells_months',
              'positive_cells_months','linked_accidents_in_base','missing_rain',
              'missing_temperature','icm_age_gt_12']
        OUT.mkdir(parents=True,exist_ok=True)
        with (OUT/'por_ano_uf.csv').open('w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=cols);writer.writeheader()
            for r in rows:writer.writerow({c:r.get(c,0) for c in cols})
        annual=defaultdict(Counter)
        for r in rows:
            annual[r['year']].update({c:r.get(c,0) for c in cols[2:]})
        report={'period':'2021-02 a 2025-08',
                'by_year':{y:dict(v) for y,v in sorted(annual.items())},
                'lowest_coverage_uf':sorted(({'uf':uf,'prf':sum(prf[(y,uf)]['all'] for y in annual),
                                             'strict_1km':sum(linked[(y,uf)]['strict_1km'] for y in annual)}
                                            for uf in {u for _,u in keys}),
                                           key=lambda r:r['strict_1km']/r['prf'] if r['prf'] else 1)[:10]}
        (OUT/'resumo.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(report,ensure_ascii=False,indent=2))

    if executar:
        main()


# ==========================================================================
# ETAPA: auditar_dnit_2023.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_auditar_dnit_2023(executar=True):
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

    if executar:
        main()


ETAPAS = ['inventariar', 'vincular_prf_dnit', 'diagnosticar_cobertura', 'examinar_amostras', 'auditar_coordenadas_dnit', 'vincular_medicoes_dnit', 'auditar_segmentos_temporais', 'construir_base_temporal', 'preparar_base_modelo', 'auditar_cobertura_base', 'auditar_dnit_2023']

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Auditorias e correções históricas')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--etapa', choices=ETAPAS)
    group.add_argument('--todas', action='store_true')
    args = parser.parse_args()
    for nome in ETAPAS if args.todas else [args.etapa]:
        if nome in ('vincular_medicoes_dnit', 'construir_base_temporal', 'preparar_base_modelo'):
            os.environ['ACIDENTES_RUN'] = '01'
        print(f'\n### Executando {nome}', flush=True)
        globals()['etapa_' + nome]()
