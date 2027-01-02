# Ovládací propojení

[README](../../README.cs.md) · [Všichni průvodci](../README.md) · [English](../en/bindings.md) · **Čeština**

Ovládací propojení přiměje jeden kanál kolečka, nebo jedno tlačítko
dvoutlačítka, působit na zvolenou entitu. [Panel](panel.md) a nativní průvodce
níže zapisují stejná propojení.

## GUI ovládací propojení (ovládání bez YAML)

Nechcete psát automatizace? V [panelu](panel.md), nebo u položky **IKEA
BILRESA** (Nastavení → Zařízení a služby) přes **＋ Přidat → Ovládací propojení**,
vyberte:

- výchozí profil (světlo, média, kryt, klimatizace, scény nebo vlastní), případně
  zkopírujte existující propojení jako výchozí nastavení,
- **Kolečko** a **Kanál**,
- **cílovou entitu**, kterou otáčení ovládá (ve světelných režimech i více světel,
  viz [Více světel na jednom kanálu](#více-světel-na-jednom-kanálu)). Nechte ji
  prázdnou, pokud chcete z kanálu jen tlačítko: otáčení pak nic nedělá a aspoň
  jeden stisk musí mít vlastní cíl, scény nebo akce,
- **Změnu jasu na jedno cvaknutí** (%), **Minimální jas** (%, `0` = otočením dolů lze
  světlo vypnout) a **Přechod** (s),
- **akci jednoduchého stisku** (přepnout / zapnout / vypnout / nic) a volitelný
  **cíl tlačítka** — takže stisk může ovládat *jinou* entitu než stmívané světlo
  (např. stmíváš žárovku, ale přepínáš její Shelly ve vypínači). Cílem stisku,
  dvojitého či trojitého stisku nebo podržení může být i **scéna** nebo
  **skript** (viz [Scény a skripty](#scény-a-skripty-jako-cíle) níže) a každé z
  těchto gest má vlastní **akci** na svém cíli: přepnout, zapnout nebo vypnout,
- **odezvu tlačítka**: okamžitě při prvním stisku, rychle po krátkém uvolnění,
  nebo přesné rozpoznání jednoho, dvou či tří stisků,
- volitelný seřazený seznam **scén**, které jednoduché stisky postupně aktivují
  (má přednost před běžnou akcí jednoduchého stisku),
- **akci při podržení**: přepnout entitu, plynule měnit cíl otáčení, nebo nic.
  Rampování začne nahoru a po každém dokončeném podržení obrátí směr, protože
  událost dlouhého stisku BILRESY sama žádný směr nenese. Je-li světlo už na
  konci, ke kterému by se mělo měnit, podržení ho mění opačným směrem.

Pro nejnižší latenci přímého ovládání zvolte **Okamžitě při stisku**. Protože při
prvním eventu ještě nelze poznat, zda vznikne dvojitý stisk nebo podržení, lze tento
režim uložit jen tehdy, když jsou tyto samostatné akce vypnuté. **Rychle po
uvolnění** reaguje po prvním krátkém uvolnění a zůstává bezpečné pro běžné
podržení; rozpoznání více stisků čeká na dokončovací událost BILRESY. Existující
propojení bez uložené volby zachovají dosavadní čekání, dokud režim výslovně
nezměníte. Vypnutý kanál nespustí propojení v žádném z těchto režimů.
Veřejné event entity a spouštěče přesně rozlišují jeden, dva a
tři stisky ve všech režimech.

Integrace pak to světlo stmívá v reálném čase. Přidejte si klidně víc propojení —
jedno na kanál kolečka — takže to škáluje na libovolný počet koleček bez YAML.
Když cíl chybí nebo je `unknown` či `unavailable`, propojení neposílá žádný
příkaz (scénu nebo skript ve stavu `unknown`, například dosud nespuštěnou scénu,
ale spustí); rampování se bezpečně zastaví a další akce po návratu vyjde ze skutečného
stavu entity. Otočení nahoru z vypnutého světla začne na nastaveném minimu
(nebo prvním použitelném kroku, když je minimum nula). Externí změna v HA
přenastaví výchozí bod dalšího otočení; obrácení směru během přechodu pokračuje
z poslední požadované hodnoty.

Pro hlasitost přehrávače omezuje **Maximální hlasitost** (%) otáčení kolečka na
zvolenou úroveň (0–100 %, výchozí 100 %). Limit platí pro toto propojení; změny
hlasitosti z jiných ovládacích prvků nebo akcí tlačítek neomezuje. Pokud jiný
ovládací prvek zvýší hlasitost nad limit, další otočení kolečka v kterémkoli
směru ji vrátí na limit nebo níže, i při malém zvýšení během probíhajícího
otáčení. Při limitu 0 % nastavují příkazy hlasitosti z kolečka nulovou hlasitost.

### Prolnutí prvního cvaknutí

Jedno cvaknutí, kterým otáčení začíná, se provede hned, aby kolečko reagovalo
okamžitě. Při přímém spárování se žárovkou se prolne i ono. Stejného chování
v propojení dosáhnete volbou **Prolnutí prvního cvaknutí** v části *Další
nastavení otáčení*, například 0,4 s. Platí pro světla. Výchozích 0 s zachovává
okamžitý krok.

### Sytost v režimu barvy

Režim barvy mění odstín a ponechává sytost, kterou světlo má. Po bílém světle je
nízká, takže barvy vypadají bledě. Nastavte **Sytost barvy** na *Pevná* a zvolte
0 až 100 % (100 % je plná duha): každý odstín pak dostane tuto sytost bez ohledu
na to, čím světlo svítilo předtím. Jas se nemění. Podržení, které plynule mění
barvu, používá stejné nastavení, na kolečku i na dvojitém tlačítku.

### Adaptive Lighting a jiné automatické řízení

Zvolíte-li přepínač v poli **Přepínač vypnutý při otáčení**, propojení ho vypne
dřív, než kolečko změní cíl, a to i při rampě během podržení. S přepínačem
[Adaptive Lighting](https://github.com/basnijholt/adaptive-lighting) vám
nastavená hodnota zůstane. K automatickému řízení se vrátíte zapnutím
přepínače, například stiskem s akcí *Zapnout* a tímto přepínačem jako cílem.
Posun žaluzie podržením tlačítka se přepínače netýká.

Hodnota se pošle, až když přepínač hlásí `off`. Pokud po vypnutí stále hlásí
`on`, `unknown` nebo `unavailable`, hodnota se přeskočí a nic se neopakuje, takže
integrace, která svůj přepínač aktualizuje se zpožděním, vás může stát jeden
krok; otočte kolečkem znovu. Přepínač, který neexistuje, se bere, jako by nebyl
zvolen.

### Náklon lamel

Kolečko v režimu otáčení **Náklon lamel** naklápí lamely žaluzií, které umějí
nastavit polohu náklonu. Stiskem lze také *Otevřít lamely*, *Zavřít lamely*
nebo *Zastavit lamely*. Podržení středového tlačítka lamely naklání a po
puštění je zastaví, pokud žaluzie umí náklon zastavit. Co u konkrétní žaluzie znamená otevřeno, určuje její
integrace; kolečko jen posouvá polohu náklonu nahoru a dolů.

## Více světel na jednom kanálu

Propojení jasu, teploty bílé nebo barvy může ovládat několik světel najednou:
vyberte je všechna jako **cílovou entitu**. Propojení drží **jednu** úroveň a
stejnou hodnotu posílá všem světlům jedním voláním, takže se světla nerozejdou
a pomalá žárovka ostatní nestáhne zpět. Ostatní režimy (přehrávač, kryt,
klimatizace, ventilátor, číslo) mají jediný cíl a formulář nabízí výběr více
entit jen ve světelných režimech. Existující skupinu Home Assistantu nebo
Zigbee2MQTT lze dál použít jako jediný cíl.

- Světla se čtou zpět jen tehdy, když propojení nic nesleduje: při prvním
  otočení, po pauze delší než 30 sekund nebo po změně provedené jinde. Pak
  platí za zapnutá, je-li zapnuté kterékoli, s průměrnou úrovní rozsvícených,
  jako ve světelné skupině Home Assistantu. V barevném režimu je výchozí odstín
  kruhový průměr rozsvícených světel a sytost jejich průměr; všechna světla pak
  dostanou stejný odstín i sytost.
- Žárovka, která potvrdí pozdě, uprostřed přechodu, se bere jako dobíhající a
  úroveň nikdy neresetuje. Světlo, které se ustálí jinde, než kam ho propojení
  poslalo, je vnější změna a další otočení světla přečte znovu. Stejně tak
  vypnutí všech světel a každý stisk, který některé z nich ovládá.
- Otočení nahoru i dolů posílá hodnotu **každému dostupnému světlu, i vypnutému**,
  které tím zapne, jako to dělá světelná skupina. Vypnuté světlo se k ostatním
  přidá i tehdy, když úroveň stojí na maximu.
- V režimu teploty bílé zůstává hodnota v rozsahu, který podporují **všechna**
  dostupná světla, zapnutá i vypnutá. Když se rozsahy nepřekrývají, nic se
  neposílá a živá aktivita to řekne.
- Nedostupné světlo se z příkazů vynechá a další příkaz ho srovná, i když bylo
  nedostupné už při startu propojení.
- **Nově u více světel:** bez samostatného cíle krátkého stisku stisk přepne
  všechna světla společně: vypne je, je-li některé zapnuté, jinak je zapne.
  Samostatný cíl krátkého stisku má přednost a propojení s jedním cílem stiskne
  tento cíl přesně jako dřív. Dokud světla nenahlásí
  výsledek, bere otočení hned po takovém stisku světla jako vypnutá.

- Stisk, který ovládá otáčený cíl, aktivace scény i spuštění akcí zruší
  otočení, které ještě čeká na odeslání, takže později nepřepíše novou akci.
  Platí to pro propojení s jedním cílem i s více světly. Zruší také otočení,
  které ještě čeká u jiného propojení ovládajícího stejné světlo.
- Když jsou všechna světla vypnutá, otočení nahoru u jasu je zapne a otočení
  dolů nedělá nic; barva a teplota bílé potřebují rozsvícená světla, stejně jako
  u jediného světla.

## Akce podle druhu cíle

Co gesto umí, závisí na cíli, který zvolíte: seznam akcí v panelu ukáže jen to,
co daný druh cíle dokáže provést. Přepnout, zapnout a vypnout existuje pro vše
přepínatelné (světlo, vypínač, ventilátor, zvlhčovač, dálkové ovládání,
klimatizaci, input boolean); ostatní:

| Cíl | Akce |
|---|---|
| **přehrávač** | přehrát / pozastavit, přehrát, pozastavit, zastavit, další skladba, předchozí skladba, hlasitěji, tišeji, ztlumit / zrušit ztlumení, a přepnout, zapnout, vypnout |
| **roleta, vrata (cover)** | přepnout, otevřít, zavřít, zastavit |
| **zámek** | zamknout |
| **vysavač** | spustit, pozastavit, zastavit, vrátit do stanice, najít |
| **ventilátor** | zrychlit, zpomalit, a přepnout, zapnout, vypnout |
| **tlačítko, input button** | stisknout tlačítko |
| **automatizace** | spustit automatizaci |
| **input select, select** | další, předchozí, první, poslední možnost |
| **input number** | zvýšit, snížit (o krok čísla) |
| **ventil** | zavřít, zastavit |
| **siréna** | vypnout |
| skript, scéna | viz níže |

Ztlumit / zrušit ztlumení požádá přehrávač o opak toho, co v okamžiku stisku
hlásí; přehrávač, který neřekne, zda je ztlumený (třeba vypnutý), se přeskočí.
Nedostupný cíl se přeskočí a živá aktivita řekne proč.

**Co je záměrně vynecháno:** odemknutí zámku, jeho otevření nebo přepnutí;
zapnutí sirény; otevření ventilu; vypnutí alarmu. Jeden náhodný stisk na ovladači,
který si může vzít kdokoli, nesmí otevřít dveře, spustit sirénu, pustit vodu ani
vypnout alarm; použijte skript nebo automatizaci, kde si určíte jak. U garážových
vrat a brány panel vedle *Otevřít* a *Přepnout* upozorní, že se po stisku otevřou,
i když se nikdo nedívá.

Pokud zařízení některou akci nepodporuje (třeba přehrávač nemá *další skladbu*),
Home Assistant zapíše chybu do protokolu; živá aktivita přesto řekne, že akce byla
přijata, protože volání se posílá bez čekání na zařízení. Propojení uložené před
touto změnou funguje beze změny.

## Zapnutí světla s nastavenými hodnotami

Světlo se běžně zapne tak, jak svítilo naposledy. V sekci **Když stisk zapne
světlo** můžete zvolit, co dostane místo toho: **jas**, **teplotu bílé** nebo
**barvu** (odstín a sytost) a **prolnutí**. Každá hodnota je volitelná; co
nenastavíte, to se neposílá.

- Platí pro každý stisk propojení (jednoduchý, dvojitý, trojitý, podržení), který
  světlo přepíná nebo zapíná. *Přepnout* rozsvícené světlo normálně vypne.
  *Zapnout* nastaví hodnoty i světlu, které už svítí.
- Otáčení kolečka ani plynulá změna při podržení tyto hodnoty nemění, takže po
  večeru s tlumenou fialovou dá další zapnutí zase zvolenou bílou.
- Světlo dostane jen to, co umí: žárovka pouze s jasem dostane jas a teplota bílé
  se drží v rozsahu daného světla.
- Hodnoty patří tomuto propojení. Jiný ovladač, aplikace nebo vypínač zapne
  světlo jako dřív, stejně tak gesto s volbou **Spustit akce**.

## Spouštění akcí Home Assistantu

Když nestačí jedna akce na jednom cíli, nastavte gesto (jednoduchý, dvojitý,
trojitý stisk nebo podržení) na **Spustit akce**. Panel pak ukáže stejný editor
akcí, jaký používá automatizace: libovolnou službu s daty, prodlevy, podmínky,
*choose* a další. Nepotřebujete k tomu skript ani automatizaci.

```yaml
- action: light.toggle
  target:
    entity_id: light.example
- delay:
    seconds: 2
- action: light.turn_off
  target:
    entity_id: light.example
```

Co kdy použít:

| Chcete | Použijte |
|---|---|
| přepnout, zapnout či vypnout, nebo jednu z akcí cíle (přehrát / pozastavit, otevřít, ...) | cíl a jeho akci |
| víc věcí, prodlevu, podmínku, službu s daty | **Spustit akce** |
| stejné akce z více tlačítek nebo odjinud | skript spuštěný jako cíl |
| reagovat i na něco jiného, nebo na gesto spolu s dalšími spouštěči | automatizaci na [spouštěčích](events-and-automations.md#spouštěče) |

Akce se dozvědí, které gesto je spustilo, v proměnných `gesture`
(`short_press`, `double_press`, `triple_press` nebo `hold`), `presses`, `channel`,
`endpoint` a `device`, takže je můžete použít v šablonách, třeba `{{ gesture }}`.

**Jak běží.** Akce jednoho gesta běží jedna po druhé: druhý stisk, dokud běží
první, počká (nejvýš pět běhů najednou včetně toho běžícího; další se zahodí s
varováním v protokolu). Kontrolují se při uložení propojení a znovu při prvním
spuštění, takže akce zařízení nebo integrace, která už neexistuje, se v živé
aktivitě ohlásí jako neúspěšná, ne jako nic. Při vypnutí integrace se to, co
ještě běží, zastaví. Akce jsou vaše vlastní automatizace, mohou tedy obsahovat
tokeny nebo adresy: stažená diagnostika je skrývá.

**Editor.** Panel si o editor akcí Home Assistantu řekne při prvním otevření.
Když není dostupný (frontend některých verzí Home Assistantu to nedovolí),
dostanete jednoduchý seznam: akci, její entity a data jako JSON na řádek, a celý
seznam jako JSON pro to, co řádky neukážou, třeba prodlevu nebo podmínku. Jsou to
stejná data, přepnutí mezi nimi nic neztratí.

Spuštění akcí nahrazuje u gesta cíl. Dvojitý nebo trojitý stisk na ně nastavený
vylučuje rychlou a okamžitou odezvu, jako každý dvojitý či trojitý stisk;
podržení na ně nastavené vylučuje okamžitou odezvu, jako každé podržení; krátký
stisk na ně nastavený vylučuje procházení scén.

## Scény a skripty jako cíle

Každé gesto stisku (jednoduchý, dvojitý, trojitý stisk a podržení) provede jednu
akci na jednom cíli. Akce znamená u různých cílů něco jiného:

| Cíl | Přepnout | Zapnout | Vypnout |
|---|---|---|---|
| světlo, vypínač | přepne | zapne | vypne |
| **skript** | spustí ho, nebo zastaví, když běží | **spustí ho** | **zastaví ho** |
| **scéna** | spustí ji | spustí ji | nejde (při ukládání se odmítne) |

Panel pojmenuje volby podle cíle (u skriptu: *Spustit skript*, *Zastavit
skript*, *Přepnout skript*) a když vyberete skript nebo scénu, předvybere
*Spustit*. Propojení uložené před touto volbou nemá akci uloženou a přepíná dál,
jako vždy.

**Spustit skript** spustí skript a předá mu, které gesto ho spustilo, v
proměnných `gesture` (`short_press`, `double_press`, `triple_press` nebo
`hold`), `presses`, `channel`, `endpoint` a `device`, takže jeden skript může
obsloužit víc tlačítek. Přepnutí a zastavení proměnné předat nemohou. Skript,
který už běží, se řídí svým
[režimem](https://www.home-assistant.io/docs/script/#script-modes) (ve výchozím
stavu se druhé spuštění ignoruje s varováním).

```yaml
script:
  bilresa_lights:
    mode: restart
    sequence:
      - action: light.toggle
        target:
          entity_id: >-
            {{ 'light.example_b' if gesture == 'double_press' else 'light.example_a' }}
```

Nahraďte `light.example_a` a `light.example_b` vlastními světly. Vyberte skript
jako cíl krátkého i dvojitého stisku s akcí *Spustit skript*; jedním přepnete
první světlo, druhým druhé. Scéna, která nebyla
nikdy aktivována, hlásí stav `unknown` a přesto se spustí.

U dvoutlačítka stejný průvodce nejdřív vybere Tlačítko 1 nebo Tlačítko 2 a pak
zobrazí jen podporované akce: nezávislý cíl jednoduchého/dvojitého stisku a
podržení/uvolnění. Nejsou tam pole pro otáčení, scény ani trojitý stisk. Podržení
může směr jasu střídat nebo ho držet pevně nahoru/dolů, takže dvě tlačítka mohou
pro jedno světlo vytvořit softwarový pár ve stylu DIRIGERA.

### Co podržení mění a jak rychle

U akce podržení **Při podržení plynule měnit nebo posouvat cíl** (světlo) jsou
tato nastavení volitelná; bez nich se podržení chová jako dřív.

- **Co podržení mění.** Kolečko plynule mění to, co otáčí, pokud nevyberete
  jinak: otáčením lze nastavovat teplotu bílé a podržením stmívat stejné světlo.
  Tlačítko stmívá, pokud nevyberete teplotu bílé nebo barvu.
- **Směr plynulé změny**, na kolečku i na dvojitém tlačítku. *Střídat* (výchozí)
  jde každým podržením opačně, *Vždy nahoru* a *Vždy dolů* jsou pevné. *Obracet
  směr na krajích* také střídá, ale na konci se nezastaví: na maximu se podržení
  otočí dolů, na minimu nahoru, dokud nepustíte. Kraje jsou minimální a maximální
  jas, nebo rozsah teploty bílé daného světla. Při minimu 0 % se otočí na 1 %,
  takže světlo nikdy nevypne. Funguje pro jas a teplotu bílé; jiné podržení střídá.
- Podržení bez uvolnění (ztracená událost) se zastaví po 30 s, u velmi pomalého
  nastavení po době potřebné k přejetí rozsahu, nejdéle po 2 minutách.
- **Prodleva mezi kroky** (0,2 až 2 s, výchozí 0,2) a **cvaknutí na krok**
  (1 až 10, výchozí 1) určují rychlost. Více cvaknutí na krok je rychlejší,
  delší prodleva pomalejší.

### Světlo, které na kolečko nereaguje

Některé stmívače, například část těch přes Zigbee2MQTT, ignorují jas poslaný
s přechodem, i kdyby trval 0 s. Nastavte **Přechod** na 0 a prolnutí prvního
cvaknutí nechte prázdné: propojení pak přechod vůbec neposílá. Světlo použije své
vlastní výchozí prolnutí, pokud nějaké má.

### Žaluzie, rolety a další cover entity

Dvoutlačítko ovládá cover dvěma způsoby, u každého gesta zvlášť:

| Gesto | Příklad |
|---|---|
| Jednoduchý stisk | *Otevřít*, *zavřít*, *zastavit* nebo *přepnout* |
| Dvojitý stisk | *Zastavit* |
| Podržení | **Při podržení plynule měnit nebo posouvat cíl**: cover se hýbe, dokud tlačítko držíte, a po puštění se zastaví |

U podržení vyberte cover jako cíl podržení a směr: *Vždy nahoru* na tlačítku 1 a
*Vždy dolů* na tlačítku 2 tvoří dvojici, *Střídat směr* obslouží obojí jedním
tlačítkem a u plně otevřené nebo zavřené rolety začne opačným směrem. Cover musí
umět zastavit. Kdyby se puštění ztratilo, dostane po dvou minutách povel
k zastavení. Podržení, které do Home Assistantu dorazí pozdě (po výpadku
spojení, reloadu nebo restartu), nepohne ničím; podržte tlačítko znovu.

Na pevnou polohu nastavte gesto na **Spustit akce** a přidejte
akci Home Assistantu pro nastavení polohy coveru. Kolečko mění polohu režimem
otáčení *Poloha krytu* a podržení prostředního tlačítka s plynulou změnou cover
posouvá a po puštění zastaví (cover, který zastavit neumí, se místo toho posouvá
po polohách).

Zapnuté zrychlení vychází z počtu dekódovaných cvaknutí za uplynulý čas, ne z
velikosti jedné Matter dávky. Resetuje se po pauze, změně směru, dokončení gesta
a reconnectu; výchozí hodnota zůstává vypnutá do fyzického doladění. Ochrana po
stisku sleduje hranice gest, takže stará dobíhající dávka nevrátí akci tlačítka,
ale nové úmyslné otočení projde ihned.
