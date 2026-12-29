# Změny

## 0.12.2

- **Oprava:** po aktualizaci na 0.12.1 zůstávala v prohlížeči stará karta, takže historie neukazovala jména dveří, a integrace se dál hlásila jako 0.12.0.

## 0.12.1

- **Historie příchodů a odchodů ukazuje jméno dveří**, kterými osoba prošla (firmware 0.22.0). Dveře bez jména se popíšou podle stěny, například „Dveře vlevo“.

## 0.12.0

- **Tmavnutí mapy podle denní doby:** mapa se stmívá se západem slunce a ráno se zase rozsvítí. Čidlo osvětlení k tomu není potřeba.
- **Sousední místnosti** (firmware 0.20.0): podlaha za otevřenými dveřmi a průchody a názvy sousedních místností, každé má svůj přepínač.
- **Přepínače platí ve 2D i 3D:** „Kudy se sedá a opěradla“ a „Rozměry místnosti“ dosud fungovaly jen v pohledu shora (firmware 0.20.0).
- Část nastavení karty „Co ukázat“ se jmenuje „Zobrazit“. U mřížky je napsáno, na jaké podlaze je vidět.

## 0.11.1

- **Karta zůstává u své místnosti:** je navázaná na stálé číslo místnosti. Nezmění ji přejmenování ani přepnutí radaru jinam. Karty z dřívějška se samy vrátí ke své místnosti.
- **Mapa se načte i přes slabší Wi-Fi:** na stránku radaru se čeká déle a karta mezitím napíše, že mapu načítá. Po restartu radaru se stejná stránka nestahuje znovu.
- **Dashboard při načítání neposkakuje:** karta si pamatuje svou velikost a hned si zabere správné místo. Při úplně prvním otevření v novém prohlížeči ho jen odhadne.
- Místnosti jsou ve stejném pořadí jako na stránce radaru a přepnutím radaru se nepřehází (firmware 0.19.2).

## 0.11.0

- Radar jde přepnout do jiné místnosti (firmware 0.19.0, tlačítko „Přepnout radar sem“). Propojené entity, hodnoty nad mapou i oblast zůstanou každé místnosti, nic se nemusí nastavovat znovu.
- Čidla počtu osob a obsazenosti jdou s radarem a zůstávají to tytéž entity. Čidla sezení má každá místnost svoje, po návratu radaru se vrátí.
- Mapa místnosti, kde radar zrovna není, ukazuje jeho místo jako „neaktivní radar“.

## 0.10.3

- **Vlastní názvy dveří a oken:** když si je na stránce radaru pojmenuješ, třeba Vchod, uvidíš stejný název i při propojování s entitami. Bez názvu zůstává Dveře nahoře. Hotová propojení se nemění.

Názvy umí radar od programu 0.17.0. Zbytek funguje i se starším.

## 0.10.2

- **Světlo i ve výklencích:** když má místnost vlastní tvar s výklenkem nebo arkýřem, dosvítí do něj světla i v pohledu shora.

Vlastní tvar místnosti umí radar od programu 0.15.0. Zbytek funguje i se starším.

## 0.10.1

- Příprava na nový název projektu na GitHubu, **NEXYS-Umbrela-HA**. Kontrola aktualizací funguje se starým i novým názvem. Nastavení, radary ani entity se nemění.

## 0.10.0

- **Výhled z okna:** za oknem je vidět denní doba a počasí. Modrá obloha, oranžový západ, noc s hvězdami, mraky, déšť, sníh, mlha i blesky. Ve 3D přímo za sklem, v pohledu shora má okno barvu oblohy a malou značku počasí.
- **U každého okna zvlášť** zaškrtneš na stránce radaru v Upravit místnost denní dobu, počasí, nebo obojí. Zatažené stínění výhled zakryje.
- **Odkud se bere počasí,** vybereš jednou v nastavení Umbrely. Když máš v Home Assistantu jen jednu předpověď, použije se sama.

Výhled z okna umí radar od programu 0.12.0. Zbytek funguje i se starším.

