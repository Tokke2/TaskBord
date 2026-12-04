<p align="center">
  <img src="docs/img/banner.png" alt="Ledgebord — uppgiftslistan som ligger på skrivbordet" width="100%">
</p>

# Ledgebord

**Ledgebord är en liten uppgiftslista som ligger på skrivbordet.** Skriv en uppgift, tryck Enter — klart. Appen
påminner dig, tar emot uppgifter från mail och sparar allt i en mapp på din egen dator. Gratis, utan konto och utan moln.

*English: a lightweight desktop to-do widget for Windows (Python + PySide6), with reminders, mail import, calendar view and payment plans.*

---

## 🚀 Kom igång (Windows)

1. **Ladda ner:** klicka på den gröna knappen **Code → Download ZIP** här på GitHub och packa upp mappen var du vill.
2. **Första gången:** dubbelklicka på **`FORSTA_START.bat`**. Saknas Python på datorn **frågar** den om du vill
   att senaste Python installeras (J/N); finns Python frågar den aldrig. Sedan installeras tilläggen och Ledgebord startar.
   Det tar någon minut.
3. **Nästa gång:** dubbelklicka på **`STARTA_DOLT.vbs`** (inget terminalfönster alls) eller `STARTA_HAR.bat` — eller
   bocka i *Starta med datorn* i tray-menyn så startar appen själv. Ledgebord startar alltid minimerad i systemfältet.

