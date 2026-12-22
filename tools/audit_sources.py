"""Recheck bundled master against source practice workbooks and extracted SQL registrations.
Usage: py -3 tools/audit_sources.py "C:\\path\\to\\original_excel_files"
Reads source spreadsheets without modifying them. The SQL extract is a transcription
of selected source-dump registration records, not the full operational database.
"""
import csv,sys,zipfile,xml.etree.ElementTree as ET,collections,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}

def read_csv(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def cells(path,sheet):
    with zipfile.ZipFile(path) as z:
        wb=ET.fromstring(z.read('xl/workbook.xml'));rels=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        rid=next(s for s in wb.findall('.//m:sheet',NS) if s.get('name')==sheet).get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
        target=next(x.get('Target') for x in rels if x.get('Id')==rid);target=target.lstrip('/') if target.startswith('/') else 'xl/'+target
        strings=[''.join(x.itertext()) for x in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in z.namelist() else []
        v={}
        for c in ET.fromstring(z.read(target)).findall('.//m:sheetData/m:row/m:c',NS):
            cv=c.find('m:v',NS);x=cv.text if cv is not None else '';t=c.get('t')
            v[c.get('r')]=strings[int(x)] if t=='s' else (''.join(c.find('m:is',NS).itertext()) if t=='inlineStr' else x)
        return v

def norm(s):return ' '.join(str(s).split())

def main(source_dir):
    master=ROOT/'data/master.csv';rows=read_csv(master);lookup={r['nomor_registrasi']:r for r in rows};sql=read_csv(ROOT/'audit/SQL_PENDAFTARAN_EXTRACT.csv')
    assert len(rows)==len(lookup)==len(sql)==150
    assert set(lookup)=={r['nomor_registrasi'] for r in sql}
    sqlerr=[(r['nomor_registrasi'],k) for r in sql for k in r if k!='nomor_registrasi' and float(r[k])!=float(lookup[r['nomor_registrasi']][k])]
    print('SQL registration extract: 150 rows; 1050 numeric fields;',len(sqlerr),'mismatches')
    groups=collections.defaultdict(list)
    for p in rows:groups[p['file_praktik'],p['sheet_praktik']].append(p)
    fields=['persiapan_kerja','langkah_kerja','keselamatan_kerja','tanggung_jawab','disiplin','kreativitas']+[f'skill_{i}' for i in range(1,6)]+['total_praktik_excel']
    errors=[];names=0;n=0
    for (filename,sheet),rs in groups.items():
        v=cells(source_dir/filename,sheet);bad=[]
        for p in rs:
            r=p['baris_excel'];
            for col,k in zip('EFGHIJKLMNOP',fields):
                n+=1
                if abs(float(v[col+r])-float(p[k]))>1e-8:bad.append((r,k))
            for col,k in [('C','nama_excel'),('D','sekolah_excel')]:
                names+=1
                if norm(v[col+r])!=norm(p[k]):bad.append((r,k))
        print(rs[0]['kode_kompetensi'],len(rs),'rows;',len(bad),'mismatches');errors.extend(bad)
    print('Excel:',n,'numeric fields;',names,'identity/school text comparisons;',len(errors),'mismatches')
    print('SHA256 master:',hashlib.sha256(master.read_bytes()).hexdigest());assert not sqlerr and not errors,(sqlerr,errors)
    print('PASS — numeric extraction matches; unresolved cross-source identity and test-history flags still require UPT confirmation.')
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: python tools/audit_sources.py <folder source workbooks>')
    main(Path(sys.argv[1]))
