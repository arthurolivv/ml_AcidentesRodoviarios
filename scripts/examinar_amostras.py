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


if __name__=='__main__':main()
