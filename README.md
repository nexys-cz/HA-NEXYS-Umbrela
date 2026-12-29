# NEXYS Umbrela pro Home Assistant

Stropní radary NEXYS Umbrela v Home Assistantu: počet osob, obsazená místa k sezení, zóny a živá mapa místnosti. Umbrel může být v domě kolik chceš a každá může mít až 10 místností.

## Instalace

**Home Assistant 2026.11 a novější (doporučeno):** Nastavení → **Marketplace** → vpravo nahoře **Přidat z odkazu** (Add from link) → vlož `https://github.com/nexys-cz/NEXYS-Umbrela-HA`. Marketplace si k tomu poprvé řekne o propojení s účtem GitHub, bez něj vlastní repozitáře nečte. Pak integraci v seznamu otevři, dej **Instalovat** a restartuj Home Assistant.

Potřebuje Home Assistant 2026.10 nebo novější.

**Home Assistant 2026.10 s HACS:** HACS → tři tečky vpravo nahoře → Vlastní repozitáře → vlož stejnou adresu, druh Integrace → Přidat. Pak ji vyhledej, dej Stáhnout a restartuj Home Assistant.

O nové verzi dá Home Assistant vědět v **Nastavení → Aktualizace**. Po aktualizaci ho restartuj.

U každé Umbrely jsou v části **Diagnostika** údaje: verze integrace, její zdroj (Marketplace, HACS, nebo ruční instalace) a jestli je k dispozici aktualizace. Integrace se na poslední vydání ptá GitHubu po startu a pak každou hodinu, hned to udělá tlačítko **Zkontrolovat aktualizaci**. Novou verzi pak rovnou ukáže i Nastavení → Aktualizace, pokud je integrace nainstalovaná přes Marketplace nebo HACS.

**Ručně:** složku `custom_components/nexys_umbrela` zkopíruj do `/config/custom_components/` v Home Assistantu a restartuj ho.

## Přidání radaru

- Radar, který se v síti ohlásí, najdeš v **Nastavení → Zařízení a služby** mezi objevenými zařízeními. Klepni na Přidat a zvol název a místnost.
- Když tam není, dej **Přidat integraci → NEXYS Umbrela**. Prohledá se domácí síť, trvá to asi 10 sekund.
- Další radary se pak hledají samy při startu a každých 6 hodin.

Radar se pozná podle typu zařízení `nexys.umbrela` (záloha: název začíná `nexys-umbrela`) a rozliší podle MAC adresy. Název ani IP adresa se tedy mohou změnit.

Hledá se v síti, ve které je Home Assistant, nejvýš 256 adres na každé síťové kartě. Radar v jiné síti přidáš IP adresou.

## Umbrela a její místnosti

V **Nastavení → Zařízení a služby → NEXYS Umbrela** je každá Umbrela jedna položka a pod ní jsou její místnosti:

- **Umbrela:** společné nastavení (ozubené kolo). IP adresa radaru, verze programu a přehled místností.
- **Místnosti:** každá má vlastní zařízení a vlastní nastavení. Prvky a entity z jedné se nepletou do druhé.

Místnost, kde radar visí, je tam vždycky a patří k ní osoby, místa k sezení a zóny. Další místnosti ukazují mapu, nábytek a stav zařízení, osoby v nich vidět nejsou.

**Přidání místnosti:** na stránce radaru ji založ se zaškrtnutým **Zobrazit v Home Assistantu** a nakresli ji. U hotové místnosti je stejná volba v **Upravit místnost**. Do minuty se objeví sama, hned ji načte tlačítko **Načíst místnosti**. Když se jmenuje stejně jako některá oblast, rovnou se do ní zařadí.

Přejmenování na stránce radaru se do Home Assistantu přenese. Když zaškrtnutí zrušíš, místnost zmizí a po novém zaškrtnutí se vrátí i s nastavením. Když ji smažeš v Home Assistantu, sama se nevrátí, zpátky ji přidá tlačítko **Načíst místnosti**.

## Čidla sezení a zón

Vznikají podle výkresu na stránce radaru. Co je tam označené „Dá se tam být“ (gauč, křeslo, postel, židle…), dostane vlastní čidlo obsazenosti s názvem podle popisku. Stejné názvy se číslují: Gauč, Gauč 2, Gauč 3. Kusy se stejným popiskem, které se dotýkají, jsou jeden celek.

