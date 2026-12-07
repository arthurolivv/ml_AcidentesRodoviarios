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


if __name__=='__main__':main()
