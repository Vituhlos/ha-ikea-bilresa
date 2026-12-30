# Zadání pro Codex: nezávislá kontrola Virtual Lab

Stav 29. 12. 2026, větev `stabilize/0.7.0-final`, HEAD `2adbccd`, **vše necommitnuté**.
Pracuj ve stejné složce, **jen čti**: nic neměň, necommituj, nepushuj. Současně tu může psát
Claude Code. Zkušební změny dělej ve vlastní kopii.

## Co přečíst

1. `PROJECT_STATUS.md`, sekce „2026-12-29“ včetně „Audit and fixes“
2. `docs/VIRTUAL_LAB_FIDELITY.cs.md` (plán, hotové jsou kroky 1 a 3)
3. `tests/lab/agentlab/ARM.md`, poslední sekce
4. Mimo repozitář: `~/dev/BILRESA-RESEARCH/heldout-lab-mac/STATUS.md` a `tools_ro/soc.py`

Obrazy firmwaru, SDK a soubory `cal_nvm.bin` a `regnames.json` jsou soukromé. Do repozitáře ani do
odpovědi je nekopíruj. `heldout-lab` a zmrazené modely neměň.

## Co ověřit

1. **Tick 1 ms.** Plyne z `SysTick LOAD = 0x7CFF` a 32 MHz opravdu 1 ms? Měření v terénu
   si odporují (LongPress 716–722 ms, 500 ticků = 488 ms). Neplyne z nich něco jiného?
2. **Změna výchozího ticku.** Nezůstalo někde 1/1024 omylem? Je správně, že přehrávání starý
   záznam odmítne?
3. **Start čipu** (`sh soc.sh --ms 1500` v laboratoři, zhruba 10 s). Vyjdou stejné otisky stavu:
   E2489 `d6cde1a3e5cf7f24`, E2490 `0fe916c1fd4ba5bd`? (Změřeno po kroku 4, starší otisky už neplatí.)
4. **Zdroje registrů.** Porovnej `devices()` a `se_run()` v `soc.py` s veřejným SDK 2.0.2. Je
   některá věc vydávaná za fakt ve skutečnosti domněnka?
5. **Citlivost.** Změň domněnky (10 µs rádia, počet 19520, PORD, kalibraci, piny) a sleduj, jestli
   se změní průchod startem. Tohle jsme systematicky nedělali.
6. **Druhé jádro.** Je kód na `0x1001F800` skutečně firmware rádiového jádra a je střídání
   jader po 10 µs dost jemné?
7. **Obnovené testy** v `test_binding.py`, `test_coordinator.py`, `test_engine.py` a kontroly
   v `tools/lab_mutate.py`.

## Známé a neopravené

- Uložené výsledky fuzz testů nesedí už na `2adbccd` (běžné: seed 18; s poruchami: 151, 162, 166).
- `fuzz --v2 --metamorphic` bez `--effects` spadne na `KeyError('cover_tilt')`.
- Ruff a mypy na tomto Macu neběžely.
- Neemuluje se zavaděč ani analogové rádio. Hrany pinů a spánek ano, ale doba probuzení z hlubokého
  spánku, jeho práh a zachování registrů jsou domněnky.
- P1 Run A (skutečná žaluzie) je otevřený. Emulace ho nenahrazuje.

## Jak odpovědět

Ke každému nálezu: závažnost, `soubor:řádek`, důkaz nebo příkaz a co z toho plyne. Odděl
ověřené od domněnek. Napiš i to, co jsi nekontroloval.
