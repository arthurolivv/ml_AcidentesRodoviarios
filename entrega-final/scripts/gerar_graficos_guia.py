"""Gera dois gráficos SVG didáticos usando apenas os resultados corrigidos."""
import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'execucoes'
OUT = ROOT / 'guia_figuras'


def rect(x, y, w, h, color, radius=0):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{radius}" fill="{color}"/>'


def label(x, y, value, size=16, color='#243247', weight='normal', anchor='start'):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="DejaVu Sans, Arial, sans-serif" '
            f'font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">'
            f'{escape(str(value))}</text>')


def frame(title, subtitle, content, width=900, height=520):
    return ('<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="{escape(title)}">'
            + rect(0, 0, width, height, '#ffffff')
            + label(50, 52, title, 26, '#14243a', 'bold')
            + label(50, 83, subtitle, 15, '#53657b')
            + content + '</svg>\n')


def ap_chart():
    validation = json.loads((RUN / 'modelo_referencia_02' / 'resultado.json').read_text())
    test = json.loads((RUN / 'teste_2025_02' / 'resultado.json').read_text())
    series = [
        ('Validação 2024', validation['modelos']['historico_logistico']['validacao']['average_precision'],
         validation['modelos']['completo_logistico']['validacao']['average_precision']),
        ('Teste 2025', test['metricas']['historico_logistico']['average_precision'],
         test['metricas']['completo_logistico']['average_precision']),
    ]
    parts = [label(50, 125, 'AP: quanto maior, melhor. A taxa de positivos fica entre 0,12 e 0,13.', 15)]
    parts += [rect(575, 115, 18, 18, '#667fba', 2), label(602, 130, 'Só histórico', 14),
              rect(715, 115, 18, 18, '#147d72', 2), label(742, 130, 'Modelo completo', 14)]
    x0, scale = 240, 1100
    for row, (name, history, full) in enumerate(series):
        y = 192 + 130 * row
        parts.append(label(50, y + 28, name, 18, weight='bold'))
        for dy, value, color in ((0, history, '#667fba'), (36, full, '#147d72')):
            parts.append(rect(x0, y + dy, value * scale, 27, color, 4))
            parts.append(label(x0 + value * scale + 10, y + dy + 21, f'{value:.3f}', 17, weight='bold'))
    parts.append(label(50, 462, 'Comparações válidas: modelos avaliados nas mesmas linhas de cada período.', 14, '#53657b'))
    (OUT / 'ap_validacao_teste.svg').write_text(frame('Precisão média (AP) por período',
                                                  'Execução corrigida 02 • 2025 não foi usado no treino',
                                                  ''.join(parts)), encoding='utf-8')


def bands_chart():
    validation = json.loads((RUN / 'calibracao_2024_02' / 'resumo.json').read_text())
    test = json.loads((RUN / 'teste_2025_02' / 'resultado.json').read_text())
    v = {x['grupo']: x['observado'] for x in validation['faixas_risco_candidato']['grupos']}
    t = {x['faixa']: x['frequencia_observada'] for x in test['faixas_risco_fixadas_em_2024']['grupos']}
    parts = [label(50, 125, 'Frequência observada de acidente em cada faixa de escore', 15)]
    parts += [rect(565, 112, 18, 18, '#d89446', 2), label(592, 127, '2024', 14),
              rect(675, 112, 18, 18, '#147d72', 2), label(702, 127, '2025', 14)]
    x0, scale = 230, 970
    for row, (key, title) in enumerate((('baixo', 'Baixa'), ('intermediario', 'Intermediária'), ('alto', 'Alta'))):
        y = 174 + 93 * row
        parts.append(label(50, y + 27, title, 18, weight='bold'))
        for dy, value, color in ((0, v[key], '#d89446'), (31, t[key], '#147d72')):
            parts.append(rect(x0, y + dy, value * scale, 23, color, 4))
            parts.append(label(x0 + value * scale + 10, y + dy + 18, f'{value*100:.1f}%', 15, weight='bold'))
    parts.append(label(50, 474, 'As faixas foram definidas em 2024 e aplicadas sem mudança a 2025.', 14, '#53657b'))
    (OUT / 'frequencia_por_faixa.svg').write_text(frame('Acidentes observados por faixa de risco',
                                                       'Mesmos limites de escore nos dois períodos',
                                                       ''.join(parts)), encoding='utf-8')


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    ap_chart()
    bands_chart()
    print(OUT)
