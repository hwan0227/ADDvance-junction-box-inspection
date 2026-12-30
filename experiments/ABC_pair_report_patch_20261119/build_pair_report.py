#!/usr/bin/env python3
"""Create paired A/B/C inspection report from existing Ultralytics `yolo predict` output.
Does not assign unverified PASS/FAIL; REVIEW until formal product profiles/seat rules are supplied.
Works with Python 3.8 standard library; does not run inference or alter originals.
"""
import argparse
import collections
import csv
from html import escape
from pathlib import Path
from urllib.parse import quote

parser = argparse.ArgumentParser()
parser.add_argument('--base', default=str(Path.home() / 'addvance'))
args = parser.parse_args()
base = Path(args.base).expanduser().resolve()
dataset = base / 'dataset_ABC'
results = base / 'results'
manifest = dataset / 'pair_manifest.csv'
if not manifest.is_file():
    raise SystemExit('Missing pair_manifest.csv: ' + str(manifest))
results.mkdir(parents=True, exist_ok=True)

with manifest.open(newline='', encoding='utf-8-sig') as f:
    items = list(csv.DictReader(f))


def detections(path):
    if not path.is_file():
        return None
    counts = collections.Counter()
    confs = []
    with path.open(encoding='utf-8') as f:
        for row in f:
            vals = row.split()
            if len(vals) >= 5:
                counts[vals[0]] += 1
                if len(vals) >= 6:
                    try:
                        confs.append(float(vals[5]))
                    except ValueError:
                        pass
    return counts, confs


def html_img(path, missing):
    if not path.is_file():
        return '<div class="missing">이미지 파일 없음: ' + escape(str(missing)) + '</div>'
    import os
    rel = Path(os.path.relpath(str(path),str(results)))
    return '<a href="' + quote(rel.as_posix(), safe='/') + '"><img loading="lazy" src="' + quote(rel.as_posix(), safe='/') + '"/></a>'


records=[]
sections=[]
for item in items:
    group = item['product_type']
    case = item['case_id']
    parts=[]
    statuses=[]
    record={'product_type':group,'case_id':case,'top_image':item['top_image'],
            'side_image':item['side_image'],'status':'REVIEW',
            'ground_truth':item.get('confirmed_ground_truth', ''),'notes':item.get('notes','')}
    for role,label in [('top','상단'),('side','측면')]:
        file = item[role+'_image']
        fname=Path(file).stem
        annotated=results / ('abc_'+group) / file
        raw=dataset / group / file
        selected=annotated if annotated.is_file() else raw
        label_file = results / ('abc_'+group) / 'labels' / (fname+'.txt')
        det=detections(label_file)
        if det is None:
            det_text='탐지 TXT 없음 (미검출 또는 저장 실패 구분 필요)'
            n='unknown'
        else:
            counts, confs=det
            n=str(sum(counts.values()))
            det_text='탐지 '+n+'개 · class ID: '+(', '.join(k+'='+str(v) for k,v in sorted(counts.items())) or '없음')
            if confs:
                det_text+=' · 최대 conf {:.2f}'.format(max(confs))
        record[role+'_detections']=n
        statuses.append((label,det_text))
        parts.append('<div class="view"><div class="viewtitle">'+label+' · '+escape(file)+'</div>'+html_img(selected,file)+'<div class="small">'+escape(det_text)+'</div></div>')
    records.append(record)
    note=(item.get('notes') or '').strip()
    sections.append('<article><div class="casehead"><strong>'+escape(case)+'</strong><span class="review">REVIEW · 판정 규칙 미확정</span></div>'+
                    '<div class="views">'+''.join(parts)+'</div>'+
                    '<div class="note">'+escape(note)+('</div>' if note else '</div>')+'</article>')

csv_path = results / 'pair_report.csv'
with csv_path.open('w',newline='',encoding='utf-8-sig') as f:
    fields=['product_type','case_id','top_image','side_image','top_detections','side_detections','status','ground_truth','notes']
    writer=csv.DictWriter(f,fieldnames=fields)
    writer.writeheader()
    writer.writerows(records)

style="""<style>body{font-family:system-ui,-apple-system,Arial,sans-serif;max-width:1100px;margin:auto;padding:24px;color:#1c2430;background:#f7f8fa}h1{margin-bottom:4px}p{line-height:1.55}.intro{border-left:4px solid #64748b;padding:12px;background:#fff;margin:20px 0}article{margin:20px 0;background:#fff;padding:18px;border-radius:12px;box-shadow:0 1px 6px #0001}.casehead{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:12px}.review{font-weight:600;color:#8b5e00}.views{display:grid;grid-template-columns:repeat(auto-fit,minmax(285px,1fr));gap:16px}.view{min-width:0}.viewtitle{font-weight:600;margin-bottom:8px}.view img{width:100%;height:290px;object-fit:contain;background:#e9edf1;border-radius:8px}.missing{background:#fee;padding:30px}.small{font-size:12px;color:#374151;margin-top:8px}.note{font-size:12px;color:#555;margin-top:10px}@media print{body{background:white;padding:0}article{box-shadow:none;break-inside:avoid}}</style>"""
page=('<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>ADDvance A/B/C paired inspection</title>'+style+
      '</head><body><h1>ADDvance · A/B/C 상단 + 측면 검사</h1>'+
      '<p>총 <b>'+str(len(items))+'개 검사 대상</b> (A 3개 / B 3개 / C 4개), 사진 '+str(2*len(items))+'장.</p>'+
      '<div class="intro"><b>현재는 YOLO 탐지 결과를 두 시점씩 묶어 확인하는 보고서입니다.</b> '+
      '기존 모델은 사진별 물체를 탐지할 뿐, 두 시점의 슬롯 일치 검사·제품별 정격 기준·측면 체결 높이 기준을 제공하지 않습니다. '+
      '따라서 아직 PASS/FAIL1/FAIL2/FAIL3을 자동 판정하지 않으며 모든 상태는 REVIEW입니다. '+
      '상단 기준 색상·정격과 측면 체결 정상 높이, 검사 정답을 검증해야 최종 판정 정확도를 계산할 수 있습니다.</div>'+
      ''.join(sections)+'</body></html>')
html_path=results/'pair_report.html'
html_path.write_text(page,encoding='utf-8')
print('OK: paired images',len(items),'cases /',len(items)*2,'views')
print('CSV:',csv_path)
print('HTML:',html_path)
print('To open:', 'xdg-open '+str(html_path))
