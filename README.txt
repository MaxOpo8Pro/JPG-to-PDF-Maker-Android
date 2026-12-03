JPG TO PDF MAKER - PROGETTO ANDROID
Versione progetto 1.0.0

DESTINAZIONE
OnePlus 8 Pro, LineageOS 23.2 / Android 16.

FUNZIONI
- Importazione di file .ODT e .TXT tramite il selettore documenti Android.
- Estrazione di URL cliccabili e URL scritti nel testo.
- Download HTTP/HTTPS con timeout massimo di 3 secondi per immagine.
- Verifica delle immagini e rilevamento duplicati SHA-256.
- PDF con il nome del documento importato.
- Registro delle operazioni e arresto con creazione del PDF parziale.
- Esportazione del PDF tramite il selettore di destinazione Android (SAF).

NOTA IMPORTANTE
Questo archivio contiene il progetto sorgente Android, non un APK già compilato.
In questo ambiente non è installato Buildozer/Android SDK/NDK, quindi non è stato
possibile produrre e verificare un APK installabile. Non installare APK di terze parti
che dichiarino di essere questa app.

COMPILAZIONE APK (su Linux 64 bit)
1. Installare Python 3, Java JDK 17, Git, Buildozer e i pacchetti di compilazione
   richiesti dalla documentazione ufficiale di Buildozer.
2. Estrarre questa cartella.
3. Aprire il terminale nella cartella del progetto.
4. Eseguire:

   buildozer android debug

5. Se la compilazione termina correttamente, l'APK debug sarà nella cartella bin/.
   Copiare l'APK sul telefono e installarlo consentendo temporaneamente
   l'installazione da quella specifica app sorgente, se Android lo richiede.

DOVE TROVARE I PDF
I PDF vengono inizialmente creati nello spazio privato dell'app. Toccare
"Esporta PDF" per salvarne una copia in Download o in un'altra cartella scelta
nel selettore Android.

PERMESSI
L'app richiede accesso a Internet per scaricare le immagini. L'importazione e
l'esportazione usano il selettore documenti Android: non richiedono l'accesso
completo a foto e file.

COMPILAZIONE ONLINE SENZA ANDROID STUDIO (GitHub Actions)
Il progetto include .github/workflows/build-apk.yml.
- Caricare il contenuto della cartella in un nuovo repository GitHub.
- Aprire la scheda Actions e selezionare "Build Android APK".
- Premere "Run workflow" e attendere la compilazione.
- Al termine, scaricare l'artefatto "JPG-to-PDF-Maker-APK" dalla pagina
  dell'esecuzione. L'artefatto contiene il file APK.
La compilazione online richiede un account GitHub e può richiedere diversi minuti.
