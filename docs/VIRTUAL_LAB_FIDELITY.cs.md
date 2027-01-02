# Virtual Lab: plán věrné emulace

Stav 29. 12. 2026. Hotová je část „Co už platí“ a kroky 1 a 3, krok 4 běží s popsanými mezemi, zbytek je návrh ke schválení.
Navazuje na [VIRTUAL_LAB.md](VIRTUAL_LAB.md). `hardware_claim` zůstává `none`,
dokud výsledek nepotvrdí skutečné zařízení.

## Co znamená „věrný“

Jedno číslo „100 %“ by nic neříkalo. Každá vrstva má vlastní měřitelný cíl:

| Vrstva | Dnes | Cíl |
| --- | --- | --- |
| Logika gest | Původní firmware, vybrané funkce, vstup a čas dodává hostitel | Celá cesta od pinu po požadavek na událost v původním kódu |
| Čas | Tick 1 ms z firmwaru, bez měření | Tick a zpoždění ověřené měřením |
| Start, RTOS, přerušení, spánek | Reset → `main` → všechny úlohy běží 5 s virtuálního času. Přerušení od pinů a spánek ano, doba probuzení je vstup | Totéž se změřenou dobou probuzení a zavaděčem |
| Matter, Thread, HA | Skutečné implementace, simulované rádio a zařízení z Matter.js | Zařízení řízené přímo emulovaným firmwarem |
| Mechanika a elektrika | Ideální hrany | Naměřené průběhy ze skutečného kolečka a tlačítka |
| Rádio, baterie, optika LED | Nemodelováno | Naměřená rozdělení, ne simulace fyziky |

Poslední dva řádky žádný výkon počítače nenahradí. Potřebují měření.

## Co už platí (ověřeno 29. 12. 2026 na M5)

- Původní firmware běží v linux/arm64 kontejneru bez sítě, bez oprávnění a se
  vstupy jen pro čtení: `~/dev/BILRESA-RESEARCH/heldout-lab-mac`.
- Ze 206 porovnatelných logů z Windows je 202 shodných v každém údaji. Zbylé 4
  jsou z dávky se seedem 411: tři se liší jen číslováním cest (po převodu jsou
  shodné) a seed 411 na Windows skončil `missing-return`, tady doběhne.
- Příčina `missing-return`: limit 0,35 s hostitelského času na volání. Při
  opakovaném zmrazení kontejneru na 0,5 s selhalo 48 z 48 případů, s limitem podle
  počtu instrukcí 0 z 48. Že stejné zdržení nastalo i tehdy na Windows, je
  velmi pravděpodobné, zpětně to ale doložit nejde.
- **Tick je 1 ms, ne 1/1024 s.** Oba obrazy zapisují do SysTick LOAD hodnotu
  `0x7CFF` (31 999) a CTRL 7 (E2489 `0x1004B2B0`, E2490 `0x1004C740`). Veřejné SDK
  2.0.2 má `configCPU_CLOCK_HZ` 32 MHz a `configTICK_RATE_HZ` 1000. Statický důkaz,
  hodiny 32 MHz jsou převzaté z SDK. Měření ze zařízení to zatím nerozhodla:
  LongPress přišel 716–722 ms po InitialPress (model dává 700 ms, při 1/1024 s
  684 ms) a dávka 500 ticků má 25. percentil 488 ms (to sedí na 1/1024 s). Oba časy
  jsou z příjmu na serveru. Rozdíl je otevřený a patří do kroku 6.
- 8 800 nových náhodných vstupů (2 204 E2489, 6 596 E2490) mimo dřívější sady:
  rychlý model a původní firmware se shodly ve všech. Ověřuje to model proti
  vybraným funkcím firmwaru, ne proti zařízení.
- Šest minut trvalé zátěže: kolo 600 případů se zpomalilo z 22 s na zhruba 31 s
  (asi o čtvrtinu nižší výkon). Nejspíš zahříváním, teplotu jsme neměřili.

## Jak využít MacBook

| Část | Použití |
| --- | --- |
| CPU | Hlavní motor. 1 / 2 / 4 / 6 / 8 souběžných kontejnerů: 20,1 / 11,2 / 7,3 / 6,0 / 6,0 s na stejné práci, výsledky stejné. Výchozí hodnota 6. |
| Paměť 16 GB | Úzké místo jsou scénáře s HA a Thread. Nejvýš 2 najednou, kampaně firmwaru zvlášť. |
| Neural Engine | Emulaci nezrychlí: provádí jen operace neuronových sítí přes Core ML, s přesností INT8/FP16. Instrukce Cortex-M jsou celočíselné a plné větvení. |
| GPU | Totéž, každý případ se větví jinak. |
| Neural Engine nebo GPU nepřímo | Rozbor zpomaleného videa v kroku 6 přes systémové Vision. O použité jednotce rozhoduje macOS. |

