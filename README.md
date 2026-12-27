# NEXYS Umbrela pro Home Assistant

Stropní radary NEXYS Umbrela v Home Assistantu: počet osob, obsazená místa k sezení, zóny a živá mapa místnosti. Radarů může být v domě kolik chceš.

## Instalace

**Přes HACS (doporučeno):** HACS → tři tečky vpravo nahoře → Vlastní repozitáře → vlož `https://github.com/nexys-cz/HA-NEXYS-Umbrela`, druh Integrace → Přidat. Pak ji v HACS vyhledej, dej Stáhnout a restartuj Home Assistant.

O nové verzi dá Home Assistant vědět v **Nastavení → Aktualizace**. Po aktualizaci ho restartuj.

U každého radaru jsou v části **Diagnostika** údaje: verze integrace, její zdroj (GitHub přes HACS, nebo ruční instalace) a jestli je k dispozici aktualizace. Integrace se na poslední vydání ptá GitHubu po startu a pak každou hodinu, hned to udělá tlačítko **Zkontrolovat aktualizaci**. Novou verzi pak rovnou ukáže i Nastavení → Aktualizace, pokud je integrace stažená přes HACS.

**Ručně:** složku `custom_components/nexys_umbrela` zkopíruj do `/config/custom_components/` v Home Assistantu a restartuj ho.

## Přidání radaru

- Radar, který se v síti ohlásí, najdeš v **Nastavení → Zařízení a služby** mezi objevenými zařízeními. Klepni na Přidat a zvol název a místnost.
- Když tam není, dej **Přidat integraci → NEXYS Umbrela**. Prohledá se domácí síť, trvá to asi 10 sekund.
- Další radary se pak hledají samy při startu a každých 6 hodin.

Radar se pozná podle typu zařízení `nexys.umbrela` (záloha: název začíná `nexys-umbrela`) a rozliší podle MAC adresy. Název ani IP adresa se tedy mohou změnit.

Hledá se v síti, ve které je Home Assistant, nejvýš 256 adres na každé síťové kartě. Radar v jiné síti přidáš IP adresou.

## Čidla sezení a zón

Vznikají podle výkresu na stránce radaru. Co je tam označené „Dá se tam být“ (gauč, křeslo, postel, židle…), dostane vlastní čidlo obsazenosti s názvem podle popisku. Stejné názvy se číslují: Gauč, Gauč 2, Gauč 3. Kusy se stejným popiskem, které se dotýkají, jsou jeden celek.

Po přejmenování ve výkresu se přejmenuje i čidlo, jeho `entity_id` ale zůstává, takže automatizace fungují dál. Po smazání z výkresu čidlo zmizí. Název, který si nastavíš v Home Assistantu, má přednost.

Když se zóna jmenuje stejně jako nábytek, dostane její čidlo příponu, třeba „Gauč (zóna)“.

## Světla, televize, topení a hodnoty místnosti

1. Na stránce radaru dej **Upravit místnost → Nábytek a doplňky → Světla a doplňky** a nakresli stropní světlo, lampu, bodové světlo, LED pásek, televizi nebo radiátor. Dosah světla nastavíš tažením bodu na jeho okraji.
2. U každého prvku rozhoduje zaškrtnutí **Propojit s Home Assistantem**, jestli se v Home Assistantu nabídne. Světla, televize a topení ho mají zaškrtnuté samy, u oken, pračky a dalších kusů ho zaškrtni.
3. V Home Assistantu otevři **Nastavení → Zařízení a služby → NEXYS Umbrela → ozubené kolo u radaru**:
   - **Prvky na mapě a jejich entity:** ke každému prvku vyber entitu.
   - **Co ukázat u prvků na mapě:** stav, jas, požadovaná nebo naměřená teplota, případně hodnoty dalších entit, třeba výkon pračky.
   - **Hodnoty místnosti nad mapou:** teplota, vlhkost, osvětlení, CO₂, termostat a další čidla. S termostatem se ukáže „22,4 °C → 23 °C“, tedy naměřená a požadovaná teplota.

Karta kreslí světlo ve skutečné barvě a jasu, obrazovku televize podle toho, jestli hraje, a radiátor oranžově, když topí. U okna jde vybrat čidlo otevření a žaluzie: otevřené okno má na mapě pootevřená křídla a žaluzie jsou lišta podél okna, vyplněná podle toho, jak moc jsou stažené.

Klepnutí na světlo nebo televizi je zapne nebo vypne, podržení otevře podrobnosti. U ostatních prvků otevře podrobnosti už klepnutí, aby se topení, pračka nebo žaluzie nepřepnuly omylem.

Propojení vydrží i přesunutí a přejmenování prvku ve výkresu. Radar o stavu entit nic neví, na jeho vlastní stránce jsou jen značky.

## Mapa na dashboard

Upravit dashboard → Přidat kartu → **NEXYS Umbrela** → vyber radar. Po instalaci může být potřeba obnovit stránku (Ctrl+F5).

Karta ukazuje přímo mapu ze stránky radaru, takže je vždy stejná jako na jeho webu, včetně obcházení nábytku. Změna výkresu se v ní objeví do půl minuty.

Plné kolečko je osoba, kterou radar vidí. Prázdné je odhad: radar ji ztratil z dohledu, ale neodešla dveřmi.

Každá karta má vlastní nastavení, stejný radar tedy může být na dashboardu víckrát a pokaždé vypadat jinak. Upravit dashboard → Upravit u karty:

- **Vzhled:** barvy podle Home Assistanta, světlé, nebo tmavé; pozadí jako na webu radaru, nebo jako ostatní karty; barva osob a stop; největší výška mapy
- **Co ukázat:** nadpis, počet osob, stopy pohybu (posledních 30 sekund), historie příchodů a odchodů (posledních 60 událostí, po restartu radaru začíná znovu), nábytek a jeho popisky, kudy se sedá, stav světel, televize a dalších prvků, tmavnutí mapy (podle stropního světla, podle čidla osvětlení, nebo nikdy), hodnoty místnosti, dveře a okna, mřížka, rozměry, značka radaru, zóny

Vypnutí nábytku ho jen skryje, osoby ho obcházejí dál.

Stránku i data předává Home Assistant, takže mapa funguje i zvenku a radar se do internetu nevystavuje.

## Co radar potřebuje

- program Umbrela s částmi `web_server` a `api` verze aspoň 0.8.9, pro čidla sezení a zón aspoň 0.9.8, pro světla 0.9.9, pro zaškrtávání prvků k propojení 0.9.10, pro okna 0.9.11
- `api` bez šifrování. Se šifrováním se radar přidá jen tehdy, když se v síti ohlásí sám.
- vlastní IP adresu. Do dalšího radaru proto nenahrávej nastavení s `use_address` prvního radaru.
