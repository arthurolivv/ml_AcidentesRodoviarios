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


if __name__=='__main__':main()
