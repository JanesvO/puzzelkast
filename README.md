# Puzzelkast

Houd bij welke Jan van Haasteren-puzzels je hebt, op je pc en op je Android-telefoon. Met barcodes scannen, dubbele puzzels en combidozen.

## Installeren op Windows 10 of 11

1. Download [Puzzelkast.zip](https://github.com/JanesvO/puzzelkast/releases/latest/download/Puzzelkast.zip).
2. Klik met rechts op de zip en kies **Alles uitpakken**.
3. Dubbelklik in de uitgepakte map op **Installeren**.

Je krijgt een snelkoppeling op je bureaublad en in het startmenu. Python zit erbij en je hebt geen beheerdersrechten nodig.

Meldt Windows dat het de pc heeft beschermd, kies dan **Meer informatie** en **Toch uitvoeren**.

## Installeren op Android 10 of nieuwer

Download [puzzelkast.apk](https://github.com/JanesvO/puzzelkast/releases/latest/download/puzzelkast.apk) op je telefoon en open het bestand. De app werkt los van de pc.
Wil je uitwisselen met de pc, open daar dan het menu rechtsboven, klik op **Telefoon koppelen** en gebruik in de app **Bijwerken met pc**.

Alles blijft op je eigen apparaten, er is geen account of cloud. Voor de foto's is internet nodig.

## Bijwerken

Vanaf versie 1.5 meldt de app boven de lijst dat er een nieuwe versie is. Met **Bijwerken** wordt die gedownload en geïnstalleerd; je verzameling blijft staan. Android vraagt daarbij altijd nog om bevestiging. Een oudere versie werk je bij door de nieuwe eroverheen te installeren.

## Nieuwe puzzels

GitHub zoekt één keer per maand in de productlijst van Jumbo naar nieuwe puzzels (`zoek-nieuw.py`) en zet ze in `nieuw.json`. De app haalt dat bestand op en meldt boven de lijst dat er nieuwe puzzels zijn. Per puzzel kies je **Toevoegen** of **Overslaan**. Er gaat niets over je verzameling naar internet.

## Zelf bouwen

- Pc-app: `python puzzel-app/server.py` (Python 3, geen extra pakketten).
- APK: `python android/bouw.py <build-tools> <platform> <jdk>` met de Android SDK build-tools 35, platform 35 en JDK 21.
- Zip: zet de Windows embeddable package van python.org in `puzzel-app/python` en start `python maak-zip.py`.
- Publiceren: maak eerst de release aan en zet daarna pas `versie.json` op `main`. Daarmee krijgen geïnstalleerde apps de melding.

Dit is een hobbyproject en hoort niet bij Jumbo of Jan van Haasteren. Bronnen van de puzzellijst: puzzel-1000-stukjes.nl en jumboplay.com.