## 0.9.1

- **Výchozí 3D pohled místnosti:** nastavíš ho jednou na stránce radaru v Upravit místnost a karta v něm mapu ve 3D otevře taky. Pohled uložený přímo v kartě má přednost.
- **Oprava:** ve 3D se u dalších místností kreslila tlačítka − a + dvakrát přes sebe.

Výchozí pohled místnosti umí radar od programu 0.11.3. Zbytek funguje i se starším.

## 0.9.0

- **Místnosti:** jedna Umbrela může mít v Home Assistantu víc místností. Založíš a nakreslíš je na stránce radaru, zaškrtneš Zobrazit v Home Assistantu a do minuty se objeví samy.
- **Nastavení zvlášť:** u Umbrely je jen to společné (adresa radaru, verze, přehled místností). Entity, hodnoty nad mapou a oblast má každá místnost svoje.
- **Karta:** v nastavení se vybírá místnost. Každá má vlastní mapu, 3D i výchozí pohled.
- **Dosavadní nastavení se převede samo** k místnosti, kde radar visí. Entity i jejich `entity_id` zůstávají, zařízení se jmenuje podle místnosti. Údaje o integraci se přesunou k zařízení Umbrela.

Potřebuje Home Assistant 2026.10 nebo novější. Další místnosti umí radar od programu 0.11.0.

## 0.8.8

- **Klepnutí nic nepřepíná:** u všech prvků na mapě se nejdřív otevřou podrobnosti a ovládá se až v nich. Dřív klepnutí rovnou zapínalo a vypínalo světla a televize.
- **Klimatizace a tepelné čerpadlo bez textu:** co dělají, ukazuje jen pohyblivý proud vzduchu. Vypnuté nebo v klidu neukazují nic. Kdo chce slova nebo teplotu, zapne si je u kusu v nastavení integrace.
- **Radiátor sálá** místo oranžového obdélníku.
- **Podlahové topení, bojler, kotle a tepelné čerpadlo** se při ohřevu hýbou. Bojler a kotle se teď k propojení nabízejí samy a stačí jim i zásuvka nebo měření spotřeby.

Nové kresby potřebují v radaru program 0.11.2. Zbytek funguje i se starším.

## 0.8.7

- **Klimatizace a tepelné čerpadlo:** u kusu je teď vždy napsané, co právě dělá: Chladí, Topí, Odvlhčuje, Větrá, Odmrazuje, V klidu nebo Vypnuto. Pozná to i u klimatizace, která do Home Assistantu posílá jen zvolený režim.
- **Celá obrazovka:** nové tlačítko v rohu mapy. Zpátky stejným tlačítkem nebo klávesou Esc.
- **Vlastní výchozí pohled:** v nastavení karty natoč a přibliž náhled a ulož ho. Karta se pak na všech zařízeních otevře takhle a tlačítko Obnovit pohled se k němu vrátí.
- Mapa kreslí nové technické kusy ze stránky radaru: tepelné čerpadlo, kotle, nádoby, rozvaděč, měřiče a další.

Technické kusy potřebují v radaru program 0.11.1. Ostatní novinky fungují i se starším.

## 0.8.6

- **Klimatizace na mapě:** ukáže modrý proud vzduchu, když chladí, oranžový, když topí, a k tomu nastavenou teplotu. Pozná i odvlhčování a větrání.
- **Garážová vrata:** propoj je s ovládáním vrat nebo s čidlem. Mapa ukáže, jak moc jsou otevřená.
- **Robotický vysavač, ventilátor a čistička vzduchu** jsou na mapě vidět, když běží.
- Mapa kreslí všechny nové kusy ze stránky radaru: světla, lampy, květiny, doplňky do bytu, zahradu a garáž.

Klepnutí na klimatizaci a vrata jen otevře podrobnosti, nic nepřepne. Novinky potřebují v radaru program 0.10.1.

## 0.8.5

- **Kus nábytku si můžeš pojmenovat, jak chceš.** Program 0.10.0 v radaru ukládá, co kus je, a integrace to z výkresu čte. Televize, topení a židle se tak poznají, i když se jmenují jinak.