Po přejmenování ve výkresu se přejmenuje i čidlo, jeho `entity_id` ale zůstává, takže automatizace fungují dál. Po smazání z výkresu čidlo zmizí. Název, který si nastavíš v Home Assistantu, má přednost.

Když se zóna jmenuje stejně jako nábytek, dostane její čidlo příponu, třeba „Gauč (zóna)“.

## Světla, televize, topení a hodnoty místnosti

1. Na stránce radaru dej **Upravit místnost → Nábytek a doplňky** a ze záložek **Světla** a **Doplňky** přidej stropní světlo, lampu, LED pásek, televizi, radiátor, klimatizaci nebo garážová vrata. Dosah světla nastavíš tažením bodu na jeho okraji.
2. U každého prvku rozhoduje zaškrtnutí **Propojit s Home Assistantem**, jestli se v Home Assistantu nabídne. Světla, televize, topení, klimatizace, garážová vrata a robotický vysavač ho mají zaškrtnuté samy, u pračky a dalších kusů ho zaškrtni. Okna a dveře mají vlastní volby.
3. V Home Assistantu otevři **Nastavení → Zařízení a služby → NEXYS Umbrela** a u místnosti dej **Nastavit místnost**:
   - **Prvky na mapě a jejich entity:** ke každému prvku vyber entitu.
   - **Co ukázat u prvků na mapě:** stav, jas, požadovaná nebo naměřená teplota, případně hodnoty dalších entit, třeba výkon pračky.
   - **Hodnoty nad mapou:** teplota, vlhkost, osvětlení, CO₂, termostat a další čidla. S termostatem se ukáže „22,4 °C → 23 °C“, tedy naměřená a požadovaná teplota.
   - **Oblast v Home Assistantu:** kam místnost patří.

Karta kreslí světlo ve skutečné barvě a jasu, obrazovku televize podle toho, jestli hraje, a radiátor oranžově, když topí. U okna na stránce radaru zvolíš, jestli má čidlo otevření a jaké má stínění (vodorovné nebo svislé žaluzie, roleta, závěs), u dveří čidlo otevření. Otevřené okno a dveře jsou na mapě oranžově, zavřené dveře mají křídlo ve zdi. Stínění je lišta podél okna, vyplněná podle toho, jak moc je zatažené.

Za oknem může být vidět, jak je venku. Na stránce radaru u okna zaškrtni **Zobrazit za oknem denní dobu**, **Zobrazit za oknem počasí**, nebo obojí. Denní doba se řídí sluncem v Home Assistantu, předpověď vybereš v nastavení Umbrely (jediná se použije sama). Zatažené stínění výhled zakryje.

Klimatizace a tepelné čerpadlo ukazují modrý proud vzduchu, když chladí, a oranžový, když topí. Když jsou vypnuté nebo v klidu, neukazují nic. Radiátor sálá, u podlahového topení postupuje teplo hadem, v bojleru a kotli je vidět ohřev. Bojler nebo topení jde propojit i se zásuvkou nebo s měřením spotřeby: topí, když bere víc než 10 W. Garážová vrata ukazují, jak moc jsou otevřená, podle ovládání vrat nebo podle čidla. Robotický vysavač, ventilátor a čistička se zvýrazní, když běží.

Klepnutí na cokoli na mapě vždy jen otevře podrobnosti, ovládá se až v nich. Z mapy se nic nezapne ani nevypne omylem.

Propojení vydrží i přesunutí a přejmenování prvku ve výkresu. Radar o stavu entit nic neví, na jeho vlastní stránce jsou jen značky.

## Mapa na dashboard

Upravit dashboard → Přidat kartu → **NEXYS Umbrela** → vyber místnost. Karta zůstane u vybrané místnosti, i když ji přejmenuješ nebo radar přepneš jinam. Po instalaci může být potřeba obnovit stránku (Ctrl+F5).

Karta ukazuje přímo mapu ze stránky radaru, takže je vždy stejná jako na jeho webu, včetně obcházení nábytku. Změna výkresu se v ní objeví do půl minuty.

Plné kolečko je osoba, kterou radar vidí. Prázdné je odhad: radar ji ztratil z dohledu, ale neodešla dveřmi.

