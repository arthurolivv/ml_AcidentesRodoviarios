"""Monólito de apresentação. Os blocos abaixo preservam o código dos scripts originais.
A única adaptação interna é eliminar o bloco __main__ de cada script e passar
as funções antes importadas entre as etapas. Cada função mantém seu escopo,
para que constantes e nomes iguais de scripts diferentes não colidam.
Execute a partir de qualquer diretório: os caminhos vêm de __file__.
"""
import argparse
import os


# ==========================================================================
# ETAPA: corrigir_dnit_2023.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_corrigir_dnit_2023(executar=True):
    """Acrescenta medições reais de setembro/2023 sem alterar o checkpoint histórico."""
    import csv
    import datetime as dt
    import json
    import math
    import re
    from collections import Counter
    from pathlib import Path

    ROOT = Path(__file__).resolve().parents[2]
    DATA = ROOT / 'colabs' / 'ml_AcidentesRodoviarios'
    SOURCE = DATA / 'dnit_2021_2025.csv'
    RAW = next((DATA / 'data_AcidentesRodoviarios' / 'qualidade_rodovias' / '2023').glob('icm-09*'))
    OUT = ROOT / 'projeto_revisado' / 'execucoes' / 'dnit_corrigido_2023_02'
    TARGET = OUT / 'dnit_2021_2025.csv'


    def number(value):
        return float(value.replace(',', '.'))


    def date(value):
        value = value.strip()
        if value.isdigit() and 1000 < int(value) < 60000:
            return (dt.date(1899, 12, 30) + dt.timedelta(days=int(value))).isoformat()
        return dt.datetime.strptime(value, '%d/%m/%Y').date().isoformat()


    def main():
        OUT.mkdir(parents=True, exist_ok=True)
        counts = Counter()
        with SOURCE.open(newline='', encoding='utf-8') as source, \
             RAW.open(newline='', encoding='utf-8-sig') as raw, \
             TARGET.open('w', newline='', encoding='utf-8') as target:
            reader = csv.DictReader(source)
            writer = csv.DictWriter(target, fieldnames=reader.fieldnames)
            writer.writeheader()
            for row in reader:
                writer.writerow(row)
                counts['linhas_preservadas'] += 1
            for row in csv.DictReader(raw):
                counts['linhas_setembro_brutas'] += 1
                try:
                    uf = row['UF'].strip().upper()
                    br = re.search(r'\d+', row['Rodovia']).group()
                    km1, km2 = number(row['km inicial']), number(row['km final'])
                    lat, lon = number(row['Latitude']), number(row['Longitude'])
                    icm = number(row['ICM'])
                    ic, ip = number(row['ICC']), number(row['ICP'])
                    day = date(row['Data'])
                    if not all(map(math.isfinite, (km1, km2, lat, lon, icm, ic, ip))):
                        raise ValueError('valor nao finito')
                    if day[:7] != '2023-09':
                        raise ValueError('data fora de setembro')
                except (ValueError, TypeError, AttributeError, OverflowError):
                    counts['rejeitadas_campos'] += 1
                    continue
                if not (-35 <= lat <= 6 and -75 <= lon <= -30):
                    counts['rejeitadas_gps'] += 1
                    continue
                writer.writerow({
                    'uf': uf, 'rodovia': br, 'km_inicial': km1, 'km_final': km2,
                    'data': day, 'latitude': lat, 'longitude': lon,
                    'extensao_km': row['Extensão (km)'].replace(',', '.'),
                    'ic': ic, 'ip': ip, 'icm': icm,
                    'observacao': row['Observação'], 'sentido': '', 'contrato': '',
                    'icm_imputado': 'False',
                })
                counts['medicoes_setembro_adicionadas'] += 1
        report = {
            'fonte_checkpoint': str(SOURCE.relative_to(ROOT)),
            'fonte_setembro': str(RAW.relative_to(ROOT)),
            'saida': str(TARGET.relative_to(ROOT)),
            'regra': 'preserva checkpoint; acrescenta linhas setembro 2023 com ICM, IC, IP, data e GPS validos; sem deduplicacao entre fontes',
            'contagens': dict(counts),
        }
        (OUT / 'resumo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=2))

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
# ETAPA: treinar_referencia.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_treinar_referencia(executar=True):
    """Treina referencias binárias sem dependências externas; preserva 2025 para teste final."""
    import csv
    import json
    import math
    import os
    import random
    from pathlib import Path

    ROOT = Path(__file__).resolve().parents[1]
    RUN = os.environ.get('ACIDENTES_RUN', '01')
    if RUN not in ('01', '02'):
        raise ValueError('ACIDENTES_RUN deve ser 01 ou 02')
    SOURCE = ROOT / 'execucoes' / f'base_modelo_{RUN}' / 'dados.csv'
    OUT = ROOT / 'execucoes' / f'modelo_referencia_{RUN}'

    FEATURES = (
        'icm', 'icm_idade_meses', 'log_chuva_anterior', 'temperatura_mes_anterior_c',
        'log_acidentes_mes_anterior', 'mes_seno', 'mes_cosseno',
        'chuva_imputada', 'temperatura_imputada',
    )
    HISTORY_FEATURES = ('log_acidentes_mes_anterior',)


    def features(row):
        month = int(row['mes_do_ano'])
        angle = 2 * math.pi * (month - 1) / 12
        rain = max(0.0, float(row['precipitacao_mes_anterior_mm']))
        return (
            float(row['icm']), float(row['icm_idade_meses']), math.log1p(rain),
            float(row['temperatura_mes_anterior_c']),
            math.log1p(int(row['acidentes_mes_anterior'])),
            math.sin(angle), math.cos(angle),
            float(row['chuva_imputada']), float(row['temperatura_imputada']),
        )


    def read_data():
        data = {'treino': [], 'validacao': []}
        with SOURCE.open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                group = row['conjunto']
                if group in data:  # 2025 não é lido nem usado em escolhas do modelo.
                    data[group].append((features(row), int(row['teve_acidente'])))
        return data


    def standardize(train, valid, indexes):
        n = len(train)
        means = [sum(x[j] for x, _ in train) / n for j in indexes]
        scales = [math.sqrt(sum((x[j] - mu) ** 2 for x, _ in train) / n)
                  for j, mu in zip(indexes, means)]
        scales = [s if s > 1e-12 else 1.0 for s in scales]

        def transform(rows):
            return [(tuple((x[j] - mu) / scale for j, mu, scale in
                           zip(indexes, means, scales)), y) for x, y in rows]

        return transform(train), transform(valid), means, scales


    def sigmoid(z):
        if z >= 0:
            return 1 / (1 + math.exp(-z))
        e = math.exp(z)
        return e / (1 + e)


    def fit(train, dimensions, prevalence):
        """Descida de gradiente em minibatches, ordem aleatória e semente fixas."""
        weights = [math.log(prevalence / (1 - prevalence))] + [0.0] * dimensions
        indices = list(range(len(train)))
        randomizer = random.Random(20261121)
        history = []
        for epoch in range(16):
            randomizer.shuffle(indices)
            learning_rate = 0.12 / (1 + 0.18 * epoch)
            for start in range(0, len(indices), 1024):
                batch = indices[start:start + 1024]
                gradient = [0.0] * (dimensions + 1)
                for i in batch:
                    x, y = train[i]
                    error = sigmoid(weights[0] + sum(a * b for a, b in zip(weights[1:], x))) - y
                    gradient[0] += error
                    for j in range(dimensions):
                        gradient[j + 1] += error * x[j]
                weights[0] -= learning_rate * gradient[0] / len(batch)
                for j in range(1, dimensions + 1):
                    weights[j] -= learning_rate * (gradient[j] / len(batch) + 0.0001 * weights[j])
            history.append({'epoca': epoch + 1, 'taxa_aprendizado': learning_rate})
        return weights, history


    def predict(rows, weights):
        return [sigmoid(weights[0] + sum(a * b for a, b in zip(weights[1:], x)))
                for x, _ in rows]


    def metrics(labels, scores):
        n = len(labels)
        positives = sum(labels)
        negatives = n - positives
        order = sorted(range(n), key=lambda i: scores[i], reverse=True)
        tp = 0
        ap_sum = 0.0
        rank_sum = 0.0
        # Empates recebem ranking médio no cálculo da AUC ROC.
        ascending = sorted(range(n), key=lambda i: scores[i])
        at = 0
        while at < n:
            end = at + 1
            while end < n and scores[ascending[end]] == scores[ascending[at]]:
                end += 1
            rank_sum += sum(labels[ascending[i]] for i in range(at, end)) * (at + 1 + end) / 2
            at = end
        top_n = max(1, math.ceil(n * 0.1))
        # Agrupar escores iguais impede que a ordem original das linhas altere AP.
        at = 0
        while at < n:
            end = at + 1
            while end < n and scores[order[end]] == scores[order[at]]:
                end += 1
            group_tp = sum(labels[order[i]] for i in range(at, end))
            tp += group_tp
            ap_sum += group_tp * tp / end
            at = end
        cutoff = scores[order[top_n - 1]]
        above = sum(s > cutoff for s in scores)
        above_tp = sum(y for y, s in zip(labels, scores) if s > cutoff)
        tied = sum(s == cutoff for s in scores)
        tied_tp = sum(y for y, s in zip(labels, scores) if s == cutoff)
        # Expectativa sob desempate aleatório quando o corte atravessa um empate.
        top_tp = above_tp + (top_n - above) * tied_tp / tied
        return {
            'linhas': n, 'positivos': positives, 'prevalencia': positives / n,
            'auc_roc': (rank_sum - positives * (positives + 1) / 2) / (positives * negatives),
            'average_precision': ap_sum / positives,
            'brier': (sum((s - y) ** 2 for s, y in zip(scores, labels)) / n
                      if all(0 <= s <= 1 for s in scores) else None),
            'top_10_porcento': {'linhas': top_n, 'positivos_esperados': top_tp,
             'precisao': top_tp / top_n, 'captura': top_tp / positives,
             'ganho_sobre_prevalencia': (top_tp / top_n) / (positives / n),
             'desempate_aleatorio': tied > 1},
        }


    def train_model(name, indexes, data, prevalence):
        train, valid, means, scales = standardize(data['treino'], data['validacao'], indexes)
        weights, history = fit(train, len(indexes), prevalence)
        scores = predict(valid, weights)
        labels = [y for _, y in valid]
        return {
            'variaveis': [FEATURES[j] for j in indexes],
            'media_treino': means, 'desvio_treino': scales,
            'pesos': weights, 'epocas': history,
            'validacao': metrics(labels, scores),
        }


    def main():
        data = read_data()
        n_train = len(data['treino'])
        positives = sum(y for _, y in data['treino'])
        prevalence = positives / n_train
        labels = [y for _, y in data['validacao']]
        history_scores = [x[4] for x, _ in data['validacao']]
        results = {
            'fonte': str(SOURCE.relative_to(ROOT)),
            'alvo': 'ao menos um acidente PRF estritamente vinculado na celula durante o mes',
            'divisao': 'treino 2021-02 a 2023-12; validacao 2024; 2025 reservado',
            'treino': {'linhas': n_train, 'positivos': positives, 'prevalencia': prevalence},
            'referencias': {
                'prevalencia_constante_treino': metrics(labels, [prevalence] * len(labels)),
                'contagem_mes_anterior': metrics(labels, history_scores),
            },
            'modelos': {
                'historico_logistico': train_model('historico', [FEATURES.index(f) for f in HISTORY_FEATURES], data, prevalence),
                'completo_logistico': train_model('completo', list(range(len(FEATURES))), data, prevalence),
            },
        }
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / 'resultado.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({
            'treino': results['treino'],
            'validacao': {k: {'average_precision': v['average_precision'],
                              'auc_roc': v['auc_roc'], 'top_10_porcento': v['top_10_porcento']}
                          for k, v in {**results['referencias'], **{k: v['validacao'] for k, v in results['modelos'].items()}}.items()},
        }, ensure_ascii=False, indent=2))

    if executar:
        main()
    return features, metrics, sigmoid


