"""More objects: the rest of the Messier list, bright NGC objects, double stars and bright stars.

One per line:  id | name | kind | RA (hours minutes) | Dec (degrees minutes) | magnitude
J2000 positions, checked against OpenNGC (deep sky) and HYG (stars). Catalogues disagree on
the brightness of big fuzzy objects, so for nebulae and galaxies we keep the fainter value.
Left out on purpose: M40, M73 and M102 (not real deep-sky objects, or disputed).
"""
TABLE = """
M2|M2 Globular Cluster|globular cluster|21 33.5|-00 49|6.5
M4|M4 Globular Cluster|globular cluster|16 23.6|-26 32|5.6
M5|M5 Globular Cluster|globular cluster|15 18.6|+02 05|5.6
M6|Butterfly Cluster|open cluster|17 40.3|-32 15|4.2
M9|M9 Globular Cluster|globular cluster|17 19.2|-18 31|7.7
M10|M10 Globular Cluster|globular cluster|16 57.1|-04 06|6.6
M11|Wild Duck Cluster|open cluster|18 51.1|-06 16|5.8
M12|M12 Globular Cluster|globular cluster|16 47.2|-01 57|6.7
M14|M14 Globular Cluster|globular cluster|17 37.6|-03 15|7.6
M15|M15 Globular Cluster|globular cluster|21 30.0|+12 10|6.2
M16|Eagle Nebula|nebula|18 18.8|-13 49|6.0
M17|Omega Nebula|nebula|18 20.4|-16 10|7.0
M18|M18 Open Cluster|open cluster|18 20.0|-17 06|6.9
M19|M19 Globular Cluster|globular cluster|17 02.6|-26 16|6.8
M20|Trifid Nebula|nebula|18 02.7|-22 58|8.5
M21|M21 Open Cluster|open cluster|18 04.2|-22 29|5.9
M23|M23 Open Cluster|open cluster|17 57.0|-18 59|5.5
M24|Sagittarius Star Cloud|star cloud|18 16.8|-18 33|4.6
M25|M25 Open Cluster|open cluster|18 31.8|-19 07|4.6
M26|M26 Open Cluster|open cluster|18 45.3|-09 23|8.0
M28|M28 Globular Cluster|globular cluster|18 24.5|-24 52|6.8
M29|M29 Open Cluster|open cluster|20 23.9|+38 31|6.6
M30|M30 Globular Cluster|globular cluster|21 40.4|-23 11|7.2
M32|M32 Galaxy|galaxy|00 42.7|+40 52|8.1
M34|M34 Open Cluster|open cluster|02 42.1|+42 44|5.2
M35|M35 Open Cluster|open cluster|06 08.9|+24 20|5.1
M36|M36 Open Cluster|open cluster|05 36.3|+34 08|6.0
M37|M37 Open Cluster|open cluster|05 52.3|+32 33|5.6
M38|M38 Open Cluster|open cluster|05 28.7|+35 50|6.4
M39|M39 Open Cluster|open cluster|21 32.2|+48 26|4.6
M41|M41 Open Cluster|open cluster|06 46.0|-20 45|4.5
M43|De Mairan's Nebula|nebula|05 35.5|-05 16|9.0
M46|M46 Open Cluster|open cluster|07 41.8|-14 49|6.1
M47|M47 Open Cluster|open cluster|07 36.6|-14 29|4.4
M48|M48 Open Cluster|open cluster|08 13.7|-05 45|5.8
M49|M49 Galaxy|galaxy|12 29.8|+08 00|8.4
M50|M50 Open Cluster|open cluster|07 02.8|-08 23|5.9
M52|M52 Open Cluster|open cluster|23 24.8|+61 35|6.9
M53|M53 Globular Cluster|globular cluster|13 12.9|+18 10|7.6
M54|M54 Globular Cluster|globular cluster|18 55.1|-30 29|7.6
M55|M55 Globular Cluster|globular cluster|19 40.0|-30 58|6.3
M56|M56 Globular Cluster|globular cluster|19 16.6|+30 11|8.3
M58|M58 Galaxy|galaxy|12 37.7|+11 49|10.3
M59|M59 Galaxy|galaxy|12 42.0|+11 39|9.6
M60|M60 Galaxy|galaxy|12 43.7|+11 33|8.8
M61|M61 Galaxy|galaxy|12 21.9|+04 28|10.3
M62|M62 Globular Cluster|globular cluster|17 01.2|-30 07|6.5
M63|Sunflower Galaxy|galaxy|13 15.8|+42 02|8.6
M64|Black Eye Galaxy|galaxy|12 56.7|+21 41|8.5
M65|M65 Galaxy|galaxy|11 18.9|+13 06|9.3
M66|M66 Galaxy|galaxy|11 20.3|+12 59|8.9
M67|M67 Open Cluster|open cluster|08 51.4|+11 49|6.1
M68|M68 Globular Cluster|globular cluster|12 39.5|-26 45|7.8
M69|M69 Globular Cluster|globular cluster|18 31.4|-32 21|7.6
M70|M70 Globular Cluster|globular cluster|18 43.2|-32 18|7.9
M71|M71 Globular Cluster|globular cluster|19 53.8|+18 47|8.2
M72|M72 Globular Cluster|globular cluster|20 53.5|-12 32|9.3
M74|M74 Galaxy|galaxy|01 36.7|+15 47|9.4
M75|M75 Globular Cluster|globular cluster|20 06.1|-21 55|8.5
M76|Little Dumbbell Nebula|planetary nebula|01 42.3|+51 35|10.1
M77|M77 Galaxy|galaxy|02 42.7|-00 01|8.9
M78|M78 Nebula|nebula|05 46.8|+00 05|8.3
M79|M79 Globular Cluster|globular cluster|05 24.2|-24 31|7.7
M80|M80 Globular Cluster|globular cluster|16 17.0|-22 59|7.3
M82|Cigar Galaxy|galaxy|09 55.9|+69 41|8.4
M83|Southern Pinwheel Galaxy|galaxy|13 37.0|-29 52|7.5
M84|M84 Galaxy|galaxy|12 25.1|+12 53|9.8
M85|M85 Galaxy|galaxy|12 25.4|+18 11|9.1
M86|M86 Galaxy|galaxy|12 26.2|+12 57|8.9
M87|M87 Galaxy|galaxy|12 30.8|+12 23|8.6
M88|M88 Galaxy|galaxy|12 32.0|+14 25|10.3
M89|M89 Galaxy|galaxy|12 35.7|+12 33|9.8
M90|M90 Galaxy|galaxy|12 36.8|+13 10|9.5
M91|M91 Galaxy|galaxy|12 35.4|+14 30|11.0
M92|M92 Globular Cluster|globular cluster|17 17.1|+43 08|6.4
M93|M93 Open Cluster|open cluster|07 44.5|-23 51|6.0
M94|M94 Galaxy|galaxy|12 50.9|+41 07|8.2
M95|M95 Galaxy|galaxy|10 44.0|+11 42|9.7
M96|M96 Galaxy|galaxy|10 46.8|+11 49|9.2
M97|Owl Nebula|planetary nebula|11 14.8|+55 01|9.9
M98|M98 Galaxy|galaxy|12 13.8|+14 54|10.8
M99|M99 Galaxy|galaxy|12 18.8|+14 25|9.9
M100|M100 Galaxy|galaxy|12 22.9|+15 49|9.3
M101|Pinwheel Galaxy|galaxy|14 03.2|+54 21|7.9
M103|M103 Open Cluster|open cluster|01 33.4|+60 39|7.4
M104|Sombrero Galaxy|galaxy|12 40.0|-11 37|8.6
M105|M105 Galaxy|galaxy|10 47.8|+12 35|9.3
M106|M106 Galaxy|galaxy|12 19.0|+47 18|9.3
M107|M107 Globular Cluster|globular cluster|16 32.5|-13 03|7.9
M108|M108 Galaxy|galaxy|11 11.5|+55 40|10.0
M109|M109 Galaxy|galaxy|11 57.6|+53 22|9.8
M110|M110 Galaxy|galaxy|00 40.4|+41 41|8.1
NGC869|Double Cluster|open cluster|02 19.1|+57 08|4.3
NGC457|Owl Cluster|open cluster|01 19.5|+58 17|6.4
NGC752|NGC 752 Open Cluster|open cluster|01 57.6|+37 47|5.7
NGC2244|Rosette Cluster|open cluster|06 31.9|+04 56|4.8
NGC2264|Christmas Tree Cluster|open cluster|06 41.0|+09 54|3.9
NGC2392|Eskimo Nebula|planetary nebula|07 29.2|+20 55|9.2
NGC253|Sculptor Galaxy|galaxy|00 47.6|-25 17|7.2
NGC5139|Omega Centauri|globular cluster|13 26.8|-47 29|3.9
NGC104|47 Tucanae|globular cluster|00 24.1|-72 05|4.0
NGC4755|Jewel Box|open cluster|12 53.6|-60 22|4.2
NGC7662|Blue Snowball Nebula|planetary nebula|23 25.9|+42 32|8.3
NGC7009|Saturn Nebula|planetary nebula|21 04.2|-11 22|8.0
Albireo|Albireo|double star|19 30.7|+27 58|3.1
Mizar|Mizar|double star|13 23.9|+54 56|2.2
Almach|Almach|double star|02 03.9|+42 20|2.2
CorCaroli|Cor Caroli|double star|12 56.0|+38 19|2.9
Sirius|Sirius|star|06 45.1|-16 43|-1.5
Canopus|Canopus|star|06 24.0|-52 42|-0.7
Arcturus|Arcturus|star|14 15.7|+19 11|-0.1
Vega|Vega|star|18 36.9|+38 47|0.0
Capella|Capella|star|05 16.7|+46 00|0.1
Rigel|Rigel|star|05 14.5|-08 12|0.1
Procyon|Procyon|star|07 39.3|+05 13|0.4
Betelgeuse|Betelgeuse|star|05 55.2|+07 24|0.5
Altair|Altair|star|19 50.8|+08 52|0.8
Aldebaran|Aldebaran|star|04 35.9|+16 31|0.9
Spica|Spica|star|13 25.2|-11 10|1.0
Antares|Antares|star|16 29.4|-26 26|1.0
Pollux|Pollux|star|07 45.3|+28 02|1.1
Fomalhaut|Fomalhaut|star|22 57.7|-29 37|1.2
Deneb|Deneb|star|20 41.4|+45 17|1.3
Regulus|Regulus|star|10 08.4|+11 58|1.4
"""


def rows() -> list[tuple]:
    """(id, name, kind, ra in degrees, dec in degrees, magnitude) for every line."""
    result = []
    for line in TABLE.strip().splitlines():
        oid, name, kind, ra, dec, mag = line.split("|")
        hours, minutes = map(float, ra.split())
        degrees, arcmin = dec.split()
        sign = -1 if degrees.startswith("-") else 1  # "-00 49" is south, so read the sign itself
        result.append((oid, name, kind, round(15 * (hours + minutes / 60), 3),
                       round(sign * (abs(float(degrees)) + float(arcmin) / 60), 3), float(mag)))
    return result