## Kroky

Každý krok končí důkazem. Bez něj se nepokračuje.

1. **Oprava času. Hotovo 29. 12. 2026.** Výchozí tick je 1/1000 s, 1/1024 zůstává ve
   variantách. Testy a protokolové běhy prošly, žádný nález se nezměnil. Uložené
   nálezy v korpusu si nechávají svůj původní tick a na 1 ms vycházejí stejně.
2. **Mac jako hlavní sandbox.** Paralelní kampaně přímo ve `firmware_sweep`,
   dokumentace příkazů, velká kampaň na nových seedech včetně drobných časových
   posunů. *Hotovo:* každý rozdíl je buď vysvětlený, nebo má zmenšený reproduktor.
3. **Start čipu. Hotovo 29. 12. 2026 (emulace, ne měření na zařízení).** Oba obrazy
   projdou resetem, `main` a spustí plánovač FreeRTOS. Rozběhnou se úlohy Matter
   (`CHIP`), `THREAD`, `BLE Task`, `APP` a další, u E2490 i `rotaryServerTask`.
   Pět sekund virtuálního času bez chyby firmwaru a bez restartu. Dva běhy
   téhož obrazu končí bitově stejným stavem, projde všech šest revizí čipu.
   - Rádiový procesor nahrazovat nebylo nutné: obraz obsahuje i jeho původní
     firmware (`0x1001F800`, v obou obrazech stejný). Běží jako druhé jádro a na
     příkazy odpovídá sám. Analogová část rádia je domněnka (ideální).
   - Secure Element je popsané rozhraní. Příkaz `0x03010400` je SHA-256: data nesou
     standardní počáteční stav a výplň. Význam jednoho příkazu neznáme.
   - Zařízení bez dokončené značky aktualizace (`0x101FA000`) se po 200 ms samo
     restartuje do zavaděče. Emulace proto začíná s hodnotou `0x58`, kterou si
     firmware po dokončení zapisuje sám.
   - *Neověřeno:* skutečné časování instrukcí
     a rádia. Přes sto dalších registrů se čte jako nula. Úplný seznam domněnek je
     v `STATUS.md` laboratoře. Renode nebyl potřeba.
4. **Živý firmware.** Původní FreeRTOS, časovače, přerušení a GPIO místo volání
   jednotlivých funkcí. *Hotovo:* shoda se všemi případy dnešního harnessu.
   Rozdíly ukážou, kde dnešní konvence (pořadí při stejném ticku, ideální sken)
   neplatí. Pak spánek a probuzení, hlavně první zub po nečinnosti.
   *Stav 29. 12. 2026: běží, úplná shoda jen u E2489.* Emulace původního firmwaru, ne měření.
   - Cesta pin → přerušení → ovladač → úlohy → požadavek na událost Switch běží v obou
     obrazech. Počet spárovaných sítí, skupiny a vybranou skupinu nastavuje hostitel.
   - Shoda s harnessem:

     | Obraz | Hlavní jádro bdí | Hlavní jádro spí |
     | --- | --- | --- |
     | E2489 | 47 ze 47 | 39 ze 47 |
     | E2490 | 48 z 53 | 46 z 53 |

     E2489 se porovnává se stisky zarovnanými na vzorkovací mřížku. Rozdíly E2490 při bdění:
     `C-concurrent-False`, `C-open` a `C-switch-at-deadline-False` závisí na okamžiku, kdy se
     projeví změna skupiny (první dva se při jiném předstihu shodly), `B-same-work-first`
     a `B-after` na vynuceném pořadí při stejném ticku. Rozdíly navíc při spánku
     přisuzujeme posunu vzorkování. Každý případ zvlášť jsme nedokazovali.
   - Konvence harnessu, které v živém firmwaru neplatí: pevná mřížka 20 ms (se spánkem
     vychází 20,2–20,85 ms), volitelné pořadí při stejném ticku, okamžitá změna skupiny.
   - **Ztracený zub na konci okna 500 ms.** Druhý zub, jehož poslední hrana přijde v úzkém
     pásmu kolem konce okna, firmware nezapočítá: `MultiPressComplete` hlásí 1 místo 2. Bdělé
     jádro 504,5–504,9 a 506,0–506,6 ms, spící 505,5–506,4 a 507,6–508,0 ms. Přesná
     pásma závisí na nekalibrovaném časování instrukcí.
   - **První zub po nečinnosti.** V lehkém spánku se započítal (klid 2,5, 8,6 a 30 s). Po vypnutí
     jádra záleží na době probuzení, kterou neznáme. Pět cyklů kvadratury dá bez vypnutí
     10 zubů, jen při 2 ms na hranu 8:

     | Probuzení | 2 ms/hrana | 4 ms | 6 ms | 10 ms | 20 ms |
     | --- | --- | --- | --- | --- | --- |
     | 0 a 1 ms | 8 | 10 | 10 | 10 | 10 |
     | 3 ms | 8 | 8 | 10 | 10 | 10 |
     | 8 ms | 6 | 8 | 8 | 8 | 10 |

     Tlačítko E2489 (stisk 60 ms) prošlo při všech čtyřech dobách, jen se zpozdilo.
   - **Přeskočená poloha snímače (30. 12. 2026).** Projde-li kolečko jednou polohou za 1 ms nebo
     rychleji, firmware ji nezachytí a ztratí přesně 2 zuby (ze 4 započítá 2). Od 1,5 ms započítá
     všechny. Platí pro oba směry i obě klidové polohy, 24 běhů. Skutečné kolečko při pomalém
     otáčení doprava ztratilo 11 ze 126 zubů, doleva 0 ze 108. Že za to může rychlejší přeskok
     západky v jednom směru, je domněnka: časování skutečného snímače neznáme. Hranice
     mezi 1 a 1,5 ms je zkoušená jen v jednom okamžiku vůči vzorkování (1 ms).
   - **Porovnání se skutečným kolečkem (30. 12. 2026).** Laboratoř přehrála 19 sledů počtů ze 73
     skutečných gest. Pořadí hlášení a počty sedí v 18, devatenáctý záznam začal až uprostřed
     gesta. Medián kroku je v obou 500 ms. Počty byly vstupem, o ztrátě zubů to tedy nic neříká.
     Sedí i přepnutí skupiny těsně po otáčení: ukončení přijde na nové skupině.
     *Nesedí:* po `InitialPress` přijde další hlášení na skutečném kolečku asi za 60 až 70 ms,
     v laboratoři za 1 ms. Nejspíš chybí práce Matter a rádia, ověřené to není.
   - *Neověřeno:* skutečná doba probuzení, práh hlubokého spánku (1 ms) a zachování registrů
     jsou domněnky. Časovač `sceneTmr` (2 ms, podle nás blikání při párování) jsme
     museli zastavit, jinak se jádro nevypne. Spárované zařízení ho nejspíš nepoužívá.