# ==========================================================================
# ETAPA: avaliar_robustez_2024.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_avaliar_robustez_2024(features, metrics, sigmoid, executar=True):
    """Avalia estabilidade em 2024 e o efeito de duplicatas DNIT de setembro/2023."""
    import csv
    import datetime as dt
    import json
    import math
    import re
    import statistics
    from collections import Counter, defaultdict
    from pathlib import Path


    ROOT = Path(__file__).resolve().parents[2]
    EXEC = ROOT / 'projeto_revisado' / 'execucoes'
    DATA = ROOT / 'colabs' / 'ml_AcidentesRodoviarios'
    BASE = EXEC / 'base_modelo_02' / 'dados.csv'
    MODEL = EXEC / 'modelo_referencia_02' / 'resultado.json'
    RAW = next((DATA / 'data_AcidentesRodoviarios' / 'qualidade_rodovias' / '2023').glob('icm-09*'))
    OUT = EXEC / 'robustez_2024_02'


    def predict(raw_features, model):
        x = [(raw_features[j] - mean) / scale
             for j, mean, scale in zip(range(len(raw_features)), model['media_treino'], model['desvio_treino'])]
        return sigmoid(model['pesos'][0] + sum(a * b for a, b in zip(x, model['pesos'][1:])))


    def score(row, model):
        values = features(row)
        names = model['variaveis']
        all_names = ('icm', 'icm_idade_meses', 'log_chuva_anterior', 'temperatura_mes_anterior_c',
                     'log_acidentes_mes_anterior', 'mes_seno', 'mes_cosseno',
                     'chuva_imputada', 'temperatura_imputada')
        selected = tuple(values[all_names.index(name)] for name in names)
        return predict(selected, model)


    def month_number(value):
        return int(value[:4]) * 12 + int(value[5:7]) - 1


    def segment_key(uf, br, km1, km2, day):
        return uf, br, float(km1), float(km2), day


    def cell_key(uf, br, lat, lon):
        return uf, br, math.floor(float(lat) / .05), math.floor(float(lon) / .05)


    def date(value):
        value = value.strip()
        if value.isdigit() and 1000 < int(value) < 60000:
            return (dt.date(1899, 12, 30) + dt.timedelta(days=int(value))).isoformat()
        return dt.datetime.strptime(value, '%d/%m/%Y').date().isoformat()


    def duplicate_sensitivity():
        existing = set()
        all_values = defaultdict(list)
        without_overlap = defaultdict(list)
        with (DATA / 'dnit_2021_2025.csv').open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['icm_imputado'] != 'False' or row['data'][:7] != '2023-09':
                    continue
                key = segment_key(row['uf'], row['rodovia'], row['km_inicial'], row['km_final'], row['data'][:10])
                existing.add(key)
                try:
                    lat, lon, icm = (float(row[k]) for k in ('latitude', 'longitude', 'icm'))
                    if not (-35 <= lat <= 6 and -75 <= lon <= -30):
                        continue
                except ValueError:
                    continue
                cell = cell_key(row['uf'], row['rodovia'], lat, lon)
                all_values[cell].append(icm)
                without_overlap[cell].append(icm)

        counts = Counter()
        with RAW.open(newline='', encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                try:
                    uf = row['UF'].strip().upper()
                    br = re.search(r'\d+', row['Rodovia']).group()
                    km1, km2 = (float(row[k].replace(',', '.')) for k in ('km inicial', 'km final'))
                    lat, lon, icm = (float(row[k].replace(',', '.')) for k in ('Latitude', 'Longitude', 'ICM'))
                    day = date(row['Data'])
                    if not (-35 <= lat <= 6 and -75 <= lon <= -30) or day[:7] != '2023-09':
                        continue
                except (ValueError, AttributeError, TypeError):
                    continue
                cell = cell_key(uf, br, lat, lon)
                all_values[cell].append(icm)
                counts['raw_valid'] += 1
                if segment_key(uf, br, km1, km2, day) in existing:
                    counts['raw_overlap_rows'] += 1
                else:
                    without_overlap[cell].append(icm)
        median_all = {key: statistics.median(values) for key, values in all_values.items()}
        median_dedup = {key: statistics.median(values) for key, values in without_overlap.items()}
        affected_cells = {key for key in median_all if median_all[key] != median_dedup.get(key)}
        counts['september_cells'] = len(median_all)
        counts['cells_with_changed_median'] = len(affected_cells)
        counts['max_absolute_median_change'] = max((abs(median_all[k] - median_dedup[k]) for k in affected_cells), default=0)
        return counts, median_all, median_dedup


    def main():
        stored = json.loads(MODEL.read_text(encoding='utf-8'))['modelos']
        groups = defaultdict(list)
        data = []
        with BASE.open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['conjunto'] != 'validacao':
                    continue
                label = int(row['teve_acidente'])
                history = score(row, stored['historico_logistico'])
                full = score(row, stored['completo_logistico'])
                item = (label, history, full)
                groups[('UF', row['uf'])].append(item)
                groups[('idade_icm', '1_a_12' if int(row['icm_idade_meses']) <= 12 else '13_a_24')].append(item)
                groups[('clima', 'preenchido' if row['chuva_imputada'] == '1' or row['temperatura_imputada'] == '1' else 'observado')].append(item)
                groups[('trimestre', f'T{(int(row["mes_do_ano"])-1)//3+1}')].append(item)
                data.append((row, label, history, full))

        summaries = []
        for (dimension, group), items in sorted(groups.items()):
            labels = [item[0] for item in items]
            if not 0 < sum(labels) < len(labels):
                continue
            old = metrics(labels, [item[1] for item in items])
            new = metrics(labels, [item[2] for item in items])
            summaries.append({
                'dimensao': dimension, 'grupo': group, 'linhas': len(labels),
                'positivos': sum(labels), 'prevalencia': old['prevalencia'],
                'ap_historico': old['average_precision'], 'ap_completo': new['average_precision'],
                'delta_ap': new['average_precision'] - old['average_precision'],
                'auc_historico': old['auc_roc'], 'auc_completo': new['auc_roc'],
                'brier_historico': old['brier'], 'brier_completo': new['brier'],
                'captura_top10_historico': old['top_10_porcento']['captura'],
                'captura_top10_completo': new['top_10_porcento']['captura'],
            })

        duplicate_counts, current_icm, dedup_icm = duplicate_sensitivity()
        affected = Counter()
        alternate_scores = []
        labels = []
        original_scores = []
        for row, label, _, full in data:
            key = (row['uf'], row['br'], int(row['lat_bin']), int(row['lon_bin']))
            prior = month_number(row['ano_mes']) - int(row['icm_idade_meses'])
            alternate = full
            if prior == month_number('2023-09') and key in current_icm:
                affected['validacao_usa_setembro'] += 1
                if current_icm[key] != dedup_icm[key]:
                    affected['validacao_icm_mudaria'] += 1
                    changed = dict(row)
                    changed['icm'] = str(dedup_icm[key])
                    alternate = score(changed, stored['completo_logistico'])
            labels.append(label)
            original_scores.append(full)
            alternate_scores.append(alternate)
        with BASE.open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['conjunto'] != 'treino':
                    continue
                key = (row['uf'], row['br'], int(row['lat_bin']), int(row['lon_bin']))
                prior = month_number(row['ano_mes']) - int(row['icm_idade_meses'])
                if prior == month_number('2023-09') and key in current_icm:
                    affected['treino_usa_setembro'] += 1
                    if current_icm[key] != dedup_icm[key]:
                        affected['treino_icm_mudaria'] += 1
        original_metrics = metrics(labels, original_scores)
        alternate_metrics = metrics(labels, alternate_scores)
        report = {
            'escopo': 'somente validacao de 2024, modelos e parametros congelados da execucao 02',
            'grupos': summaries,
            'duplicatas_setembro': {**dict(duplicate_counts), **dict(affected),
                                     'regra': 'remove linhas brutas com mesma UF, BR, intervalo km e data ja presentes no checkpoint',
                                     'validacao_modelo_congelado': {
                                         'ap_atual': original_metrics['average_precision'],
                                         'ap_sem_sobreposicao': alternate_metrics['average_precision'],
                                         'auc_atual': original_metrics['auc_roc'],
                                         'auc_sem_sobreposicao': alternate_metrics['auc_roc'],
                                         'brier_atual': original_metrics['brier'],
                                         'brier_sem_sobreposicao': alternate_metrics['brier'],
                                     }},
            'limite': 'sensibilidade de duplicatas altera apenas ICM na validacao; nao reentreina modelo nem recalcula vinculos',
        }
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / 'resumo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        with (OUT / 'por_grupo.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(summaries[0]))
            writer.writeheader()
            writer.writerows(summaries)
        print(json.dumps({'grupos': len(summaries), 'ufs_delta_ap_negativo': [s['grupo'] for s in summaries
                          if s['dimensao'] == 'UF' and s['delta_ap'] < 0],
                          'duplicatas_setembro': report['duplicatas_setembro']}, ensure_ascii=False, indent=2))

    if executar:
        main()
    return score


