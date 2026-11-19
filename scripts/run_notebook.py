"""Reproduce the approved notebook into ignored outputs, preserving the source."""
import argparse
from pathlib import Path
import os
import sys
import json
import time
import nbformat
from nbclient import NotebookClient
from nbconvert import HTMLExporter

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--export-only', action='store_true', help='Render the approved saved outputs.')
args = parser.parse_args()
output = ROOT / 'outputs/reproduction'
output.mkdir(parents=True, exist_ok=True)
kernel = ROOT / '.jupyter/kernels/taxiinvestigation'
kernel.mkdir(parents=True, exist_ok=True)
(kernel / 'kernel.json').write_text(json.dumps({
    'argv': [sys.executable, '-m', 'ipykernel_launcher', '-f', '{connection_file}'],
    'display_name': 'Taxi Journey Investigation', 'language': 'python'}))
os.environ['JUPYTER_PATH'] = str(ROOT / '.jupyter') + os.pathsep + os.environ.get('JUPYTER_PATH', '')
path = ROOT / 'notebooks/00_final_project.ipynb'
nb = nbformat.read(path, as_version=4)
started = time.perf_counter()

def progress(cell, cell_index, **kwargs):
    print(f'Cell {cell_index+1}/{len(nb.cells)}: {cell.source[:75].replace(chr(10), " ")}', flush=True)

if not args.export_only:
    NotebookClient(nb, timeout=600, kernel_name='taxiinvestigation',
                   resources={'metadata': {'path': str(ROOT)}}, on_cell_start=progress).execute()
errors = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs if o.output_type == 'error']
assert not errors, errors
assert all(c.execution_count is not None for c in nb.cells if c.cell_type == 'code')
nb.metadata['execution'] = {'completed': True, 'errors': 0,
    'mode': 'Saved evidence reconstruction; one frozen-model inference; no retraining',
    'seconds': time.perf_counter()-started if not args.export_only else nb.metadata.get('execution',{}).get('seconds')}
nbformat.validate(nb)
if not args.export_only:
    nbformat.write(nb, output / path.name)
exporter = HTMLExporter(template_name='lab', exclude_input=False)
body, _ = exporter.from_notebook_node(nb)
style = '''<style>
body{background:#f2f5f8;color:#243746}.jp-Notebook{max-width:1180px;margin:24px auto;background:white;padding:28px}
.jp-MarkdownOutput{font-size:16px;line-height:1.65}.jp-MarkdownOutput h2{border-top:1px solid #cad6df;padding-top:22px;color:#2166ac}
.jp-InputArea{max-height:480px;overflow:auto}.jp-OutputArea-output{overflow-x:auto}
img{max-width:100%;height:auto}.team-nav{max-width:1180px;margin:20px auto;padding:16px;background:white;font:16px system-ui}
details.code-details{border-left:3px solid #b1c9dc;margin:12px 0;padding:8px}
details.code-details summary{cursor:pointer;font:14px system-ui;color:#2166ac;padding:5px}
@media(max-width:800px){.jp-Notebook{padding:12px}.jp-MarkdownOutput{font-size:15px}}
</style>'''
body = body.replace('</head>',style+'</head>')
nav = '''<nav class="team-nav"><strong>Team project direction</strong> · <a href="../../docs/ROADMAP.md">Implementation roadmap</a> · <a href="../../notebooks/00_final_project.ipynb">Runnable notebook</a> · <a href="../../docs/JOURNEY_REPLAY.html">Existing historical replay</a><p>Read the eight sections in order. Code is available below each method; results are exploratory recorded-data evidence.</p></nav>'''
# Collapse code only in the reading copy. The ipynb retains ordinary editable cells.
from bs4 import BeautifulSoup
soup = BeautifulSoup(body, 'html.parser')
soup.body.insert(0, BeautifulSoup(nav, 'html.parser'))
for area in soup.select('.jp-CodeCell .jp-Cell-inputWrapper'):
    details = soup.new_tag('details', attrs={'class':'code-details'})
    summary = soup.new_tag('summary')
    summary.string = 'Show commented code'
    area.wrap(details)
    details.insert(0,summary)
(output / 'FINAL_PROJECT_NOTEBOOK.html').write_text(str(soup), encoding='utf-8')
print('Reproduction outputs:', output, nb.metadata['execution'], flush=True)
