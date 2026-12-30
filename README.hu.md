# ADS-B vevő Home Assistanthoz

[English](README.md)

A saját ADS-B vevőd adatai a Home Assistantban: a vett gépek száma, a
legközelebbi gép, a közeli gépek a térképen, és események automatizálásokhoz.
Csak olvas a vevőről a helyi hálózaton; nem kell hozzá felhő vagy fiók.

## Támogatott vevők

A típust a cím alapján automatikusan felismeri.

| Vevő | Állapot |
|---|---|
| Plane Finder Radar | valódi eszközön tesztelve |
| Plane Finder Client Radar hardver nélkül | szimulált adatokkal tesztelve |
| readsb, tar1090, dump1090-fa, PiAware/SkyAware, ADSBexchange és más, HTTP-n `aircraft.json` fájlt adó vevő | a formátum dokumentációja alapján készült, szimulált adatokkal tesztelve |

## Telepítés

Legalább Home Assistant 2025.8 kell.

**HACS:** HACS → ⋮ → *Egyéni tárolók*, add hozzá a
`https://github.com/hegedussz/ha-adsb-receiver` címet *Integráció* típussal,
töltsd le az **ADS-B Receiver** integrációt, majd indítsd újra a Home Assistantot.

**Kézzel:** másold a `custom_components/adsb_receiver` mappát a konfigurációd
`custom_components` mappájába, majd indítsd újra.

Ezután a *Beállítások → Eszközök és szolgáltatások* alatt add hozzá az **ADS-B
Receiver** integrációt, és írd be a vevő címét, például `192.168.1.50` vagy
`http://192.168.1.50/tar1090`.

A közelségi sugár (alapból 50 km), a frissítési időköz (10 mp) és a térképes
megjelenítés az integráció beállításaiban módosítható.

## Entitások

| Entitás | Vevő |
|---|---|
| Repülőgépek, pozícióval rendelkező, MLAT, közeli (darabszám) | mind |
| Legközelebbi repülőgép; attribútumként típus, lajstromjel, magasság, sebesség… | mind |
| Legközelebbi és legtávolabbi gép távolsága | mind |
| Vészhelyzet: 7500/7600/7700 squawk vagy ADS-B vészjelzés (ebbe a betegszállítás és a kevés üzemanyag is beletartozik) | mind |
| Üzenetsebesség, utolsó indulás | Plane Finder; más vevőn, ha van `stats.json` |
| Plane Finder feltöltés, MLAT-kapcsolat, feltöltött adat (alapból letiltva) | Plane Finder |
| Hőmérséklet, GPS antenna, GPS vétel | Plane Finder Radar |

A távolság a vevő helyétől számít, vagy ha a vevő nem adja meg, akkor a Home
Assistantban beállított helytől.

A térképkártya, az adatbázis-kizárás és az automatizálás mintája az
[angol leírásban](README.md#map) található.

## Licenc

MIT. Nem áll kapcsolatban a Plane Finderrel vagy más vevőprojekttel.
