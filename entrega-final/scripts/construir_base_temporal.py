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


if __name__=='__main__':main()
