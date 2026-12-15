# script.eminence.tng.tvdata

Schlankes Kodi-22-Addon (*Eminence TNG TV Data*), das Filme und Serien direkt aus dem PVR-EPG auf **The Movie Database (TMDb)** nachschlägt und im nativen Skin-Videodetaildialog (`DialogVideoInfo.xml`) anzeigt.

## Features
- Kein Hintergrunddienst (`xbmc.service`) und keine zusätzlichen Abhängigkeiten außer `script.module.requests`.
- Automatische Film-/Serien-Suche (`search/multi`) inkl. Bereinigung typischer EPG-Zusätze (`(HD)`, `(Wdh.)`, `(1/2)`).
- Deutsche Handlung, Bewertung & Stimmen, deutsche FSK-Freigabe, Regie, Drehbuch, Studio/Sender, Trailer-Link und Cast mit Fotos.
- Bei Serien inkl. Staffel-/Folgennummer aus dem EPG: konkrete Episoden-Beschreibung, Gaststars direkt unter der Folgenbeschreibung sowie ganz vorne in der Besetzung mit `(Gaststar)`-Markierung.
- Direkt aufrufbar über den **„TMDb Info“**-Button in [`skin.eminence.tng`](https://github.com/Ziggy815/skin.eminence.tng) (`DialogPVRInfo.xml`), per Kontextmenü im TV-Guide oder manuell über die Programm-Addons.
