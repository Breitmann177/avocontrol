# Avocontrol

<p align="center"><img src="data/io.github.breitmann177.Avocontrol.svg" width="112" alt="Avocontrol"></p>

[English](README.md) | **Deutsch**

<p align="center">
  <a href="https://github.com/Breitmann177/avocontrol/releases/latest/download/Avocontrol.tar.gz"><img src="https://img.shields.io/badge/Linux-Download-333333" alt="Download für Linux"></a>
</p>

Ein inoffizieller Linux-Nachbau von [G-Helper](https://github.com/seerge/g-helper) 0.291.0 für ASUS-Laptops unter Fedora (Wayland, GNOME oder KDE), geschrieben in Python 3 mit PyGObject, GTK4 und Libadwaita. Entwickelt auf einem ASUS ROG Zephyrus G16 GU606AP; zur Laufzeit erkennt das Programm die Hardware des jeweiligen Laptops und zeigt nur die Funktionen, die das Modell unterstützt.

> **Hinweis:** Dieses Projekt ist nicht mit ASUS oder seerge/G-Helper verbunden. Es schreibt Leistungs-, Lüfter- und Akku-Einstellungen direkt in die Hardware. Nutzung auf eigene Gefahr; siehe den Haftungsausschluss der GPL-3.0.

Private Releases erfordern ein GitHub-Konto mit Zugriff auf dieses Repository.

## Funktionen

- Leistungsmodi Leise, Ausbalanciert und Turbo sowie eigene Modi, jeweils mit Plattformprofil, EPP, CPU-Boost, Leistungsgrenzen, CPU-Temperaturgrenze und Lüfterkurven
- GPU-Modi Eco, Standard, Ultimativ (MUX, nur wo vorhanden und freigeschaltet) und Optimiert (Eco im Akkubetrieb, Standard am Netzteil)
- Bildwiederholrate (Auto / niedrigste / höchste Rate des Panels), flackerfreies Software-Dimmen, Farbtemperatur und ein sRGB-Farbraumprofil
- Tastaturbeleuchtung (Modus, Farbe, Helligkeit, Energiezustände), Slash Lighting und FN-Lock, soweit die Hardware sie unterstützt
- Akku-Ladebegrenzung mit Wiederherstellung nach Start und Standby sowie einmaliges Laden auf 100 %
- Belegbare Tasten (ROG/M4, Fn+F5, Copilot, …), Tray-Symbol und Autostart
- Benutzeroberfläche auf Deutsch und Englisch mit automatischer Spracherkennung

## Hardware-Unterstützung

Gedacht für ASUS-Laptops, die von den Kernel-Schnittstellen `asus-wmi` und `asus-armoury` unterstützt werden: ROG Zephyrus, Strix, Flow und TUF, mit eingeschränktem Umfang auch einige Zenbook- und Vivobook-Modelle.

| Hardware | Verhalten |
| --- | --- |
| Intel oder AMD Ryzen | Temperaturen über `coretemp` bzw. `k10temp`; Intel RAPL, wo vorhanden |
| NVIDIA-, AMD- oder keine dGPU | GPU-Bereich nur mit zweiter GPU; Ultimativ nur mit MUX |
| Ein bis drei Lüfter | Zeigt die Lüfterkurven-Schnittstellen, die das Modell hat |
| Verschiedene Bildwiederholraten | Nutzt die echten Raten des Panels |
| RGB- oder einfarbige Tastatur | Farbeinstellungen nur mit RGB |
| Slash Lighting | Verfügbar, wenn das Gerät erkannt wird |
| Leistungsgrenzen | Werte werden auf die von der Firmware gemeldeten Bereiche begrenzt |

Für das GU606AP gibt es Voreinstellungen, u. a. Leise mit 80 W und eigener Lüfterkurve. Andere Modelle starten mit den Werkseinstellungen der Firmware.

Bitte bei Kompatibilitätsmeldungen das Modell und die `[hw] …`-Zeile aus `avocontrol --no-apply` angeben. Meldungen über den [Issue-Tracker](https://github.com/Breitmann177/avocontrol/issues).

## Voraussetzungen

- Fedora mit Wayland (GNOME oder KDE) auf einem ASUS-Laptop
- `sudo`-Rechte für die Installation
- Abhängigkeiten, die `install.sh` per dnf installiert: `python3`, `python3-gobject`, `gtk4`, `libadwaita`, `python3-evdev`, `colord`, `polkit`, `gnome-shell-extension-appindicator`, `wireplumber`, `playerctl` sowie `asusctl`/`supergfxctl` (bei Bedarf aus dem COPR `lukenukem/asus-linux`)

## Installation

Repository klonen (oder das Release-Archiv entpacken) und den Installer als normaler Nutzer starten; er fragt selbst nach `sudo`.

```bash
git clone https://github.com/Breitmann177/avocontrol.git
cd avocontrol
./install.sh
```

Danach einmal ab- und wieder anmelden, damit Tray-Symbol und ROG-Taste funktionieren. Aktualisieren mit `git pull` und erneutem `./install.sh`.

Der Installer kopiert das Programm nach `/opt/avocontrol` und den privilegierten Helfer nach `/usr/libexec/avocontrol` und installiert eine Polkit-Aktion und -Regel, udev-Regeln, einen Ladelimit-Dienst, ein supergfxd-Drop-in, einen Sitzungs-Umgebungsgenerator und einen Desktop-Eintrag. Die Polkit-Regel erlaubt **aktiven lokalen** Mitgliedern der Gruppe `wheel`, den Helfer ohne Passwort auszuführen; andere Nutzer müssen sich als Administrator authentifizieren.

## Bedienung

Avocontrol über das Anwendungsmenü oder mit `avocontrol` starten.

| Option | Verhalten |
| --- | --- |
| `--hidden` | Im Tray starten |
| `--fans` | Fenster „Lüfter und Leistung“ öffnen |
| `--extra` | Fenster „Extra-Einstellungen“ öffnen |
| `--no-apply` | Testmodus: Oberfläche anzeigen, nichts an die Hardware schreiben |

Vorschau aus einem Quell-Checkout: `python3 -m avocontrol --no-apply`.

## Sprache

Die Oberfläche gibt es auf Deutsch und Englisch. Unter **Extra-Einstellungen → Sonstiges → Sprache** stehen zur Wahl:

- **Automatisch (Systemsprache)** – die Voreinstellung. Deutsch für `de`, `de_DE`, `de_AT`, `de_CH` und andere deutsche Locales; Englisch für `en`, `en_US`, `en_GB` usw. Unbekannte, nicht unterstützte oder fehlende Locales (auch `C`/`POSIX`) führen zu Englisch. Maßgeblich ist die wirksame Locale aus `LC_ALL`, `LC_MESSAGES` oder `LANG`; eine `LANGUAGE`-Liste wird berücksichtigt.
- **Deutsch** oder **English** – eine feste Wahl, die Vorrang vor der Systemsprache hat.

Die Wahl wird in `~/.config/avocontrol/config.json` gespeichert (`"language": "auto" | "de" | "en"`) und bleibt nach einem Neustart erhalten. Da die Fenster einmalig aufgebaut werden, bietet Avocontrol nach einer Änderung einen Neustart der App an. Technische Bezeichner wie GPU-Moduswerte, Hardware-Attribute und die Namen der Windows-Energiemodi werden nicht übersetzt; die Meldungen des Installers folgen der Systemsprache. Es gibt keinen Netzwerkzugriff und keinen Übersetzungsdienst.

## Konfiguration

Einstellungen liegen pro Nutzer in `~/.config/avocontrol/config.json` und bleiben bei Aktualisierung oder Deinstallation erhalten. Ältere Konfigurationsdateien ohne Spracheintrag behalten alle Einstellungen und starten im automatischen Modus. Der privilegierte Helfer speichert nur das Ladelimit in `/etc/avocontrol/charge_limit`.

## Hardware-Schnittstellen

| Funktion | Schnittstelle |
| --- | --- |
| Leise, Ausbalanciert, Turbo | ASUS-Plattformprofil und SoC-Energieprofil |
| Energiemodus | EPP pro Kern |
| CPU-Boost | `intel_pstate/no_turbo` oder `cpufreq/boost` |
| PL1 und PL2 | ASUS-PPT-Attribute und Intel-RAPL-Grenzen |
| GPU-to-CPU Dynamic Boost | `nv_dynamic_boost`, nur bei bestätigt laufender dGPU |
| CPU-Temperaturgrenze | TCC-Offset |
| Lüfterkurven | `asus_custom_fan_curve`-hwmon-Punkte und Aktivierung |
| Firmware-Eco und -Standard | Privilegierter Helfer, ASUS-dGPU-Schalter, PCI- und Treiberprüfung |
| Ultimativ | MUX-Umschaltung über supergfxctl |
| Optimiert | Akkustatus aus UPower wählt das eingestellte GPU-Ziel |
| Bildwiederholrate | GNOME Mutter DisplayConfig oder KDE kscreen-doctor |
| Dimmen und Farbtemperatur | Mutter-Gammarampen |
| sRGB-Farbraum | Erzeugtes ICC-Profil über colord |
| Tastaturbeleuchtung | ASUS-USB-HID und Tastatur-Backlight-Schnittstellen |
| Slash Lighting | USB-HID-Gerät `0B05:19B6` |
| Ladebegrenzung | asusctl, Akku-sysfs und ein systemd-Wiederherstellungsdienst |
| Akkuleistung | Spannung mal Strom |

## Sicherheit und Datenschutz

- Die Oberfläche läuft nie als root. Alle Hardware-Schreibzugriffe gehen über `/usr/libexec/avocontrol/avocontrol-helper`. Er nimmt nur eine feste Liste von Operationen an, ermittelt alle sysfs-Pfade selbst und prüft jeden Wert gegen feste und von der Firmware gemeldete Bereiche. Fehlerhafte Anfragen werden ohne Traceback abgelehnt.
- Der MUX (`gpu_mux_mode`) kann nicht direkt geschrieben werden; er wird nur über supergfxctl umgeschaltet.
- Lüfterkurven werden geprüft: Temperaturen müssen steigen, PWM-Werte dürfen nicht fallen, und ab 85 °C muss der Lüfter mit mindestens 20 % laufen.
- Firmware-Eco schaltet nicht um, solange Programme die NVIDIA-GPU belegen, NVIDIA die primäre Grafikkarte ist oder ein NVIDIA-Displayanschluss belegt ist. Der Helfer beendet keine Prozesse; Avocontrol bittet darum, sie zu schließen oder Eco für den nächsten Neustart vorzumerken.
- Der Helfer kann nur `asusd`, `supergfxd`, `tuned`, `tuned-ppd` und `power-profiles-daemon` starten oder stoppen.
- Eigene Tastenbefehle laufen ohne Shell (Aufteilung mit `shlex`) und als Nutzer, nicht als root.
- Avocontrol sendet keine Daten. Die Schaltfläche „Aktualisierungen“ führt lokal `asusctl info`, `supergfxctl -v` und `dnf check-update` aus.

## Bekannte Grenzen

Folgende Beobachtungen stammen vom GU606AP mit Kernel 7.3.4 und asusctl 6.3.8.

- Slash Lighting nutzt per Reverse Engineering ermittelte HID-Pakete, weil asusd keine passende Slash-Schnittstelle bietet.
- FN-Lock hat in diesem Setup keine beschreibbare Kernel-Schnittstelle. Fn+Esc verwenden; die App speichert die Einstellung.
- Das Attribut „Cross Loading Processor Power“ ist nicht verfügbar; der Regler speichert den Wert nur.
- ASUS-PPT-Attribute melden „nicht verfügbar“; die wirksamen Leistungsgrenzen kommen daher von Intel RAPL.
- EC-Lüfterkurven kennen keine Hysterese. Die zugehörigen Regler speichern nur die Einstellung.
- Die RPM-Achsen der Lüfterdiagramme sind auf PWM umgerechnete Prozentwerte (Maxima 6400/6400/10000 RPM). Die tatsächliche Drehzahl kann abweichen.
- Die Fensterposition bestimmt unter Wayland der Compositor.
- Die GPU-Verfügbarkeit hängt von Firmwarezustand, NVIDIA-Treiber und aktiven Programmen ab. Firmware-Eco kann durch Programme blockiert werden, die GPU-Gerätedateien offen halten.
- Der Sitzungs-Umgebungsgenerator lässt normale Programme im Hybrid-Betrieb über Intel/Mesa zeichnen. Bereits laufende Programme übernehmen das erst nach einem Neustart.
- GNOME zeigt OSD-Rückmeldungen als Benachrichtigungen, wenn keine Layer-Shell-Overlays verfügbar sind.
- Das GNOME-Nachtlicht kann die Gammawerte überschreiben; die App setzt ihre Rampe regelmäßig neu. Software-Dimmen ist unter KDE nicht verfügbar.
- Fedoras tuned-ppd kann Profil oder EPP beim Netzteilwechsel ändern; Avocontrol übernimmt solche Profilwechsel von außen.
- Eine Sprachänderung wird nach einem Neustart von Avocontrol wirksam.

## Optionales Cardwire-Backend

Standardmäßig wird der Firmware-Weg genutzt. Cardwire ist ein optionales Eco/Standard-Backend für Intel/NVIDIA-Systeme im Hybrid-MUX-Modus unter Wayland. Im Cardwire-Eco bleibt der NVIDIA-Treiber gebunden. Die Oberfläche unterscheidet gesperrten GPU-Zugriff von PCI-Energiezuständen wie D0, D3hot und D3cold.

Vor dem Wechsel des Backends die GPU in Firmware-Standard verfügbar machen. Paketkonflikte prüfen. cardwired nur betreiben, wenn supergfxd und switcheroo-control gestoppt und gegen Reaktivierung geschützt sind. Cardwires eigene Akku- und Displayautomatik deaktivieren.

Nach dem Beenden der laufenden Tray-Instanz starten mit

```bash
AVOCONTROL_GPU_BACKEND=cardwire avocontrol
```

Eco und Standard nutzen dann Cardwire Integrated und Hybrid. Ultimativ bleibt eine Firmware-Operation. Profile, Lüfter, Beleuchtung und Ladebegrenzung verwaltet weiterhin Avocontrol.

Zurück: in Cardwire Hybrid wählen, cardwired stoppen, temporären Dienst und D-Bus-Änderungen entfernen und die ursprünglichen GPU-Dienste wiederherstellen. Avocontrol ohne die Backend-Variable starten und PCI-Erkennung, Treiberbindung und UVM prüfen.

### Dokumentierter Live-Test

Ein früherer Projekttest unter Fedora 45, GNOME/Wayland, Intel Xe, RTX 5070 Laptop GPU, NVIDIA 620.70.06 und Cardwire 0.12.3 (signiertes Terra-Paket, Cardwire-Automatik deaktiviert) hat die Akkuleistung des ganzen Laptops aus Spannung und Strom gemessen, alle zwei Sekunden nach acht Sekunden Wartezeit.

| Modus | Messwerte | Leistung des Laptops, Bereich und Median | RTX-Zustand |
| --- | ---: | --- | --- |
| Firmware-Standard | 8 | 17,21–17,41 W, Median 17,34 W | D0, aktiv |
| Firmware-Eco | 0 | Nicht gemessen; Chromium und Ptyxis blockierten den Wechsel | — |
| Cardwire-Eco 1 | 8 | 17,65–18,39 W, Median 17,91 W | D0 |
| Cardwire-Eco 2 | 8 | 17,49–17,70 W, Median 17,56 W | D0 |
| Cardwire-Eco 3 | 8 | 17,15–17,36 W, Median 17,25 W | D0 |

Drei Eco-Standard-Zyklen liefen durch, aber alle 24 Eco-Messwerte blieben bei D0; eine reproduzierbare Stromersparnis ist damit nicht belegt. Für einen vollständigen Vergleich braucht es Firmware-Eco nach Freigabe der GPU und danach gleichwertige Cardwire-Messungen. Es handelt sich um historische Ergebnisse, die für diese Dokumentation nicht wiederholt wurden.

## Entwicklung und Tests

```bash
python3 -m unittest discover -s tests -v   # ohne Hardwarezugriff, ohne root
python3 -m avocontrol --no-apply               # GUI-Testmodus, es wird nichts geschrieben
```

Die Tests prüfen Locale-Erkennung und Englisch-Rückfall, manuelle Sprachwahl und deren Speicherung, die Vollständigkeit des deutsch-englischen Katalogs (einschließlich Platzhaltern und vergessener unübersetzter Texte), die Migration bestehender Konfigurationen sowie die Anfrage- und Wertprüfung des Helfers. Hardware-Umschaltungen (GPU-Modi, Lüfterkurven, Leistungsgrenzen) müssen manuell auf einem echten Gerät getestet werden.

| Pfad | Zweck |
| --- | --- |
| `install.sh`, `uninstall.sh` | Installation und Entfernung |
| `helper/avocontrol-helper` | Privilegierte Operationen, aufgerufen über pkexec |
| `helper/avocontrol-supergfx-sync` | Gleicht die supergfxd-Konfiguration an den Firmwarezustand an |
| `data/` | Polkit, udev, systemd, Desktop-Eintrag und Symbol |
| `avocontrol/app.py` | Programmablauf, Fenster, Tray und Telemetrie |
| `avocontrol/controller.py` | Modi, GPU-Umschaltung, Bildschirm und Automatik |
| `avocontrol/config.py` | Einstellungen und Voreinstellungen |
| `avocontrol/i18n.py` | Spracherkennung und englischer Katalog (Deutsch ist die Quellsprache) |
| `avocontrol/hardware.py` | Hardware-Erkennung und Helfer-Warteschlange |
| `avocontrol/display.py`, `icc.py` | Bildschirmmodi, Gamma und Farbprofile |
| `avocontrol/tray.py`, `hotkeys.py` | Tray und evdev-Tastenkürzel |
| `avocontrol/ui_*.py`, `widgets.py`, `style.css` | Oberfläche |
| `tests/` | Automatisierte Tests |

Neue sichtbare Texte werden auf Deutsch in `_("…")` (bzw. `N_("…")` für Tabellen) geschrieben und brauchen einen englischen Eintrag in `avocontrol/i18n.py`; sonst schlagen die Tests fehl.

## Deinstallation

```bash
./uninstall.sh
```

Entfernt Programmdateien, Helfer, Polkit-, udev- und systemd-Dateien sowie den Autostart-Eintrag. Die Einstellungen in `~/.config/avocontrol/` bleiben erhalten.

## Herkunft und Lizenz

Layout, Farben, Bedienelemente, Diagrammfarben, deutsche Texte und Symbole stammen ursprünglich aus seerge/G-Helper. Siehe das [Upstream-Projekt](https://github.com/seerge/g-helper).

Die im Upstream enthaltenen Icons8-Grafiken behalten ihre Namensnennung. Siehe `avocontrol/icons/LICENSE-ICONS.txt` und [Icons8](https://icons8.com).

Copyright (C) 2026 Breitmann177. Basiert auf G-Helper, Copyright seerge und Mitwirkende. Lizenziert unter GPL-3.0; siehe [LICENSE](LICENSE). Die Linux-Anwendung ist eine Neuimplementierung in Python/GTK4.
