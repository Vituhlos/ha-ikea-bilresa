# Panel BILRESA

[README](../../README.cs.md) · [Všichni průvodci](../README.md) · [English](../en/panel.md) · **Čeština**

Tento průvodce popisuje současný panel. Verze 0.7.0 se liší v drobnostech;
například kanál bez propojení tam místo **Přidat propojení** nabízí
**Upravit propojení**.

Home Assistant ve výchozím nastavení přidá do postranního menu položku **IKEA
BILRESA** (jen pro administrátory). Položku v postranním menu můžete vypnout v
**Nastavení → Zařízení a služby → IKEA BILRESA → Konfigurovat** — panel pak
zůstane dostupný přímo na adrese `/ikea-bilresa` — nebo ji skrýt pro jednotlivé
uživatele jako každý jiný panel. Tady vše vidíte a nastavíte bez YAML.

- **Přehled.** Každé kolečko a dvoutlačítko, které integrace našla, s názvem,
  oblastí a časem poslední aktivity. Pruh upozorní, když je Matter odpojený,
  když se zastavily živé aktualizace nebo když propojení míří na entitu, která už
  neexistuje.
- **Stránka zařízení** má tři záložky. *Kanály* (u dvoutlačítka *Tlačítka*)
  vypíše každý kanál s tím, co dělá které gesto a na čem, a tlačítko **Upravit
  propojení** (dokud žádné nemá, **Přidat propojení**); přepínač u kanálu ho vypne a vypnutý kanál nedělá nic, dokud ho
  znovu nezapnete. *Živý test* ukazuje každé gesto, jak je rozpoznáno, a akci,
  kterou poslalo svému cíli, ale jen dokud je záložka otevřená. Seznam
  posledních gest uvádí u každého výsledek. „Home Assistant akci přijal“ znamená,
  že se akce odeslala, ne že ji zařízení provedlo. Otočení doprava odpovídá ve
  spouštěčích automatizací události „otočeno nahoru“, doleva „otočeno dolů“.
  *Diagnostika* je
  pohled jen pro čtení na dostupnost, spojení s Matterem, použitý zdroj událostí
  a propojení se zařízením; soukromé identifikátory Matteru se neukazují.
  Diagnostika kolečka nabízí také **Záznam otáčení**.
  Spusťte záznam, zopakujte problém, zastavte jej a stáhněte JSON. Sdílený
  záznam po pěti minutách přestane přijímat řádky i po opuštění panelu; nový
  záznam nahradí starý, proto se tlačítko nejdřív zeptá. Zaznamenává aktivitu napříč propojeními, nejen vybrané
  kolečko. Před změnou nastavení jej zastavte; různá nastavení zaznamenejte
  do samostatných souborů. Stažený soubor nahrazuje identifikátory uzlů a entit
  zástupnými hodnotami; před sdílením jej zkontrolujte. Nic se automaticky
  neodesílá. Restart nebo opětovné načtení integrace záznam z paměti odstraní.
  Řádek `command` uvádí požadovaný cíl a přechod. Řádky `service_dispatch` a
  `service_accepted` odkazují na původní požadavek přes `command_seq`. Řádek
  `state` zachycuje stav, který Home Assistant obdržel od entity.
- **Editor** má pro každé gesto jednu část: otáčení (jen kolečko), krátký stisk,
  dvojitý stisk, trojitý stisk (jen kolečko) a podržení. Každá ukazuje akci a
  cíl. Krátký stisk navíc obsahuje **odezvu**: počkat na jednoduchý, dvojitý či
  trojitý stisk, spustit po prvním krátkém uvolnění, nebo spustit už při prvním
  stisku (viz [ovládací propojení](bindings.md#gui-ovládací-propojení-ovládání-bez-yaml)).
  Odezva, která nějaké gesto vylučuje, to řekne v jeho části, místo aby selhalo
  uložení. **Uložit propojení** zkontroluje pole a označí ta, která odmítne;
  **Zahodit** zavře needitovaný editor hned a při neuložených změnách chce druhý
  stisk; **Smazat propojení** žádá potvrzení. Pokud se propojení mezitím změnilo
  jinde, panel to řekne a nepřepíše ho.
- **Ovládáno mimo tento panel.** Pokud kanál kolečka místo propojení řídí
  automatizace nebo skript, zapněte u kanálu tento přepínač. Panel pak kanál
  neukazuje jako nedokončený. Je to jen poznámka: nic se nezjišťuje ani
  nemění a události kanálu fungují jako dřív. Chcete-li přidat propojení,
  přepínač vypněte.
- **Číselník.** Každý kanál kolečka má číselnou entitu (1 až 100), kterou otáčení
  posouvá. Část *Číselník* nastavuje, o kolik ji posune jedno cvaknutí a kolik
  přidá rychlejší otáčení; na propojení to nemá vliv.
- **Jazyk a téma.** Panel mluví jazykem zvoleným v profilu každého uživatele
  (česky, anglicky nebo německy). Téma, kvůli kterému jsou hlavní tlačítka nečitelná,
  může nastavit dvě proměnné; viz [Řešení potíží](troubleshooting.md).

Panel lze použít místo nativního průvodce popsaného v [ovládacích
propojeních](bindings.md#gui-ovládací-propojení-ovládání-bez-yaml) i spolu s ním;
oba zapisují stejná propojení.