Starší program v radaru funguje dál beze změny.

## 0.8.4

- **Klepnutím na nábytek ovládáš jeho LED.** Podržení ukáže podrobnosti. Má-li kus i vlastní entitu, otevřeš ji klepnutím na štítek s hodnotou. U televize dál ovládáš televizi a LED má pravou třetinu.
- **Monitor a notebook** se na mapě rozsvítí, když je propojená entita zapnutá. Klepnutí jen otevře podrobnosti, aby zásuvka omylem nevypnula počítač.
- **Jas okolí místnosti:** nová volba ve Vzhledu karty. Světlé pozadí už tolik nesvítí a v šeru ztmavne spolu s místností.
- Světla jsou na mapě lépe vidět: mají obrys, a když svítí, i záři kolem. LED pásky a podsvícení září silněji a je na nich víc znát nastavený jas.
- Mapa ukazuje novinky ze stránky radaru: barvu dveří, počet dveří u skříně a linky a madla skříní, komod a linky.

Novinky potřebují v radaru program 0.9.18.

## 0.8.3

- **LED podsvícení nábytku:** kusu, u kterého ho na stránce radaru zaškrtneš, se v nastavení integrace nabídne vlastní světlo. Mapa pak ukáže jeho barvu a jas a klepnutím ho zapneš.
- **Šero podle luxů:** když je v Hodnotách místnosti vybrané čidlo osvětlení, mapa se podle něj ztmaví sama. Dřív se to muselo zapnout v kartě. Ve 3D je šero výraznější.
- Osoba ve 3D neprochází nábytkem.
- Mapa ukazuje novinky ze stránky radaru: Kallax a komodu s vlastním počtem přihrádek a šuplíků, poličky a nábytek pověšený na zdi, výšku LED pásku a niku pod stropem, druhou barvu nábytku a konferenční stolek bez nohou.

Novinky potřebují v radaru program 0.9.17.

## 0.8.2

- **Přiblížení 3D mapy:** tlačítky, dvěma prsty nebo kolečkem s klávesou Ctrl. Posun dvěma prsty nebo tažením se Shiftem, jedno tlačítko vrátí původní pohled.
- Sedící osoba má lepší podobu a její nohy se schovají za nábytek.
- Mapa ukazuje novinky ze stránky radaru: schody, dlažbu nebo prkna na podlaze, barvu každé stěny zvlášť a u nábytku volbu, jestli se na něm sedí, nebo leží.

Novinky potřebují v radaru program 0.9.16.

## 0.8.1

- Místnost je ve 3D vysoká podle výšky radaru, dveře, okna a nábytek mají skutečné výšky.
- Osoba na gauči, křesle nebo židli opravdu sedí a kouká od opěradla.
- Dveře bez čidla se ukazují otevřené, nebo zavřené, podle volby na stránce radaru. U okna tam nastavíš výšku parapetu a okna.
- Mapa ukazuje barvu podlahy a stěn nastavenou na stránce radaru.

Novinky potřebují v radaru program 0.9.15.

## 0.8.0

- **3D pohled na mapě.** V nastavení karty ho zapneš ve Vzhledu, každá karta ho má zvlášť. Tažením do stran místnost otočíš, dvojím klepnutím na podlahu pohled srovnáš. Klepnutí na světla a televizi funguje stejně jako v pohledu shora.
- Ve 3D je vidět, kdo sedí a kdo leží. Odvozuje se to z nábytku, na kterém osoba je; radar sám polohu těla nepozná.
- Světla, televize, topení, dveře, okna a žaluzie se ve 3D ukazují podle skutečného stavu.
- Mapa ukazuje barvy nábytku a jeho typ (kuchyňská nebo kancelářská židle, jídelní, konferenční nebo psací stůl, vysoká nebo nízká skříň), nastavené na stránce radaru.

3D pohled, barvy a typy potřebují v radaru program 0.9.14. Se starším funguje karta dál jako dosud.
