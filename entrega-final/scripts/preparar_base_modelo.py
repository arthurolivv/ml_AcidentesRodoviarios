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


if __name__=='__main__':main()