5. **Živé zařízení v HA.** Požadavky emulovaného firmwaru řídí virtuální Matter
   zařízení v reálném čase, dnes se přehrává předpočítaný plán. *Hotovo:* otočení na
   virtuálním pinu změní světlo v izolovaném HA přes Thread.
6. **Měření skutečných zařízení.** Pouze čtení událostí, virtuální cíl.
   - Bez nákupu: záznam událostí a video 240 sn./s. Série 1, 2, 17, 18, 19 a 36
     zubů, oba směry, pomalu a rychle, stisky kolem 700 ms, první krok po 1 a 10
     minutách.
   - Volitelně: logický analyzátor na signálech A/B (vyžaduje otevřít zařízení),
     sniffer nRF52840 pro Thread.
   - *Hotovo:* rozdělení zákmitů, rychlosti zubů a zpoždění s nejistotou.
7. **Kalibrace a zkouška naslepo.** Část měření se odloží předem. Naměřené vstupy
   se pustí do emulace a porovnají s odloženými výsledky. *Návrh hranice:* pořadí,
   typ, endpoint a počet shodné u všech gest, kde není doložená ztráta v síti.
   Čas do 20 ms (jeden sken) po odečtení naměřeného zpoždění sítě.

P1 Run A (zastavení skutečné žaluzie) neproběhla. Vlastník ji pro stabilní 0.7.0 dne 2. 1. 2027 prominul, zůstává otevřená.

## Hranice

- Obrazy firmwaru, SDK a surové logy nepatří do repozitáře. Licenci SDK je nutné
  před převzetím jakéhokoli kódu ověřit. Zatím slouží jen ke čtení.
- `heldout-lab`, zmrazené modely a zapečetěné sady se nemění.

Zdroje: [FreeRTOSConfig.h](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/2.0.2/Components/Qorvo/OS/gpFreeRTOS/config/FreeRTOSConfig.h)
· [start čipu](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/2.0.2/Components/Qorvo/HAL_PLATFORM/halCortexM4/xp4002/src/default_handlers.c)
· [spánek](https://gitlab.com/qorvo_sdk/public/devkits/qpg6200-iot-sdk/-/blob/2.0.2/Components/Qorvo/HAL_PLATFORM/halCortexM4/src/hal_SleepFreeRTOS.c)
· [časový limit v Unicornu](https://github.com/unicorn-engine/unicorn/blob/2.1.4/uc.c)
· [Renode 1.17.1](https://github.com/renode/renode/releases/tag/v1.17.1)
· [Neural Engine, přesnost a přístup](https://arxiv.org/pdf/2502.05317)
· [sniffer nRF52840](https://docs.nordicsemi.com/bundle/ug_sniffer_802154/page/UG/sniffer_802154/intro_802154.html)
