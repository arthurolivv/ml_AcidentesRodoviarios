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


if __name__ == '__main__':
    main()