# ==========================================================================
# ETAPA: avaliar_calibracao_2024.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_avaliar_calibracao_2024(score, executar=True):
    """Confere probabilidades e fixa faixas de risco em 2024, sem ler o teste de 2025."""
    import csv
    import json
    import math
    from collections import defaultdict
    from pathlib import Path


    ROOT = Path(__file__).resolve().parents[1]
    BASE = ROOT / 'execucoes' / 'base_modelo_02' / 'dados.csv'
    MODEL = ROOT / 'execucoes' / 'modelo_referencia_02' / 'resultado.json'
    OUT = ROOT / 'execucoes' / 'calibracao_2024_02'
    EDGES = (0.0, .05, .10, .20, .30, .50, .70, 1.0)


    def summarize(items, label):
        n = len(items)
        positives = sum(y for y, _ in items)
        predicted = sum(p for _, p in items) / n
        observed = positives / n
        return {'grupo': label, 'linhas': n, 'positivos': positives,
                'previsto_medio': predicted, 'observado': observed,
                'diferenca_observado_menos_previsto': observed - predicted}


    def probability_bins(rows):
        groups = defaultdict(list)
        for y, p in rows:
            index = next(i for i in range(len(EDGES) - 1)
                         if EDGES[i] <= p < EDGES[i + 1] or i == len(EDGES) - 2)
            groups[index].append((y, p))
        return [summarize(groups[i], f'{EDGES[i]:.2f} a {EDGES[i+1]:.2f}')
                for i in range(len(EDGES) - 1) if groups[i]]


    def quantile(values, fraction):
        ordered = sorted(values)
        return ordered[min(len(ordered) - 1, math.ceil(len(ordered) * fraction) - 1)]


    def main():
        models = json.loads(MODEL.read_text(encoding='utf-8'))['modelos']
        items = {'historico_logistico': [], 'completo_logistico': []}
        by_uf = defaultdict(list)
        by_age = defaultdict(list)
        with BASE.open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['conjunto'] != 'validacao':
                    continue
                y = int(row['teve_acidente'])
                for name, model in models.items():
                    predicted = score(row, model)
                    items[name].append((y, predicted))
                    if name == 'completo_logistico':
                        by_uf[row['uf']].append((y, predicted))
                        by_age['1_a_12' if int(row['icm_idade_meses']) <= 12 else '13_a_24'].append((y, predicted))

        reports = {}
        bins = []
        for name, rows in items.items():
            cells = probability_bins(rows)
            ece = sum(b['linhas'] * abs(b['diferenca_observado_menos_previsto']) for b in cells) / len(rows)
            total = summarize(rows, 'todos')
            reports[name] = {
                'total': total, 'erro_medio_absoluto_por_faixa': ece,
                'brier': sum((p - y) ** 2 for y, p in rows) / len(rows),
                'faixas_probabilidade': cells,
            }
            bins.extend({'modelo': name, **b} for b in cells)

        full = items['completo_logistico']
        low_cut = quantile([p for _, p in full], .50)
        high_cut = quantile([p for _, p in full], .90)
        bands = defaultdict(list)
        for y, p in full:
            label = 'baixo' if p <= low_cut else 'intermediario' if p <= high_cut else 'alto'
            bands[label].append((y, p))
        risk_bands = [summarize(bands[name], name) for name in ('baixo', 'intermediario', 'alto')]
        uf_calibration = [summarize(by_uf[uf], uf) for uf in sorted(by_uf)]
        age_calibration = [summarize(by_age[age], age) for age in ('1_a_12', '13_a_24')]
        report = {
            'escopo': 'somente validacao de 2024; 2025 nao lido',
            'comparacao': reports,
            'faixas_risco_candidato': {'limite_baixo': low_cut, 'limite_alto': high_cut,
                                       'regra': 'baixo ate percentil 50; intermediario ate percentil 90; alto acima do percentil 90 do escore completo em 2024',
                                       'grupos': risk_bands},
            'calibracao_por_uf': uf_calibration,
            'calibracao_por_idade_icm': age_calibration,
            'nota': 'faixas sao descritivas e limites fixados em 2024; desempenho fora de 2024 ainda nao testado',
        }
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / 'resumo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        with (OUT / 'faixas_probabilidade.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(bins[0]))
            writer.writeheader()
            writer.writerows(bins)
        with (OUT / 'faixas_risco.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(risk_bands[0]))
            writer.writeheader()
            writer.writerows(risk_bands)
        with (OUT / 'calibracao_por_uf.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(uf_calibration[0]))
            writer.writeheader()
            writer.writerows(uf_calibration)
        print(json.dumps({'comparacao': {name: {'total': r['total'],
                                                 'erro_medio_absoluto_por_faixa': r['erro_medio_absoluto_por_faixa'],
                                                 'brier': r['brier']}
                                          for name, r in reports.items()},
                          'faixas_risco_candidato': report['faixas_risco_candidato']},
                         ensure_ascii=False, indent=2))

    if executar:
        main()


# ==========================================================================
# ETAPA: avaliar_teste_2025.py — código original preservado dentro desta função.
# ==========================================================================
def etapa_avaliar_teste_2025(score, metrics, executar=True):
    """Avalia uma única vez o teste temporal usando o protocolo fixado em 2024."""
    import csv
    import hashlib
    import json
    from collections import defaultdict
    from pathlib import Path


    ROOT = Path(__file__).resolve().parents[2]
    EXEC = ROOT / 'projeto_revisado' / 'execucoes'
    PROTOCOL = EXEC / 'protocolo_teste_2025_02.json'
    OUT = EXEC / 'teste_2025_02'


    def sha256(path):
        digest = hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda: f.read(1024 * 1024), b''):
                digest.update(block)
        return digest.hexdigest()


    def summarize_band(name, items, all_positives):
        n = len(items)
        positive = sum(y for y, _ in items)
        return {'faixa': name, 'linhas': n, 'positivos': positive,
                'frequencia_observada': positive / n if n else None,
                'escore_medio': sum(p for _, p in items) / n if n else None,
                'proporcao_de_todos_positivos': positive / all_positives if all_positives else None}


    def main():
        protocol = json.loads(PROTOCOL.read_text(encoding='utf-8'))
        for name, filename in protocol['arquivos'].items():
            actual = sha256(ROOT / filename)
            if actual != protocol['sha256'][name]:
                raise RuntimeError(f'Arquivo {name} difere do protocolo congelado')

        models = json.loads((ROOT / protocol['arquivos']['modelo']).read_text(encoding='utf-8'))['modelos']
        labels = []
        scores = {protocol['referencia']: [], protocol['modelo_candidato']: []}
        bands = defaultdict(list)
        low = protocol['faixas_risco']['baixo_ate']
        middle = protocol['faixas_risco']['intermediario_ate']
        with (ROOT / protocol['arquivos']['base']).open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                if row['conjunto'] != 'teste':
                    continue
                y = int(row['teve_acidente'])
                labels.append(y)
                for name in scores:
                    scores[name].append(score(row, models[name]))
                risk = scores[protocol['modelo_candidato']][-1]
                band = 'baixo' if risk <= low else 'intermediario' if risk <= middle else 'alto'
                bands[band].append((y, risk))

        outcomes = {name: metrics(labels, values) for name, values in scores.items()}
        candidate = protocol['modelo_candidato']
        reference = protocol['referencia']
        band_summary = [summarize_band(name, bands[name], sum(labels))
                        for name in ('baixo', 'intermediario', 'alto')]
        report = {
            'protocolo': str(PROTOCOL.relative_to(ROOT)),
            'hashes_conferidos': True,
            'periodo': protocol['teste_reservado'],
            'modelos_sem_retreino': [reference, candidate],
            'metricas': outcomes,
            'diferenca_completo_menos_historico': {
                name: outcomes[candidate][name] - outcomes[reference][name]
                for name in ('average_precision', 'auc_roc', 'brier')},
            'faixas_risco_fixadas_em_2024': {'limite_baixo': low, 'limite_intermediario': middle,
                                            'grupos': band_summary},
            'limite_inferencial': 'somente celulas-mes cobertas por DNIT, INMET e vinculo PRF estrito; zero significa ausencia de acidente estritamente vinculado',
        }
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / 'resultado.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        with (OUT / 'faixas_risco.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(band_summary[0]))
            writer.writeheader()
            writer.writerows(band_summary)
        print(json.dumps({'hashes_conferidos': True, 'periodo': report['periodo'],
                          'metricas': {name: {k: value[k] for k in ('linhas', 'positivos',
                                      'prevalencia', 'average_precision', 'auc_roc', 'brier')}
                                       for name, value in outcomes.items()},
                          'diferenca_completo_menos_historico': report['diferenca_completo_menos_historico'],
                          'faixas_risco': band_summary}, ensure_ascii=False, indent=2))

    if executar:
        main()


