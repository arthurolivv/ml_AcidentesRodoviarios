"""Gera figuras descritivas somente a partir dos JSONs da execução final 02."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'execucoes'
OUT = ROOT / 'resultados_graficos'
OUT.mkdir(exist_ok=True)
J = lambda p: json.loads((DATA / p).read_text(encoding='utf-8'))
base = J('base_modelo_02/resumo.json')
valid = J('modelo_referencia_02/resultado.json')
test = J('teste_2025_02/resultado.json')
rob = J('robustez_2024_02/resumo.json')
cal = J('calibracao_2024_02/resumo.json')

NAVY = '#18324B'; BLUE = '#2475AC'; ORANGE = '#D98536'; TEAL = '#168675'
GRAY = '#697989'; LIGHT = '#DCE5ED'; BG = '#FFFFFF'; PALE = '#F4F7FA'; RED = '#B25C4C'
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
F = lambda n, bold=False: ImageFont.truetype(BOLD if bold else FONT, n)

def txt(d, xy, value, size=23, color=NAVY, bold=False):
    d.text(xy, str(value), font=F(size,bold), fill=color)

def canvas(title, subtitle, height=850):
    im=Image.new('RGB',(1600,height),BG);d=ImageDraw.Draw(im)
    txt(d,(75,48),title,38,bold=True);txt(d,(75,103),subtitle,21,GRAY)
    d.line((75,150,1525,150),fill=LIGHT,width=2)
    return im,d

def foot(d,source,reading,height=850):
    y=height-105;d.line((75,y,1525,y),fill=LIGHT,width=2)
    txt(d,(75,y+15),'Fonte: '+source,18,GRAY)
    txt(d,(75,y+46),'Leitura: '+reading,18,NAVY)

def save(im,name):
    im.save(OUT/name,optimize=True)

def bar(d,x,y,w,h,value,maximum,color):
    d.rounded_rectangle((x,y,x+w,y+h),radius=8,fill=PALE)
    d.rounded_rectangle((x,y,x+max(2,int(w*value/maximum)),y+h),radius=8,fill=color)

fmt=lambda v: f'{v:.1f}'.replace('.',',')
# 01: composição e prevalência, sem comparar anos parciais.
im,d=canvas('Amostra usada pelo modelo','A unidade é célula-mês; positivo significa ao menos um acidente estritamente vinculado.')
for i,(k,label) in enumerate([('treino','Treino 2021–2023'),('validacao','Validação 2024'),('teste','Teste jan–ago 2025')]):
    g=base['counts'][k];n=g['rows'];p=g['positive'];y=218+i*153
    txt(d,(76,y),label,26,bold=True);txt(d,(76,y+40),f'{n:,} células-mês | {p:,} positivas'.replace(',','.'),22,GRAY)
    bar(d,650,y+6,760,31,n,320000,BLUE)
    txt(d,(650,y+47),f'Frequência positiva: {fmt(100*p/n)}%',23,TEAL,True)
foot(d,'base_modelo_02/resumo.json','Os períodos têm tamanhos e durações diferentes; a amostra não representa toda a malha.')
save(im,'01_amostra_e_prevalencia.png')
# 02: AP e AUC, mesmos períodos para ambos os modelos.
im,d=canvas('Desempenho de ordenação','Precisão média (AP) e AUC ROC na validação e no teste reservado.')
for i,(period,models) in enumerate([('2024',valid['modelos']),('2025',test['metricas'])]):
    for j,(metric,label) in enumerate([('average_precision','Precisão média'),('auc_roc','AUC ROC')]):
        y=202+i*245+j*105
        txt(d,(75,y),f'{period} • {label}',25,bold=True)
        a=models['historico_logistico']['validacao'][metric] if period=='2024' else models['historico_logistico'][metric]
        b=models['completo_logistico']['validacao'][metric] if period=='2024' else models['completo_logistico'][metric]
        bar(d,615,y-1,700,28,a,1,BLUE);txt(d,(1330,y-4),f'{a:.4f}'.replace('.',','),21,BLUE)
        bar(d,615,y+37,700,28,b,1,TEAL);txt(d,(1330,y+34),f'{b:.4f}'.replace('.',','),21,TEAL)
        txt(d,(430,y+8),'Histórico',18,BLUE);txt(d,(430,y+46),'Completo',18,TEAL)
foot(d,'modelo_referencia_02/resultado.json; teste_2025_02/resultado.json','O conjunto adicional de variáveis melhora a ordenação geral em ambos os períodos.')
save(im,'02_precisao_media_e_auc.png')
# 03: Brier, sem escala truncada.
im,d=canvas('Erro de probabilidade: Brier','Quanto menor, melhor. A diferença entre modelos é pequena.')
for i,(period,models) in enumerate([('2024',valid['modelos']),('2025',test['metricas'])]):
    y=240+i*210;txt(d,(80,y),period,31,bold=True)
    a=models['historico_logistico']['validacao']['brier'] if period=='2024' else models['historico_logistico']['brier']
    b=models['completo_logistico']['validacao']['brier'] if period=='2024' else models['completo_logistico']['brier']
    for j,(v,label,color) in enumerate([(a,'Histórico',BLUE),(b,'Completo',TEAL)]):
        yy=y+j*52;txt(d,(340,yy),label,24,color)
        bar(d,530,yy,730,28,v,.12,color);txt(d,(1280,yy),f'{v:.5f}'.replace('.',','),23,color,True)
    txt(d,(530,y+120),f'Diferença: {b-a:+.5f}'.replace('.',','),21,GRAY)
foot(d,'modelo_referencia_02/resultado.json; teste_2025_02/resultado.json','A melhora em AP/AUC não deve ser descrita como grande melhora na calibração.')
save(im,'03_brier.png')
# 04: captura no top 10, escala zero; empates têm expectativa aleatória.
im,d=canvas('Positivos entre os 10% maiores escores','Mesmo tamanho de seleção para os dois modelos em cada período.')
for i,(period,models) in enumerate([('2024',valid['modelos']),('2025',test['metricas'])]):
    y=220+i*215;txt(d,(80,y),period,30,bold=True)
    vals=[models[k]['validacao']['top_10_porcento']['positivos_esperados'] if period=='2024' else models[k]['top_10_porcento']['positivos_esperados'] for k in ('historico_logistico','completo_logistico')]
    for j,(v,label,color) in enumerate(zip(vals,['Histórico','Completo'],[BLUE,TEAL])):
        yy=y+j*55;txt(d,(325,yy),label,24,color);bar(d,510,yy,700,29,v,8000,color)
        txt(d,(1230,yy-2),f'{v:,.0f}'.replace(',','.'),24,color,True)
    txt(d,(510,y+130),f'Diferença: {vals[1]-vals[0]:.1f} positivos esperados'.replace('.',','),21,GRAY)
foot(d,'modelo_referencia_02/resultado.json; teste_2025_02/resultado.json','A vantagem prática nesse corte é pequena; empates no escore usam desempate aleatório esperado.')
save(im,'04_captura_top10.png')
# 05: concentração por faixa no teste.
im,d=canvas('Onde ficaram os positivos do teste?','Faixas fixadas em 2024 e aplicadas sem mudança a janeiro–agosto de 2025.')
for i,g in enumerate(test['faixas_risco_fixadas_em_2024']['grupos']):
    y=225+i*150;label=g['faixa'].capitalize();txt(d,(80,y),label,27,bold=True)
    for j,(v,cap,color) in enumerate([(g['linhas']/103171,'Parcela das células',BLUE),(g['proporcao_de_todos_positivos'],'Parcela dos positivos',ORANGE)]):
        yy=y+j*48;txt(d,(350,yy),cap,20,color);bar(d,700,yy,590,27,v,.50,color)
        txt(d,(1315,yy),f'{fmt(100*v)}%',22,color,True)
foot(d,'teste_2025_02/resultado.json','A faixa alta contém 37,9% dos positivos; 62,1% permanecem fora dela.')
save(im,'05_concentracao_faixas_2025.png')
# 06: AP por UF, 2024. Mostra n positivos para interpretar grupos pequenos.
ufs=sorted((g for g in rob['grupos'] if g['dimensao']=='UF'),key=lambda g:g['delta_ap'],reverse=True)
im,d=canvas('Ganho de precisão média por UF','Validação de 2024; diferença AP do modelo completo menos histórico.',height=1660)
for i,g in enumerate(ufs):
    y=185+i*50;color=ORANGE if g['positivos']<100 else TEAL
    txt(d,(80,y),g['grupo'],22,bold=True);bar(d,170,y,925,23,g['delta_ap'],max(x['delta_ap'] for x in ufs)*1.05,color)
    txt(d,(1170,y-2),f"+{g['delta_ap']:.3f}".replace('.',','),20,color,True)
    txt(d,(1320,y-2),f"n+ = {g['positivos']}",18,GRAY)
foot(d,'robustez_2024_02/resumo.json','Todos os ganhos AP foram positivos; UFs em laranja têm menos de 100 positivos.',height=1660)
save(im,'06_robustez_ap_por_uf.png')
# 07: calibração por UF, 2024, eixos em pontos percentuais.
im,d=canvas('Calibração varia entre estados','Cada ponto é uma UF em 2024: escore médio previsto versus frequência observada.')
x0,y0,x1,y1=220,640,1170,210
for p in range(0,51,10):
    x=x0+(x1-x0)*p/50;y=y0-(y0-y1)*p/50
    d.line((x,y0,x,y1),fill=LIGHT,width=1);d.line((x0,y,x1,y),fill=LIGHT,width=1)
    txt(d,(x-12,y0+12),str(p),17,GRAY);txt(d,(x0-44,y-11),str(p),17,GRAY)
d.line((x0,y0,x1,y1),fill=GRAY,width=3)
for g in cal['calibracao_por_uf']:
    x=x0+(x1-x0)*g['previsto_medio']/.5;y=y0-(y0-y1)*g['observado']/.5
    color=ORANGE if g['positivos']<100 else TEAL
    d.ellipse((x-7,y-7,x+7,y+7),fill=color)
    if abs(g['diferenca_observado_menos_previsto'])>.07 or g['positivos']<100:
        txt(d,(x+9,y-8),g['grupo'],17,color,True)
txt(d,(450,700),'Escore médio previsto (%)',21,NAVY);txt(d,(1240,260),'Linha cinza: previsto = observado',19,GRAY)
txt(d,(1240,310),'Laranja: menos de 100 positivos',19,ORANGE)
foot(d,'calibracao_2024_02/resumo.json','Desvios por UF impedem tratar o escore como chance individual exata.')
save(im,'07_calibracao_por_uf.png')
# 08: dados climáticos preenchidos.
im,d=canvas('Clima ausente e preenchido','Percentual de células-mês com chuva ou temperatura imputada por mediana do treino.')
for i,(k,label) in enumerate([('treino','Treino'),('validacao','Validação'),('teste','Teste')]):
    g=base['counts'][k];y=215+i*145;txt(d,(80,y),label,26,bold=True)
    for j,(field,cap,color) in enumerate([('chuva_imputada','Chuva',BLUE),('temperatura_imputada','Temperatura',ORANGE)]):
        v=g[field]/g['rows'];yy=y+j*47;txt(d,(335,yy),cap,21,color)
        bar(d,545,yy,760,27,v,.25,color);txt(d,(1330,yy),f'{fmt(100*v)}%',22,color,True)
foot(d,'base_modelo_02/resumo.json','O preenchimento foi necessário; o indicador de ausência entrou no modelo completo.')
save(im,'08_clima_imputado.png')
# 09: estabilidade por qualidade do clima e idade da medição, 2024.
im,d=canvas('A vantagem persiste em subgrupos?','Precisão média em 2024; compare os modelos dentro de cada grupo, não entre grupos.')
items=[g for g in rob['grupos'] if g['dimensao'] in ('clima','idade_icm')]
labels={'observado':'Clima observado','preenchido':'Clima preenchido','1_a_12':'ICM até 12 meses','13_a_24':'ICM 13–24 meses'}
for i,g in enumerate(items):
    y=190+i*133;txt(d,(76,y),labels[g['grupo']],23,bold=True)
    txt(d,(76,y+32),f"{g['linhas']:,} linhas; {g['positivos']:,} positivas".replace(',','.'),18,GRAY)
    for j,(v,cap,color) in enumerate([(g['ap_historico'],'Histórico',BLUE),(g['ap_completo'],'Completo',TEAL)]):
        yy=y+j*37;txt(d,(470,yy),cap,18,color);bar(d,620,yy,650,25,v,.55,color)
        txt(d,(1290,yy),f'{v:.3f}'.replace('.',','),20,color,True)
foot(d,'robustez_2024_02/resumo.json','O ganho AP aparece nos quatro grupos; isso não isola o efeito causal do clima ou do ICM.')
save(im,'09_robustez_clima_e_icm.png')
# 10: alcance da associação PRF-DNIT; o checkpoint PRF inclui 2025 além de agosto.
import csv
link=DATA/'auditoria_medicoes_02/vinculos.csv'
total=matched=strict=0
with link.open(newline='',encoding='utf-8') as f:
    for row in csv.DictReader(f):
        total+=1
        if row['status']=='associado_km_e_gps':
            matched+=1
            if float(row['distancia_km'])<=1:strict+=1
im,d=canvas('Alcance do vínculo PRF–DNIT','Registros PRF do checkpoint completo de 2021–2025; não é a amostra do teste 2025.')
for i,(label,n,color) in enumerate([('Todos os registros PRF',total,GRAY),('Mesma UF/BR/km e GPS até 5 km',matched,BLUE),('Critério estrito: também GPS até 1 km',strict,TEAL)]):
    y=220+i*145;txt(d,(77,y),label,23,bold=True)
    bar(d,80,y+48,1050,39,n,total,color)
    txt(d,(1170,y+46),f'{n:,}'.replace(',','.'),27,color,True)
    txt(d,(1170,y+83),f'{fmt(100*n/total)}% do total',18,GRAY)
foot(d,'auditoria_medicoes_02/vinculos.csv','A seleção exclui registros sem vínculo estrito; ausência de vínculo não significa ausência de acidente.')
save(im,'10_alcance_vinculo_prf_dnit.png')
print(f'{len(list(OUT.glob("*.png")))} gráficos gerados em {OUT}')