> Har du redan Python används den som den är — **Python uppdateras inte**. Tilläggen uppdateras en gång i veckan.
> macOS och Linux: kör `./starta.sh` (se [manualen](docs/MANUAL.md#-windows--macos--linux)).

## ✨ Det här kan den

| | |
|---|---|
| ➕ **Snabbt** | Skriv och tryck Enter. Skriv `Skicka offert start måndag` så fattar den startdatumet. Ctrl+Alt+N från var som helst. |
| 🏷 **Ordning** | Prioritet, taggar med färger, förfallodatum, delmoment, återkommande uppgifter, sök, arkiv som sparas för alltid. |
| 🔔 **Påminnelser** | Påminner tills uppgiften är klar. Siffra på tray-ikonen visar hur många som väntar. |
| 📆 **Kalender** | Månadsvy som visar vilka dagar som är tunga, med röda dagar. Skicka uppgifter till Google Calendar eller `.ics` — ändrar du datum flyttas händelsen med automatiskt. |
| 📝 **Anteckningsflik** | Egen flik för fria anteckningar: skapa, redigera, fäst och sök. Sparas automatiskt och ingår i backup. |
| 📧 **Mail** | Högerklicka ett mail i Thunderbird → uppgift. Datum i mailet blir påminnelser. |
| 💸 **Delbetalning** | Dela en faktura i flera betalningar — varje del blir en uppgift med datum och belopp. |
| 📋 **Jobbmallar** | Ett klick skapar alla uppgifter för ett jobb (t.ex. Limojobb) med datum från jobbdagen — och kan skicka dem automatiskt till Google Calendar. |
| 💰 **Belopp** | Belopp på uppgifter med summor per månad och tagg ("att fakturera"). |
| 📝 **Anteckningar** | Längre text per uppgift. Telefonnummer och adresser blir klickbara (ring, SMS, Google Maps). |
| 🖥 **Skrivbordet** | Ligger bakom dina fönster, eller överst om du vill. Gömmer sig i skärmkanten och lämnar en liten flik (antal aktiva/försenade) – håll musen på den så glider fönstret fram. Följer Windows ljusa/mörka tema. |
| 🔄 **Uppdatering** | Hittar nya versioner själv och uppdaterar tyst. Dina uppgifter och inställningar rörs aldrig. |
| 💾 **Säkert** | Automatiska backuper, felloggar och självläkning. Bara en instans åt gången — startar du igen öppnas den som kör. |
| 🗣 **Naturliga datum** | Skriv `fre 14`, `om 3 dagar` eller `nästa mån` — överallt där ett datum skrivs. |
| 🌙 **Tysta timmar** | Inga påminnelser på natten eller helgen, valbart ljud (Pling, Klocka, Mjukt). |
| 👋 **Välkomstguide** | Vid första start: kort guide + exempeluppgift och en förklarande tom vy. Finns alltid under högerklick. |
| 🎨 **Teman & tillgänglighet** | Färgteman, glasstyrka, hög kontrast, text upp till 200 %, tydliga fokusringar och namn för skärmläsare. |

Alla detaljer, steg för steg: **[docs/MANUAL.md](docs/MANUAL.md)**.

## ❓ Vanliga frågor

**Var sparas mina uppgifter?** I appmappen: `js\` (uppgifter och bilagor), `data\` och `loggar\`. Ingenting skrivs utanför
mappen — utom genvägen för *Starta med datorn* i Windows Startup-mapp, om du slår på den.

**Hur uppdaterar jag?** Det sker av sig självt två gånger per dygn. Vill du kolla direkt: tray-ikonen → **Sök ny version**.

**Hur tar jag bort appen?** Stäng den (tray → Avsluta), slå av *Starta med datorn* och radera mappen. Vill du spara
uppgifterna, kopiera `js\` först.

**Appen syns inte.** Klicka på tray-ikonen (vid klockan), eller starta appen igen — då öppnas fönstret.

**Något gick fel.** Tray-menyn → **🧯 Öppna felloggen**, eller **🩺 Skapa felrapport…**.

## 📚 Mer

- [Manual](docs/MANUAL.md) — alla funktioner, genvägar och inställningar
- [Thunderbird-tillägget](THUNDERBIRD.md) — skicka mail till Ledgebord
- [Google Calendar](GOOGLE_CALENDAR.md) — koppla kalendern
- [Redigerbara logotyper i SVG för tryck](icon/svg/) · [Ikoner](docs/MANUAL.md#-namn-och-ikon) · [Kodstruktur](docs/MANUAL.md#-kodstruktur-för-den-som-ändrar-koden)

## 💖 Stöd projektet

Ledgebord är gratis och utan reklam. Donationer är helt frivilliga och görs i appen: högerklicka på fönstret
(eller tray-ikonen) → **💖 Stöd Ledgebord…** (under hjälpen) → välj belopp och skanna Swish-QR-koden eller klicka på knappen för
PayPal eller Ko-fi. Mottagarna är inbyggda och låsta.

## Uppdateringar och felsökning

Appuppdateraren hämtar bara verifierade versioner från `arena/5502c203-taskbord`, aldrig från `main` eller senaste GitHub-release. Git-arbetskopior uppdateras med Git, inte genom att appen skriver över filer.

Varje push till branchen publicerar automatiskt en GitHub-release märkt **Latest**, låst till samma commit. Releasen innehåller ett ZIP-paket med alla versionshanterade filer och en SHA-256-kontrollsumma. När den nya releasen har verifierats tas äldre automatiska standardreleaser bort från releasesidan utan att deras Git-taggar raderas. Manuella releaser och egna bilagor lämnas orörda. Ett dagligt jobb återställer saknade eller skadade releasefiler; det ändrar inte din lokala installation. Det ger även äldre installationer, som fortfarande läser **Latest**, en väg till den nya uppdateraren. Appen jämför programfilerna, inte release- eller versionsnumret.

Dagens driftlogg ligger i `loggar/todo_app.log`. Äldre driftloggar sparas i daterade zipfiler i `loggar/arkiv/` och tas bort när datumet är sju dagar gammalt. `loggar/fel.log` samlar varningar och fel för felsökning; gamla varningar arkiveras och öppna fel ligger kvar tills de åtgärdats. Fel med verifierbar återhämtning, exempelvis en lyckad ny import av samma inkorgsfil, arkiveras automatiskt.

## 📄 Licens

**MIT** — se [`LICENSE`](LICENSE). Du får använda, kopiera, ändra och dela Ledgebord **både privat och kommersiellt**
(till exempel i ditt företag), utan avgift. Enda villkoret: behåll copyright- och licenstexten i kopior av programmet.
Programmet levereras utan garanti.

---

<sub>Copyright © Rickard Längkvist, 2025–2026. Licens: MIT (se [`LICENSE`](LICENSE)).</sub>