def executar(nome):
    os.environ['ACIDENTES_RUN'] = '02'
    if nome == 'avaliar_robustez_2024' or nome == 'avaliar_calibracao_2024' or nome == 'avaliar_teste_2025':
        features, metrics, sigmoid = etapa_treinar_referencia(executar=False)
        if nome == 'avaliar_robustez_2024':
            etapa_avaliar_robustez_2024(features, metrics, sigmoid)
        else:
            score = etapa_avaliar_robustez_2024(features, metrics, sigmoid, executar=False)
            if nome == 'avaliar_calibracao_2024':
                etapa_avaliar_calibracao_2024(score)
            else:
                etapa_avaliar_teste_2025(score, metrics)
    else:
        globals()['etapa_' + nome]()

ETAPAS = ['corrigir_dnit_2023', 'vincular_medicoes_dnit', 'construir_base_temporal', 'preparar_base_modelo', 'treinar_referencia', 'avaliar_robustez_2024', 'avaliar_calibracao_2024', 'avaliar_teste_2025']

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Fluxo final da execução 02')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--etapa', choices=ETAPAS)
    group.add_argument('--todas', action='store_true')
    args = parser.parse_args()
    for nome in ETAPAS if args.todas else [args.etapa]:
        print(f'\n### Executando {nome}', flush=True)
        executar(nome)
