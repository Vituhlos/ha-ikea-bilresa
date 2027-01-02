# Benchmark otáčení

[Popis benchmarku, příkazy a matice pokrytí](ROTATION_BENCHMARK.md)

Benchmark porovnává přechody rc.8 o délce 0,4 s a 1 s, model komunitní
YAML automatizace a tři kandidátní strategie podle velikosti dávky a kadence.
Ve stejném scénáři mají všechny varianty totožné kroky, počáteční jas,
profil světel a nulovou akceleraci. JSON odděluje požadovaný, simulovaný
fyzický a hlášený jas. Parametry odezvy světel jsou předpoklady modelu.

Řízení podle kadence v některých případech zrychlilo ustálení, ale při prudké
sekvenci zvýšilo odchylku od požadovaného jasu. Výchozí chování integrace se
nemění. Hodnocení skutečného světla a úkol P1 Run A se řídí pravidly Gate D.
