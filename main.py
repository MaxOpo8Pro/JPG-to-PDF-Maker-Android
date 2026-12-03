import io
import os
import re
import subprocess
import sys
import threading
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse, unquote
from urllib.request import Request, urlopen

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.uix.label import Label
from kivy.core.window import Window

from PIL import Image, ImageOps

try:
    import android  # disponibile solo nell'ambiente Android di python-for-android
    IS_ANDROID = True
except ImportError:
    IS_ANDROID = False

# Compatibilita con Python 3.8 / OpenSSL 1.1.1 del MacBook Pro 2010.
import hashlib
_original_md5 = hashlib.md5

def _md5_compat(*args, **kwargs):
    kwargs.pop("usedforsecurity", None)
    return _original_md5(*args, **kwargs)

hashlib.md5 = _md5_compat




def create_pdf_from_images(image_paths, pdf_path):
    """Crea un PDF multipagina usando solo Pillow e oggetti PDF standard."""
    objects = []
    page_ids = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")  # oggetto 1
    objects.append(None)  # oggetto 2: Pages, completato dopo aver creato le pagine

    for index, image_path in enumerate(image_paths):
        with Image.open(image_path) as source:
            im = ImageOps.exif_transpose(source).convert("RGB")
            width, height = im.size
            buffer = io.BytesIO()
            im.save(buffer, format="JPEG", quality=94, optimize=True)
            jpeg_data = buffer.getvalue()

        image_id = len(objects) + 1
        image_obj = (
            b"<< /Type /XObject /Subtype /Image /Width %d /Height %d "
            b"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n"
            % (width, height, len(jpeg_data)) + jpeg_data + b"\nendstream"
        )
        objects.append(image_obj)

        content = ("q\n%d 0 0 %d 0 0 cm\n/Im%d Do\nQ\n" % (width, height, index)).encode("ascii")
        content_id = len(objects) + 1
        objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream")

        page_id = len(objects) + 1
        page = (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
            "/Resources << /XObject << /Im%d %d 0 R >> >> /Contents %d 0 R >>"
            % (width, height, index, image_id, content_id)
        ).encode("ascii")
        objects.append(page)
        page_ids.append(page_id)

    kids = " ".join("%d 0 R" % page_id for page_id in page_ids)
    objects[1] = ("<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(page_ids))).encode("ascii")

    with open(pdf_path, "wb") as output:
        output.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for number, obj in enumerate(objects, 1):
            offsets.append(output.tell())
            output.write(("%d 0 obj\n" % number).encode("ascii"))
            output.write(obj)
            output.write(b"\nendobj\n")
        xref_offset = output.tell()
        output.write(("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii"))
        output.write(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            output.write(("%010d 00000 n \n" % offset).encode("ascii"))
        output.write(("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref_offset)).encode("ascii"))


APP_TITLE = "JPG to PDF Maker Android"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
URL_PATTERN = re.compile(r"https?://[^\s<>\"'\]\)]+", re.IGNORECASE)
REQUEST_TIMEOUT = 3.0
MAX_IMAGE_BYTES = 35 * 1024 * 1024


def clean_url(value):
    value = (value or "").strip().strip("<>")
    value = value.rstrip(".,;:!?)]}\"'")
    parsed = urlparse(value)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    return value


def unique_urls(values):
    result, seen = [], set()
    for value in values:
        value = clean_url(value)
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def extract_urls_from_txt(txt_path):
    content = Path(txt_path).read_text(encoding="utf-8-sig", errors="replace")
    return unique_urls(URL_PATTERN.findall(content))


def extract_urls_from_odt(odt_path):
    """Estrae in ordine link cliccabili e URL scritti nel testo di un ODT."""
    found = []
    try:
        with zipfile.ZipFile(str(odt_path), "r") as archive:
            xml_data = archive.read("content.xml")
        root = ET.fromstring(xml_data)
    except KeyError:
        raise ValueError("Il documento ODT non contiene content.xml.")
    except zipfile.BadZipFile:
        raise ValueError("Il file selezionato non è un documento ODT valido.")
    except ET.ParseError:
        raise ValueError("Il contenuto XML del documento ODT non è leggibile.")

    def visit(element):
        if element.tag.endswith("}a"):
            found.append(element.attrib.get(XLINK_HREF, ""))
        if element.text:
            found.extend(URL_PATTERN.findall(element.text))
        for child in element:
            visit(child)
            if child.tail:
                found.extend(URL_PATTERN.findall(child.tail))

    visit(root)
    return unique_urls(found)


KV = r"""
RootUI:
    orientation: "vertical"
    padding: "10dp"
    spacing: "6dp"
    Label:
        text: "[b]JPG to PDF Maker[/b]"
        markup: True
        size_hint_y: None
        height: "36dp"
        font_size: "21sp"
    Label:
        text: "Trascina qui un file .ODT o .TXT, oppure selezionalo. Puoi anche incollare gli URL."
        size_hint_y: None
        height: "38dp"
        text_size: self.width, None
        halign: "left"
    TextInput:
        id: urls
        hint_text: "Un URL per riga..."
        multiline: True
        size_hint_y: 0.34
    BoxLayout:
        size_hint_y: None
        height: "42dp"
        spacing: "6dp"
        Button:
            text: "Importa ODT / TXT"
            on_release: app.choose_input()
        Button:
            text: "Svuota"
            on_release: root.clear_urls()
    BoxLayout:
        size_hint_y: None
        height: "40dp"
        spacing: "6dp"
        Label:
            text: "Salvataggio:"
            size_hint_x: None
            width: "90dp"
        Label:
            text: "Memoria app (poi Esporta)"
        Button:
            text: "Esporta PDF"
            size_hint_x: None
            width: "110dp"
            on_release: app.export_latest_pdf()
    BoxLayout:
        size_hint_y: None
        height: "46dp"
        spacing: "6dp"
        Button:
            id: start_button
            text: "AVVIA – CREA PDF"
            on_release: app.start_job()
        Button:
            id: stop_button
            text: "FERMA E CREA PDF"
            disabled: True
            on_release: app.stop_job()
    Label:
        text: "Operazioni in corso:"
        size_hint_y: None
        height: "22dp"
        halign: "left"
    TextInput:
        id: activity
        text: "Pronto. Trascina un file ODT/TXT nella finestra oppure importalo."
        readonly: True
        multiline: True
        size_hint_y: 0.32
        font_size: "12sp"
    Label:
        id: status
        text: "Pronto."
        size_hint_y: None
        height: "34dp"
        text_size: self.width, None
        halign: "left"
"""


class RootUI(BoxLayout):
    def clear_urls(self):
        self.ids.urls.text = ""


class JPGtoPDFApp(App):
    status_text = StringProperty("Pronto.")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.cancel_event = threading.Event()
        self.job_running = False
        self.input_pdf_name = "immagini"
        self.last_pdf_path = None
        self._picker_bound = False

    def build(self):
        self.title = APP_TITLE
        self.root = Builder.load_string(KV)
        Window.bind(on_drop_file=self.on_drop_file)
        return self.root

    def on_drop_file(self, window, file_path, *args):
        try:
            if isinstance(file_path, bytes):
                file_path = file_path.decode("utf-8")
            self.load_input_file(Path(file_path))
        except Exception as exc:
            self.show_message("Errore trascinamento", str(exc))
        return True

    def append_log(self, message):
        def update(_dt):
            if not self.root:
                return
            field = self.root.ids.activity
            lines = (field.text + "\n" + message).splitlines()
            field.text = "\n".join(lines[-100:])
            field.cursor = (0, len(field._lines))
            self.root.ids.status.text = message[:220]
        Clock.schedule_once(update, 0)

    def set_busy(self, busy):
        def update(_dt):
            if self.root:
                self.root.ids.start_button.disabled = busy
                self.root.ids.stop_button.disabled = not busy
        Clock.schedule_once(update, 0)

    def choose_input(self):
        if IS_ANDROID:
            try:
                from jnius import autoclass
                from android import activity
                Intent = autoclass("android.content.Intent")
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                intent.setType("*/*")
                intent.putExtra(Intent.EXTRA_MIME_TYPES, [
                    "application/vnd.oasis.opendocument.text", "text/plain", "application/octet-stream"
                ])
                if not self._picker_bound:
                    activity.bind(on_activity_result=self._on_android_picker_result)
                    self._picker_bound = True
                PythonActivity.mActivity.startActivityForResult(intent, 7412)
            except Exception as exc:
                self.show_message("Importazione", "Impossibile aprire il selettore Android:\n{}".format(exc))
            return

        from kivy.uix.filechooser import FileChooserListView
        chooser = FileChooserListView(filters=["*.odt", "*.ODT", "*.txt", "*.TXT"], path=str(Path.home()))
        box = BoxLayout(orientation="vertical", spacing=8, padding=8)
        box.add_widget(chooser)
        row = BoxLayout(size_hint_y=None, height="44dp", spacing=8)
        popup = Popup(title="Seleziona un file ODT o TXT", content=box, size_hint=(0.92, 0.92))
        def load_file(*_):
            if chooser.selection:
                try:
                    self.load_input_file(Path(chooser.selection[0]))
                    popup.dismiss()
                except Exception as exc:
                    self.show_message("Errore importazione", str(exc))
        from kivy.uix.button import Button
        ok = Button(text="Apri")
        cancel = Button(text="Annulla")
        ok.bind(on_release=load_file)
        cancel.bind(on_release=popup.dismiss)
        row.add_widget(ok)
        row.add_widget(cancel)
        box.add_widget(row)
        popup.open()

    def _on_android_picker_result(self, request_code, result_code, intent):
        if request_code != 7412 or intent is None:
            return
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            OpenableColumns = autoclass("android.provider.OpenableColumns")
            uri = intent.getData()
            resolver = PythonActivity.mActivity.getContentResolver()
            cursor = resolver.query(uri, None, None, None, None)
            display_name = "documento.txt"
            if cursor is not None:
                try:
                    if cursor.moveToFirst():
                        idx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                        if idx >= 0:
                            display_name = str(cursor.getString(idx))
                finally:
                    cursor.close()
            suffix = Path(display_name).suffix.lower()
            if suffix not in (".odt", ".txt"):
                raise ValueError("Seleziona un file .odt oppure .txt.")
            stream = resolver.openInputStream(uri)
            data = bytearray()
            try:
                while True:
                    value = stream.read()
                    if value == -1:
                        break
                    data.append(value)
            finally:
                stream.close()
            local_path = Path(self.user_data_dir) / ("importato" + suffix)
            local_path.write_bytes(bytes(data))
            self.load_input_file(local_path)
            self.input_pdf_name = Path(display_name).stem or "immagini"
            self.append_log("Documento Android importato: {}".format(display_name))
        except Exception as exc:
            self.show_message("Errore importazione", str(exc))

    def load_input_file(self, path):
        suffix = path.suffix.lower()
        if suffix == ".odt":
            urls = extract_urls_from_odt(path)
        elif suffix == ".txt":
            urls = extract_urls_from_txt(path)
        else:
            raise ValueError("Formato non supportato. Seleziona un file .odt oppure .txt.")
        if not urls:
            raise ValueError("Non ho trovato URL HTTP/HTTPS nel file.")
        self.root.ids.urls.text = "\n".join(urls)
        # Il PDF usa il nome del file importato, senza estensione.
        self.input_pdf_name = path.stem or "immagini"
        self.append_log("Importato {}: {} collegamenti trovati. Il PDF si chiamerà {}.pdf.".format(
            path.name, len(urls), self.input_pdf_name
        ))

    def show_message(self, title, message):
        Popup(title=title, content=Label(text=message), size_hint=(0.85, 0.4)).open()

    def start_job(self):
        if self.job_running:
            return
        urls = unique_urls(self.root.ids.urls.text.splitlines())
        if not urls:
            self.show_message("Nessun link", "Importa un file ODT/TXT oppure incolla almeno un URL.")
            return
        self.cancel_event = threading.Event()
        self.job_running = True
        self.root.ids.activity.text = "Avvio elaborazione..."
        self.append_log("Avvio: {} collegamenti. Timeout massimo di attesa per ciascuna immagine: 3 secondi.".format(len(urls)))
        self.set_busy(True)
        pdf_name = re.sub(r"[^A-Za-z0-9._ -]+", "_", self.input_pdf_name).strip(" .") or "immagini"
        threading.Thread(target=self.process, args=(urls, self.cancel_event, pdf_name), daemon=True).start()

    def stop_job(self):
        if self.job_running:
            self.cancel_event.set()
            self.append_log("Richiesta di arresto ricevuta: preparo il PDF con le immagini già scaricate...")

    def open_output_folder(self):
        out = self.output_dir()
        self.show_message("Cartella dei PDF", "I file sono salvati in:\n{}\n\nUsa Esporta PDF per copiarli in Download o in un'altra cartella.".format(out))

    def output_dir(self):
        out = Path(self.user_data_dir) / "JPG_to_PDF_Maker"
        out.mkdir(parents=True, exist_ok=True)
        return out

    def export_latest_pdf(self):
        if not self.last_pdf_path or not Path(self.last_pdf_path).exists():
            self.show_message("Esportazione", "Prima crea un PDF.")
            return
        if not IS_ANDROID:
            self.show_message("PDF pronto", "Il PDF si trova in:\n{}".format(self.last_pdf_path))
            return
        try:
            from jnius import autoclass
            from android import activity
            Intent = autoclass("android.content.Intent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("application/pdf")
            intent.putExtra(Intent.EXTRA_TITLE, Path(self.last_pdf_path).name)
            if not self._picker_bound:
                activity.bind(on_activity_result=self._on_android_picker_result)
                self._picker_bound = True
            activity.bind(on_activity_result=self._on_android_export_result)
            PythonActivity.mActivity.startActivityForResult(intent, 7413)
        except Exception as exc:
            self.show_message("Esportazione", str(exc))

    def _on_android_export_result(self, request_code, result_code, intent):
        if request_code != 7413 or intent is None:
            return
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            uri = intent.getData()
            resolver = PythonActivity.mActivity.getContentResolver()
            stream = resolver.openOutputStream(uri)
            try:
                stream.write(bytearray(Path(self.last_pdf_path).read_bytes()))
                stream.flush()
            finally:
                stream.close()
            self.append_log("PDF esportato correttamente.")
            self.show_message("Esportazione completata", "Il PDF è stato salvato nella posizione scelta.")
        except Exception as exc:
            self.show_message("Errore esportazione", str(exc))

    def download_with_deadline(self, url, seconds, cancel_event):
        result = {}

        def worker():
            try:
                request = Request(url, headers={"User-Agent": "JPG-to-PDF-Maker/1.3"})
                with urlopen(request, timeout=seconds) as response:
                    data = response.read(MAX_IMAGE_BYTES + 1)
                result["data"] = data
            except Exception as exc:
                result["error"] = exc

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        deadline = threading.Event()
        waited = 0.0
        while thread.is_alive() and waited < seconds:
            if cancel_event.is_set():
                return None, "annullato"
            interval = min(0.05, seconds - waited)
            thread.join(interval)
            waited += interval
        if cancel_event.is_set():
            return None, "annullato"
        if thread.is_alive():
            return None, "tempo massimo di 3 secondi superato"
        if "error" in result:
            return None, str(result["error"])
        return result.get("data"), None

    def process(self, urls, cancel_event, pdf_name="immagini"):
        out = self.output_dir()
        images_dir = out / "immagini"
        images_dir.mkdir(parents=True, exist_ok=True)
        good, failed, duplicates = [], [], []
        seen_hashes = {}
        downloaded_valid = 0
        total = len(urls)
        stopped = False

        for i, url in enumerate(urls, 1):
            if cancel_event.is_set():
                stopped = True
                break
            self.append_log("{}/{} – cerco e scarico: {}".format(i, total, url))
            data, error = self.download_with_deadline(url, REQUEST_TIMEOUT, cancel_event)
            if error == "annullato":
                stopped = True
                break
            if error:
                failed.append((i, url, error))
                self.append_log("{}/{} – non disponibile: {}".format(i, total, error))
                continue
            if len(data) > MAX_IMAGE_BYTES:
                failed.append((i, url, "file oltre 35 MB"))
                self.append_log("{}/{} – file oltre 35 MB, saltato.".format(i, total))
                continue
            try:
                with Image.open(io.BytesIO(data)) as im:
                    im.verify()
                parsed = urlparse(url)
                name = unquote(Path(parsed.path).name) or "immagine_{:03d}.jpg".format(i)
                name = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
                if not name.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff")):
                    name = "immagine_{:03d}.jpg".format(i)
                target = images_dir / "{:03d}_{}".format(i, name)
                target.write_bytes(data)
                downloaded_valid += 1
                digest = hashlib.sha256(data).hexdigest()
                if digest in seen_hashes:
                    first_index, first_path = seen_hashes[digest]
                    duplicates.append((i, url, first_index, first_path.name, target.name))
                    self.append_log(
                        "{}/{} – duplicato identico a {}: escluso dal PDF (file conservato).".format(
                            i, total, first_path.name
                        )
                    )
                else:
                    seen_hashes[digest] = (i, target)
                    good.append(target)
                    self.append_log("{}/{} – immagine valida salvata.".format(i, total))
            except Exception as exc:
                failed.append((i, url, "immagine non valida: {}".format(exc)))
                self.append_log("{}/{} – risposta ricevuta ma non è un'immagine valida.".format(i, total))

        if cancel_event.is_set():
            stopped = True
        if stopped:
            self.append_log("Elaborazione interrotta. Creo il PDF con {} immagini già pronte.".format(len(good)))
        else:
            self.append_log("Ricerca terminata. Creo il PDF...")

        pdf_path = None
        if good:
            pdf_path = out / (pdf_name + ".pdf")
            try:
                create_pdf_from_images(good, pdf_path)
                for number in range(1, len(good) + 1):
                    self.append_log("PDF: aggiunta pagina {}/{}".format(number, len(good)))
                self.last_pdf_path = str(pdf_path)
                self.append_log("PDF creato: {}".format(pdf_path))
            except Exception as exc:
                self.append_log("Errore durante la creazione del PDF: {}".format(exc))
                pdf_path = None

        self.write_report(out, urls, downloaded_valid, good, failed, duplicates, pdf_path, stopped)
        if pdf_path:
            self.append_log("COMPLETATO – {} immagini nel PDF. Cartella: {}".format(len(good), out))
        elif not good:
            self.append_log("Nessuna immagine valida: non è stato creato alcun PDF. Controlla report.txt.")
        Clock.schedule_once(lambda _dt: self.finish_job(), 0)

    def finish_job(self):
        self.job_running = False
        self.set_busy(False)

    def write_report(self, out, urls, downloaded_valid, good, failed, duplicates, pdf_path, stopped):
        report = [
            "JPG to PDF Maker - report v1.3",
            "Link totali: {}".format(len(urls)),
            "Immagini scaricate e valide: {}".format(downloaded_valid),
            "Duplicati identici esclusi dal PDF: {}".format(len(duplicates)),
            "Immagini uniche inserite nel PDF: {}".format(len(good)),
            "Link non riusciti: {}".format(len(failed)),
            "Interrotto dall'utente: {}".format("si" if stopped else "no"),
        ]
        if pdf_path:
            report.append("PDF: {}".format(pdf_path))
        if duplicates:
            report.append("\nDUPLICATI ESCLUSI DAL PDF (file conservati nella cartella immagini):")
            for i, url, first_index, first_name, duplicate_name in duplicates:
                report.append(
                    "{}. {}\n   Duplicato del collegamento {} ({}); file conservato come {}".format(
                        i, url, first_index, first_name, duplicate_name
                    )
                )
        if failed:
            report.append("\nERRORI:")
            for i, url, error in failed:
                report.append("{}. {}\n   {}".format(i, url, error))
        (out / "report.txt").write_text("\n".join(report), encoding="utf-8")


if __name__ == "__main__":
    JPGtoPDFApp().run()
