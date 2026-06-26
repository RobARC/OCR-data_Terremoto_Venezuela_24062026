import csv, sys, re, unicodedata, os
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8')

def normalize(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = s.encode('ascii', 'ignore').decode().lower().strip()
    s = re.sub(r'\s+', ' ', s)
    return s

def simplifica_nombre(nombre):
    """Normaliza nombre para comparación: quita títulos, normaliza."""
    n = normalize(nombre)
    # Quita "(menor)", etc.
    n = re.sub(r'\([^)]*\)', '', n)
    n = re.sub(r'\s+', ' ', n).strip()
    return n

# Cargar repo CSV
repo_path = r'C:\Users\Usuario\OCR-data_Terremoto_Venezuela_24062026\consolidado.csv'
excel_path = r'C:\Users\Usuario\OCR-data_Terremoto_Venezuela_24062026\consolidado_excel.csv'

with open(repo_path, encoding='utf-8-sig') as f:
    repo_rows = list(csv.DictReader(f))
print(f'Repo CSV: {len(repo_rows)} registros')

with open(excel_path, encoding='utf-8-sig') as f:
    excel_rows = list(csv.DictReader(f))
print(f'Excel CSV: {len(excel_rows)} registros')

# Build lookup for repo: (hospital_normalized, cedula) and (hospital_normalized, nombre_simple)
repo_by_cedula = defaultdict(list)
repo_by_nombre = defaultdict(list)
repo_by_hosp_nombre = defaultdict(list)

for r in repo_rows:
    hosp_n = normalize(r['Hospital / Área'])
    ced = r.get('Cédula', '').strip()
    nombre_s = simplifica_nombre(r['Nombre'])
    if ced:
        repo_by_cedula[(hosp_n, ced)].append(r)
    repo_by_nombre[(hosp_n, nombre_s)].append(r)
    repo_by_hosp_nombre[(hosp_n, nombre_s[:20])].append(r)

# Find new records from Excel
new_records = []
duplicates = 0
cedula_match = 0
nombre_match = 0

for ex in excel_rows:
    hosp_n = normalize(ex['Hospital / Área'])
    ced = ex.get('Cédula', '').strip()
    nombre_s = simplifica_nombre(ex['Nombre'])
    
    # Check by cedula
    if ced and (hosp_n, ced) in repo_by_cedula:
        cedula_match += 1
        duplicates += 1
        continue
    
    # Check by normalized name (within same hospital)
    if (hosp_n, nombre_s) in repo_by_nombre:
        nombre_match += 1
        duplicates += 1
        continue
    
    # Check by first 20 chars of name
    if (hosp_n, nombre_s[:20]) in repo_by_hosp_nombre:
        nombre_match += 1
        duplicates += 1
        continue
    
    new_records.append(ex)

print(f'\nDuplicados encontrados:')
print(f'  Por cédula: {cedula_match}')
print(f'  Por nombre: {nombre_match}')
print(f'  Nuevos registros del Excel: {len(new_records)}')

# Now also check: records in repo but NOT in Excel
repo_only = []
for r in repo_rows:
    hosp_n = normalize(r['Hospital / Área'])
    ced = r.get('Cédula', '').strip()
    nombre_s = simplifica_nombre(r['Nombre'])
    
    found = False
    for ex in excel_rows:
        ex_hosp_n = normalize(ex['Hospital / Área'])
        ex_ced = ex.get('Cédula', '').strip()
        ex_nombre_s = simplifica_nombre(ex['Nombre'])
        
        if ex_ced and ced and ex_ced == ced:
            found = True
            break
        if ex_hosp_n == hosp_n and ex_nombre_s == nombre_s:
            found = True
            break
    
    if not found:
        repo_only.append(r)

print(f'  Solo en repo (no en Excel): {len(repo_only)}')
print(f'\nTotal unificado: {len(repo_rows) + len(new_records)}')

# Check hospital distribution of new records
from collections import Counter
hosp_new = Counter(r['Hospital / Área'] for r in new_records)
print(f'\nNuevos por hospital:')
for h, c in hosp_new.most_common():
    print(f'  {h}: {c}')

# Write unified CSV
fieldnames = ['Hospital / Área', 'Nombre', 'Edad', 'Cédula', 'Procedencia / Zona', 'Servicio / Lista', 'Nota']
out_path = r'C:\Users\Usuario\OCR-data_Terremoto_Venezuela_24062026\consolidado_unificado.csv'
with open(out_path, 'w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(repo_rows)
    writer.writerows(new_records)

print(f'\nGuardado: {out_path}')
print(f'\nMuestra de registros nuevos:')
for r in new_records[:5]:
    print(f'  {r["Hospital / Área"]} | {r["Nombre"]} | {r["Cédula"]} | {r["Nota"]}')