Každá karta má vlastní nastavení, stejná místnost tedy může být na dashboardu víckrát a pokaždé vypadat jinak. Upravit dashboard → Upravit u karty:

- **Vzhled:** 3D pohled; barvy podle Home Assistanta, světlé, nebo tmavé; pozadí jako na webu radaru, nebo jako ostatní karty; barva osob a stop; největší výška mapy
- **Zobrazit:** nadpis, počet osob, stopy pohybu (posledních 30 sekund), historie příchodů a odchodů (posledních 60 událostí, po restartu radaru začíná znovu), nábytek a jeho popisky, kudy se sedá, stav světel, televize a dalších prvků, tmavnutí mapy (podle čidla osvětlení, podle denní doby, podle stropního světla, nebo nikdy), hodnoty místnosti, dveře a okna, průchody do sousedních místností a jejich názvy, mřížka, rozměry, značka radaru, zóny

Vypnutí nábytku ho jen skryje, osoby ho obcházejí dál.

### 3D pohled

Místnost se otáčí tažením do stran. Přiblížíš ji tlačítky, dvěma prsty nebo kolečkem s klávesou Ctrl, posuneš dvěma prsty nebo tažením se Shiftem. Tlačítko se šipkou nebo dvojí klepnutí na podlahu vrátí původní pohled. Natočení si pamatuje každý prohlížeč zvlášť. Výchozí pohled místnosti nastavíš na stránce radaru v **Upravit místnost → Nastavit výchozí 3D pohled**, platí pak na stránce i na kartě. Když ho chceš mít na některé kartě jiný, natoč a přibliž náhled v jejím nastavení a klepni na Uložit současný pohled jako výchozí. Tlačítko v rohu mapy ji roztáhne na celou obrazovku. Kreslení výkresu zůstává na stránce radaru v pohledu shora, kde má 3D pohled vlastní zaškrtnutí.

Osoba na gauči, křesle nebo židli se kreslí jako sedící. Na posteli nejdřív sedí, a když se asi 20 vteřin nehýbe, leží hlavou k polštáři. U každého kusu jde na stránce radaru zvolit, jestli se na něm sedí, leží, nebo nejdřív sedí a pak leží. Je to jen kresba podle nábytku, radar sezení od ležení nerozezná a na počítání osob to nemá vliv.

Barvu a typ nábytku (židle kuchyňská nebo kancelářská, stůl jídelní, konferenční, psací nebo ostrůvek, skříň vysoká nebo nízká) nastavíš na stránce radaru po klepnutí na kus v úpravě místnosti.

Výška místnosti ve 3D je výška radaru. U okna jde zadat výška parapetu a okna, u dveří bez čidla, jestli se mají ukazovat otevřené, nebo zavřené. Barva a vzor podlahy a barva každé stěny se vybírá v úpravě místnosti, když není označený žádný kus.

Schody přidáš mezi nábytkem. Šipka ukazuje, kam se po nich odchází, a radar je bere jako dveře uvnitř místnosti: kdo se na nich ztratí, odešel, kdo se na nich objeví, přišel. U volby „Jen stupně v místnosti“ se jen kreslí.

Stránku i data předává Home Assistant, takže mapa funguje i zvenku a radar se do internetu nevystavuje.

## Co radar potřebuje

- program Umbrela s částmi `web_server` a `api` verze aspoň 0.8.9, pro čidla sezení a zón aspoň 0.9.8, pro světla 0.9.9, pro zaškrtávání prvků k propojení 0.9.10, pro okna 0.9.11, pro dveře a druh stínění 0.9.13, pro 3D pohled a barvy nábytku 0.9.14, pro výšky, barvu místnosti a výchozí stav dveří 0.9.15, pro přiblížení 3D mapy, schody, vzor podlahy a barvu každé stěny 0.9.16, pro LED podsvícení nábytku, Kallax, poličky a druhou barvu nábytku 0.9.17, pro jas okolí, barvu dveří a počet dveří u skříně 0.9.18. Další místnosti potřebují 0.11.0, výhled z okna 0.12.0
- `api` bez šifrování. Se šifrováním se radar přidá jen tehdy, když se v síti ohlásí sám.
- vlastní IP adresu. Do dalšího radaru proto nenahrávej nastavení s `use_address` prvního radaru.
