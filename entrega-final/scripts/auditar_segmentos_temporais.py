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


if __name__=='__main__':main()
