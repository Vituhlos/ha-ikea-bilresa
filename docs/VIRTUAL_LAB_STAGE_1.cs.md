# První etapa BILRESA Virtual Lab

**Cíl.** Porovnat doložené pozorovatelné projevy obou ovladačů z jednoho
záznamu a změřit změnu výkonu stávajícího rychlého Labu.

**Architektura.** Použít stávající `recording.py`, firmware profily,
`arm_bridge.py` a sandbox. Přidat verzovaný výstup s evidencí, časovou
konvencí a explicitním stavem pro chybějící nebo nepodporované pozorování.
Nad skutečným Matter protokolem provést oddělený izolovaný pokus. Analýza,
hranice a kritéria dalších etap jsou v [auditu](VIRTUAL_LAB.md).

- [x] Uložit baseline, výsledek přehrání korpusu a sandboxovou shodu E2489/E2490.
- [x] Přidat testy plánování a porovnání, včetně chybějícího pozorování,
  kolize aliasů a nesprávného času či počtu událostí.
- [x] Vystavit jedním CLI verzovaný plán, modelový výstup a porovnání existujících
  logů. Spuštění originálního firmwaru dál zajišťuje externí orchestrátor.
- [x] Odstranit opakované skenování historie akcí a duplicitní výpočet identity
  v rámci jednoho reportu. Porovnat stejné čtyři seedy, digests a korpus.
- [x] Ověřit oddělený Matter PoC proti reálnému controlleru s testovací identitou.
- [x] Zapsat měření, ověřené hranice a nejlepší následný krok do `PROJECT_STATUS.md`.

## Druhá etapa

Příkaz `python tools/virtual_matter/run.py --out bilresa-e2e.json --resilience`
spouští dva virtuální ovladače, samostatný Matter Server a izolovaný Home
Assistant. Vstupy zpracuje rychlý model firmwaru. Ovladače commissionuje
skutečný Matter Server a běžná integrace objeví oba modely. Bindingy nastavuje
test přes veřejné API panelu. E2489 dvojstiskem zapne demo světlo a E2490
otočením změní jas. Výstup obsahuje události a jejich pořadová čísla, stopu HA
a ověřené stavy entit. [Spuštění a formát reportu](../tools/virtual_matter/README.md)

Scénáře ověřují obnovu po restartu E2490, Matter Serveru a HA, znovunačtení
integrace a změnu bindingu za běhu. Při výpadku Matter Serveru se demo žaluzie
zastavila uprostřed dráhy. P1 Run A zůstává otevřený pro fyzický test. Další
mezery zahrnují baterii, přepínání kanálů na protokolu, opětovné doručení
stejného čísla události, Thread a start originálního firmwaru. [Výsledky, matice
věrnosti a metodika](VIRTUAL_LAB.md#stage-2-results-and-evidence)

## Třetí etapa

Obě izolované cesty příjmu Matter událostí prošly všemi 12 fázemi. Přepnutí
E2490 na kanál 2 souhlasí mezi původními instrukcemi v ARM sandboxu,
rychlým modelem a reálnou cestou přes Matter Server do Home Assistantu.
Volitelná syntetická baterie obou modelů hlásí změnu z 83 % na 63 %.
V OTNS prošel výpadek a návrat rádia virtuálního border routeru pro spící
uzel. Matter klient této zkoušky dál běží v samostatné IP laboratoři.

Oba obrazy v sandboxu provedly doložené vymazání příznaku připravenosti
ke spánku na `0x4100001c` a zastavily se na čtení mailboxu Secure Elementu
na `0x50000058`. P1 Run A zůstává fyzickou zkouškou.
[Výsledky a hranice věrnosti](VIRTUAL_LAB.md#stage-3--firmware-checkpoints-and-protocol-fidelity)

## Čtvrtá etapa

Jednotné CLI spustilo stejný záznam přes Fast Lab, ARM sandbox, Matter.js
a izolovaný HA. Všech 12 párových porovnání událostí se shodlo. Výzkumný
katalog zmenšil reprodukci známého nálezu ze 14 operací na 4.

V obou originálních obrazech ověřený model dvou konfiguračních bitů
mailboxu posunul zastavení z čtení `0x50000058` na čtení masky IRQ
`0x4100115c`. Po obnovení snapshotu se shodovaly registry i místo zastavení.

Simulovaný spící uzel si vyměnil UDP datagramy s IPv6 hostem přes virtuální BR.
Změnil rodiče, při výpadku BR dál komunikoval uvnitř mesh sítě a po návratu
BR obnovil i externí přenos. Přímý přenos Matter přes Thread vyžaduje další
ověření. Oba izolované HA klienty otestoval syntetický replay stejných rámců.
BILRESA duplicity odmítla bez další akce. Fyzický P1 Run A zůstává otevřený.
[Výsledky a hranice věrnosti](VIRTUAL_LAB.md#stage-4--unified-experiments-and-evidence)

## Pátá etapa

Oba originální obrazy s explicitním modelem masky IRQ zastavily na čtení
SCB VTOR v instrukci 21. Tři polohy stisku vůči změně kanálu E2490 se shodly
s ARM sandboxem. Lokální API přijímá verzovaná zadání a čte report podle ID.
Nativní Thread experiment má připnutý simulovaný RCP a OTBR a pořizuje
záznam paketů na hranici mezi Thread a infrastrukturní sítí. Fyzický P1 Run A
zůstává otevřený.
[Výsledky a hranice věrnosti](VIRTUAL_LAB.md#stage-5--native-thread-transport-and-firmware-campaigns)

## Šestá etapa

Oba modely se přihlásily do Matter přes samostatná Thread TUN rozhraní.
Na obou stranách OTBR se shodují stejné IPv6/UDP datagramy. Izolovaný HA
přijal devět událostí z každého zařízení a ovládal dvě demo světla. Thread
síť byla připravená před Matter commissioningem. Ověřený profil předání
aplikaci posunul oba originální obrazy k instrukci 28 a registru CPACR.
Fyzický P1 Run A zůstává otevřený.
[Výsledky a hranice věrnosti](VIRTUAL_LAB.md#stage-6--matter-over-simulated-thread-and-automated-discovery)

## Sedmá etapa

Po obousměrném výpadku virtuální Thread trasy obnovil Matter Server odběr
sám. Nový odběr vznikl 9,44 s po obnovení trasy pro nativního klienta HA a
10,66 s pro pasivní WebSocket. Obě cesty doručily nové události a změnily
stav testovacích entit. Zachycené pakety potvrzují místo přerušení. Historii
událostí ověřuje samostatné čtení mimo výpadek.

Volitelný model CPACR posunul oba originální obrazy k registru PORD
`0x41024024`. Tisíc různých vstupů prošlo vlastnostmi rychlého modelu a
získalo 594 různých pozorovatelných kombinací. Vybraný vzorek přinesl 15
shod s originálním kódem a jedno odmítnutí sandboxu. Při samostatném
opakování se stejný případ shodoval. Stále chybí předání Thread údajů
při onboardingu, věrný stav PORD a fyzický P1 Run A. [Výsledky, limity a
příkazy](VIRTUAL_LAB.md#stage-7--stock-subscription-recovery-and-deeper-firmware-checkpoints)

Při samostatném restartu aplikace si E2489 zachoval Matter fabric i číslo
uzlu. Původní historie Switch událostí se vyprázdnila. E2490 po odebrání
z fabric šel znovu přidat jako nový uzel. Testovací reset Matter fabric
znovu odstranil při zachované konfiguraci Thread. Oba modely vstoupily do
testu bez aktivního datasetu a fixture jim ho nastavila před Matter
commissioningem.
