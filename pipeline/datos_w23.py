#!/usr/bin/env python3
"""Prepara los datos REALES del documental W23 (ONU WPP 2024 vía OWID + Banco Mundial).
Uso: datos_w23.py <carpeta_owid> <carpeta_wb> <salida.json>
carpeta_owid: children-per-woman-un.csv, median-age.csv, life-expectancy.csv, population-with-un-projections.csv,
              continents-according-to-our-world-in-data.csv
carpeta_wb:   births.csv (OWID births-and-deaths-projected-to-2100), gni.json (NY.GNP.PCAP.CD 2023), ctry.json (países y nivel de ingreso)
"""
import csv, json, sys
from pathlib import Path

ES = {'India':'India','China':'China','United States':'EE. UU.','Indonesia':'Indonesia','Pakistan':'Pakistán','Nigeria':'Nigeria',
 'Brazil':'Brasil','Bangladesh':'Bangladés','Russia':'Rusia','Mexico':'México','Japan':'Japón','Ethiopia':'Etiopía','Philippines':'Filipinas',
 'Egypt':'Egipto','Democratic Republic of Congo':'R. D. del Congo','Vietnam':'Vietnam','Iran':'Irán','Turkey':'Turquía','Germany':'Alemania',
 'Thailand':'Tailandia','United Kingdom':'Reino Unido','France':'Francia','Tanzania':'Tanzania','South Africa':'Sudáfrica','Italy':'Italia',
 'Kenya':'Kenia','Myanmar':'Myanmar','Colombia':'Colombia','South Korea':'Corea del Sur','Uganda':'Uganda','Sudan':'Sudán','Spain':'España',
 'Argentina':'Argentina','Algeria':'Argelia','Iraq':'Irak','Afghanistan':'Afganistán','Poland':'Polonia','Canada':'Canadá','Morocco':'Marruecos',
 'Saudi Arabia':'Arabia Saudita','Ukraine':'Ucrania','Angola':'Angola','Uzbekistan':'Uzbekistán','Yemen':'Yemen','Peru':'Perú','Malaysia':'Malasia',
 'Ghana':'Ghana','Mozambique':'Mozambique','Nepal':'Nepal','Madagascar':'Madagascar',"Cote d'Ivoire":'Costa de Marfil','Venezuela':'Venezuela',
 'Cameroon':'Camerún','Niger':'Níger','Australia':'Australia','North Korea':'Corea del Norte','Taiwan':'Taiwán','Mali':'Malí','Burkina Faso':'Burkina Faso',
 'Syria':'Siria','Sri Lanka':'Sri Lanka','Malawi':'Malaui','Zambia':'Zambia','Chad':'Chad','Somalia':'Somalia','Chile':'Chile','Romania':'Rumanía',
 'Kazakhstan':'Kazajistán','Ecuador':'Ecuador','Guatemala':'Guatemala','Netherlands':'Países Bajos','Senegal':'Senegal','Cambodia':'Camboya',
 'Zimbabwe':'Zimbabue','Guinea':'Guinea','Rwanda':'Ruanda','Benin':'Benín','Burundi':'Burundi','Tunisia':'Túnez','Bolivia':'Bolivia','Haiti':'Haití',
 'Belgium':'Bélgica','Cuba':'Cuba','South Sudan':'Sudán del Sur','Dominican Republic':'Rep. Dominicana','Czechia':'Chequia','Greece':'Grecia',
 'Jordan':'Jordania','Portugal':'Portugal','Azerbaijan':'Azerbaiyán','Sweden':'Suecia','Honduras':'Honduras','United Arab Emirates':'Emiratos Árabes',
 'Hungary':'Hungría','Tajikistan':'Tayikistán','Belarus':'Bielorrusia','Austria':'Austria','Papua New Guinea':'Papúa Nueva Guinea','Serbia':'Serbia',
 'Israel':'Israel','Switzerland':'Suiza','Togo':'Togo','Sierra Leone':'Sierra Leona','Laos':'Laos','Paraguay':'Paraguay','Libya':'Libia','Bulgaria':'Bulgaria',
 'Lebanon':'Líbano','Nicaragua':'Nicaragua','Kyrgyzstan':'Kirguistán','El Salvador':'El Salvador','Turkmenistan':'Turkmenistán','Singapore':'Singapur',
 'Denmark':'Dinamarca','Finland':'Finlandia','Congo':'Congo','Slovakia':'Eslovaquia','Norway':'Noruega','Oman':'Omán','Palestine':'Palestina',
 'Costa Rica':'Costa Rica','Liberia':'Liberia','Ireland':'Irlanda','Central African Republic':'R. Centroafricana','New Zealand':'Nueva Zelanda',
 'Mauritania':'Mauritania','Panama':'Panamá','Kuwait':'Kuwait','Croatia':'Croacia','Moldova':'Moldavia','Georgia':'Georgia','Eritrea':'Eritrea',
 'Uruguay':'Uruguay','Mongolia':'Mongolia','Armenia':'Armenia','Jamaica':'Jamaica','Lithuania':'Lituania','Qatar':'Catar','Albania':'Albania',
 'Namibia':'Namibia','Gambia':'Gambia','Botswana':'Botsuana','Gabon':'Gabón','Lesotho':'Lesoto','Slovenia':'Eslovenia','Latvia':'Letonia',
 'North Macedonia':'Macedonia del Norte','Guinea-Bissau':'Guinea-Bisáu','Bahrain':'Baréin','Equatorial Guinea':'Guinea Ecuatorial','Estonia':'Estonia',
 'Trinidad and Tobago':'Trinidad y Tobago','Mauritius':'Mauricio','Timor':'Timor Oriental','Eswatini':'Esuatini','Djibouti':'Yibuti','Fiji':'Fiyi',
 'Cyprus':'Chipre','Bhutan':'Bután','Comoros':'Comoras','Guyana':'Guyana','Solomon Islands':'Islas Salomón','Luxembourg':'Luxemburgo','Montenegro':'Montenegro',
 'Suriname':'Surinam','Cape Verde':'Cabo Verde','Malta':'Malta','Brunei':'Brunéi','Belize':'Belice','Bahamas':'Bahamas','Iceland':'Islandia','Maldives':'Maldivas',
 'Barbados':'Barbados','Vanuatu':'Vanuatu','Monaco':'Mónaco','Hong Kong':'Hong Kong','Macao':'Macao','Bosnia and Herzegovina':'Bosnia y Herz.',
 'Haiti ':'Haití','Sao Tome and Principe':'Santo Tomé y Príncipe','Seychelles':'Seychelles','Samoa':'Samoa','Tonga':'Tonga','Kiribati':'Kiribati'}
