import sys, openpyxl, csv, re
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')

path = r'C:\Users\Usuario\Downloads\26JUN26 15.12 Pacientes Consolidados Hospitales Venezuela.xlsx'
wb = openpyxl.load_workbook(path)

output_rows = []
skip_sheets = {'BUSCAR PACIENTES', '🔍 BUSCAR PACIENTES'}

HOSPITAL_NAMES = {
    'Hospital Domingo Luciani': 'Hosp. Dr. Domingo Luciani (Llanito)',
    'Hospital Universitario de Carac': 'Hosp. Universitario de Caracas (UCV)',
    'Hospital Pérez Carreño': 'Hosp. Miguel Pérez Carreño (Caracas / La Yaguara)',
    'Cruz Roja': 'Cruz Roja (Caracas)',
    'Periférico de Catia': 'Periférico de Catia',
    'Hospital General del Oeste': 'Hosp. General del Oeste',
    'H. Ricardo Baquero Gonzalez': 'Hosp. Dr. Ricardo Baquero González',
    'Centro de Acopio Caraballeda': 'Centro de Acopio Caraballeda',
    'Hospital Dr. José Gregorio Hern': 'Hosp. José Gregorio Hernández (Magallanes)',
    'Hospital Ana Francisca Pérez de': 'Hosp. Ana Francisca Pérez de León II',
    'Hospital Vargas de Caracas': 'Hosp. Vargas de Caracas',
    'Hospital Militar Dr. C. Arvelo': 'Hosp. Militar Univ. Dr. Carlos Arvelo',
    'Clínica El Ávila': 'Clínica El Ávila',
    'Hospital J.M. de los Ríos': 'Hospital J.M. de los Ríos (Niños)',
    'Seguro Social La Guaira': 'Seguro Social La Guaira (IVSS)',
    'H. Jose Maria Vargas LG': 'Hosp. Gral. Dr. José María Vargas (La Guaira)',
}

for name in wb.sheetnames:
    name_clean = name.strip()
    if any(s in name_clean.upper() for s in ['BUSCAR PACIENTES']):
        continue

    ws = wb[name]
    
    header_row = None
    for r in range(1, min(5, ws.max_row + 1)):
        row_vals = [str(ws.cell(r, c).value or '').strip() for c in range(1, ws.max_column + 1)]
        if any(v and ('APELLIDOS' in v.upper() or 'NOMBRES' in v.upper()) for v in row_vals):
            header_row = r
            break
    if header_row is None:
        continue

    headers = [str(ws.cell(header_row, c).value or '').strip() for c in range(1, ws.max_column + 1)]
    
    col_map = {}
    for i, h in enumerate(headers):
        hu = h.upper().replace('Í', 'I').replace('Ó', 'O').replace('É', 'E')
        if 'APELLIDOS' in hu or 'NOMBRES' in hu:
            col_map['nombre'] = i
        elif hu == 'EDAD':
            col_map['edad'] = i
        elif 'CEDULA' in hu or 'ID' in hu:
            col_map['cedula'] = i
        elif hu == 'TELEFONO':
            col_map['telefono'] = i
        elif hu in ('DIRECCION', 'PROCEDENCIA'):
            col_map['direccion'] = i
        elif hu in ('OBSERVACIONES', 'DIAGNOSTICO') or 'PARENTESCO' in hu:
            col_map['observaciones'] = i

    hospital_name = HOSPITAL_NAMES.get(name_clean, name_clean)

    for r in range(header_row + 1, ws.max_row + 1):
        row_vals = [str(ws.cell(r, c).value or '').strip() for c in range(1, ws.max_column + 1)]
        
        nombre = row_vals[col_map['nombre']] if 'nombre' in col_map else ''
        if not nombre or nombre == 'None' or len(nombre) <= 1:
            continue
        
        edad = row_vals[col_map['edad']] if 'edad' in col_map else ''
        cedula = row_vals[col_map['cedula']] if 'cedula' in col_map else ''
        procedencia = row_vals[col_map['direccion']] if 'direccion' in col_map else ''
        obs = row_vals[col_map['observaciones']] if 'observaciones' in col_map else ''
        
        nota_parts = [obs] if obs and obs != 'None' else []
        if 'telefono' in col_map:
            tel = row_vals[col_map['telefono']]
            if tel and tel != 'None' and tel.strip():
                nota_parts.append(f"Tel: {tel.strip()}")
        
        nota = '; '.join(nota_parts)
        
        cedula = cedula.replace('.', '').replace(' ', '').strip()
        if cedula.upper() in ('', 'NONE', 'NO DOCUMENTADO', 'NODOCUMENTADO'):
            cedula = ''

        output_rows.append({
            'Hospital / Área': hospital_name,
            'Nombre': nombre.title(),
            'Edad': edad,
            'Cédula': cedula,
            'Procedencia / Zona': procedencia,
            'Servicio / Lista': '',
            'Nota': nota,
        })

out_path = r'C:\Users\Usuario\OCR-data_Terremoto_Venezuela_24062026\consolidado_excel.csv'
fieldnames = ['Hospital / Área', 'Nombre', 'Edad', 'Cédula', 'Procedencia / Zona', 'Servicio / Lista', 'Nota']
with open(out_path, 'w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(output_rows)

hosp_count = Counter(r['Hospital / Área'] for r in output_rows)
print(f'Total registros: {len(output_rows)}')
print(f'\nPor hospital:')
for h, c in hosp_count.most_common():
    print(f'  {h}: {c}')