REG = {'Asia':'Asia','Africa':'África','Europe':'Europa','North America':'Norteamérica','South America':'Sudamérica','Oceania':'Oceanía'}
FUENTE = 'ONU DESA, World Population Prospects 2024 (vía Our World in Data); Banco Mundial'


def rd(p):
    with open(p, encoding='utf-8-sig', newline='') as h: return list(csv.DictReader(h))


def main(owid, wb, out):
    owid, wb = Path(owid), Path(wb)
    cont = {r['code']: REG[r['owid_region']] for r in rd(owid/'continents-according-to-our-world-in-data.csv')}
    pop, tfr, age, le, births = {}, {}, {}, {}, {}
    for r in rd(owid/'population-with-un-projections.csv'):
        v = r['population__sex_all__age_all__variant_estimates'] or r['population__sex_all__age_all__variant_medium__projected']
        if v: pop[(r['entity'], r['code'], int(r['year']))] = float(v)
    for r in rd(owid/'children-per-woman-un.csv'):
        if r['fertility_rate__sex_all__age_all__variant_estimates']: tfr[(r['entity'], int(r['year']))] = float(r['fertility_rate__sex_all__age_all__variant_estimates'])
    for r in rd(owid/'median-age.csv'):
        if r['median_age__sex_all__age_all__variant_estimates']: age[(r['entity'], int(r['year']))] = float(r['median_age__sex_all__age_all__variant_estimates'])
    for r in rd(owid/'life-expectancy.csv'):
        if r['life_expectancy_0']: le[(r['entity'], int(r['year']))] = float(r['life_expectancy_0'])
    for r in rd(wb/'births.csv'):
        v = r['births__sex_all__age_all__variant_estimates']
        if v: births[(r['entity'], int(r['year']))] = float(v)
    ctry = {c['id']: c for c in json.load(open(wb/'ctry.json', encoding="utf-8"))[1] if c['region']['id'] != 'NA'}
    gni = {g['countryiso3code']: g['value'] for g in json.load(open(wb/'gni.json', encoding="utf-8"))[1] if g['value'] and g['countryiso3code'] in ctry}
    paises = []
    for (ent, code, y), p in pop.items():
        if y != 2023 or len(code) != 3 or code.startswith('OWID'): continue
        paises.append({'pais': ES.get(ent, ent), 'en': ent, 'code': code, 'region': cont.get(code, ''), 'pob': p,
                       'tfr': tfr.get((ent, 2023)), 'edad': age.get((ent, 2023)), 'vida': le.get((ent, 2023)),
                       'gni': gni.get(code), 'ingreso_alto': ctry.get(code, {}).get('incomeLevel', {}).get('id') == 'HIC',
                       'tfr1960': tfr.get((ent, 1960))})
    reg_un = {'Asia': 'Asia (UN)', 'África': 'Africa (UN)', 'Europa': 'Europe (UN)', 'Américas': 'Americas (UN)', 'Oceanía': 'Oceania (UN)'}
    def b(v, y):
        if v == 'Americas (UN)':
            return births[('Latin America and the Caribbean (UN)', y)] + births[('Northern America (UN)', y)]
        return births[(v, y)]
    nac = {k: {str(y): b(v, y) for y in range(1950, 2024)} for k, v in reg_un.items()}
    nac['Mundo'] = {str(y): births[('World', y)] for y in range(1950, 2024)}
    mundo = {'pob2024': pop[('World', 'OWID_WRL', 2024)], 'edad2023': age[('World', 2023)], 'vida2023': le[('World', 2023)],
             'vida1950': le[('World', 1950)], 'europa2024': pop[('Europe (UN)', '', 2024)] if ('Europe (UN)', '', 2024) in pop else None}
    for (e, c, y), p in pop.items():
        if e == 'Europe (UN)' and y == 2024: mundo['europa2024'] = p
    json.dump({'fuente': FUENTE, 'paises': paises, 'nacimientos': nac, 'mundo': mundo}, open(out, 'w', encoding="utf-8"), ensure_ascii=False, indent=1)
    print('PASA', len(paises), 'países;', len(nac), 'series; mundo', mundo)


if __name__ == '__main__': main(*sys.argv[1:4])
