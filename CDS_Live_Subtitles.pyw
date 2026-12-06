import argparse
import ctypes
import datetime
import os
import queue
import re
import subprocess
import sys
import threading
import time
import winsound
import zipfile
import numpy as np
from PyQt6 import QtCore, QtWidgets

try:
    import pyaudiowpatch as pyaudio
except Exception:
    pyaudio = None

try:
    from faster_whisper import WhisperModel
except Exception:
    WhisperModel = None

try:
    from deep_translator import GoogleTranslator
except Exception:
    GoogleTranslator = None


ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKUPS_DIR = os.path.join(ROOT_DIR, "launcher_assets", "save_backups")
GAMES_BASE = os.path.join(ROOT_DIR, "Conflict.Desert.Storm.the two part.(1+2).pc")
CDS1_DIR = os.path.join(GAMES_BASE, "Conflict Desert Storm 1")
CDS2_DIR = os.path.join(GAMES_BASE, "Conflict Desert Storm II Back to Baghdad")

HALLUCINATIONS = {
    "thank you", "thank you.", "thanks.", "you", "you.", "bye.", "bye",
    "thanks for watching", "thanks for watching.", "subscribe", ".", "..", "..."
}

# Exact tactical callout overrides (instant 0ms military-accurate Arabic!)
EXACT_CALLOUTS = {
    "follow me": "اتبعوني يا فرقة!",
    "on me": "تجمّعوا خلفي!",
    "form up": "شكّلوا الصف التكتيكي!",
    "hold position": "اثبتوا في مواقعكم!",
    "hold your position": "اثبتوا في مواقعكم!",
    "stay here": "ابقوا هنا ووفّروا التغطية!",
    "fire at will": "أطلقوا النار بحرية!",
    "weapons free": "السلاح حر — اشتبكوا مع الأعداء!",
    "hold your fire": "أوقفوا إطلاق النار!",
    "cease fire": "أوقفوا إطلاق النار فورًا!",
    "fire in the hole": "احذروا — انفجار وشيك!",
    "man down": "سقط أحد جنود الفرقة!",
    "medic": "مسعف! نحتاج إسعافًا عاجلًا!",
    "reloading": "جاري إعادة التلقيم!",
    "cover me": "وفّروا لي تغطية نارية!",
    "take cover": "احتموا بالساتر فورًا!",
    "get down": "انبطحوا أرضًا!",
    "move out": "تحرّكوا للأمام!",
    "go go go": "تقدّموا بسرعة!",
    "roger that": "عُلم، جاري التنفيذ!",
    "roger": "عُلم!",
    "copy that": "استُلم الأمر، جاري التنفيذ!",
    "affirmative": "تأكيد — نعم!",
    "negative": "سلبي — غير ممكن!",
    "tango down": "تم إسقاط الهدف المعادي!",
    "enemy down": "تم القضاء على الجندي المعادي!",
    "target neutralized": "تم تحييد الهدف!",
    "target destroyed": "تم تدمير الهدف بالكامل!",
    "area clear": "المنطقة مؤمّنة بالكامل!",
    "sector clear": "القطاع خالٍ من الأعداء!",
    "sniper": "احذروا — قناص معادٍ!",
    "rpg": "احذروا — قذيفة آر بي جي!",
    "grenade": "قنبلة يدوية — ابتعدوا!",
}

# Post-translation & pre-translation military term glossary for Conflict: Desert Storm 1 & 2
TERM_FIXES = [
    (r"\bBradley\b", "برادلي"),
    (r"\bFoley\b", "فولي"),
    (r"\bConnors\b", "كونرز"),
    (r"\bJones\b", "جونز"),
    (r"\bFranklin\b", "الدكتور فرانكلين"),
    (r"\bGeneral Aziz\b", "الجنرال عزيز"),
    (r"\bAziz\b", "عزيز"),
    (r"\bEmir\b", "الأمير"),
    (r"\bScud\b", "صاروخ سكود"),
    (r"\bScuds\b", "صواريخ سكود"),
    (r"\bSAS\b", "القوات الخاصة SAS"),
    (r"\bDelta Force\b", "قوات دلتا"),
    (r"\bC4\b", "متفجرات C4"),
    (r"\bMedkit\b", "حقيبة إسعاف"),
    (r"\bMediKit\b", "حقيبة إسعاف"),
    (r"\bRPG\b", "آر بي جي"),
    (r"\bLZ\b", "نقطة الإخلاء"),
    (r"\bT-72\b", "دبابة T-72"),
    (r"\bBMP\b", "مدرعة BMP"),
]


def resample_to_16k(audio_f32, src_rate, channels):
    if channels > 1:
        audio_f32 = audio_f32.reshape(-1, channels).mean(axis=1)
    if src_rate == 16000:
        return audio_f32.astype(np.float32)
    duration = len(audio_f32) / float(src_rate)
    target_len = max(1, int(duration * 16000))
    x_old = np.linspace(0.0, 1.0, len(audio_f32), endpoint=False)
    x_new = np.linspace(0.0, 1.0, target_len, endpoint=False)
    return np.interp(x_new, x_old, audio_f32).astype(np.float32)


def quick_backup_active_game():
    # Detect whether CDS 2 is running; otherwise backup CDS 1 (or whichever has saves)
    out = ""
    try:
        out = subprocess.check_output(["tasklist", "/NH"], creationflags=0x08000000).decode("ascii", errors="ignore")
    except Exception:
        pass
    targets = [("cds2", CDS2_DIR), ("cds1", CDS1_DIR)] if "CDS II.exe" in out else [("cds1", CDS1_DIR), ("cds2", CDS2_DIR)]

    for which, gdir in targets:
        if not os.path.isdir(gdir):
            continue
        found = []
        for sub in ("Save", "Saves", "Profiles", "Profile"):
            sp = os.path.join(gdir, sub)
            if os.path.isdir(sp):
                for root, _, files in os.walk(sp):
                    for f in files:
                        full = os.path.join(root, f)
                        found.append((full, os.path.relpath(full, gdir)))
        for f in os.listdir(gdir):
            full = os.path.join(gdir, f)
            if os.path.isfile(full) and f.lower().endswith((".sav", ".prf", ".opt", ".cfg", ".slot")):
                found.append((full, f))
        if found:
            bdir = os.path.join(BACKUPS_DIR, which)
            os.makedirs(bdir, exist_ok=True)
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            zpath = os.path.join(bdir, f"{ts}_F9_QuickSave.zip")
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
                for full, rel in found:
                    zf.write(full, rel)
            return True, f"✓ تم حفظ نسخة احتياطية سريعة ({len(found)} ملف) — F9"
    return False, "لا توجد ملفات حفظ حالية لنسخها بعد (احفظ داخل اللعبة أولًا)"


class SubtitleSignals(QtCore.QObject):
    update_text = QtCore.pyqtSignal(str, str)
    system_notice = QtCore.pyqtSignal(str)
    hide_now = QtCore.pyqtSignal()


class SubtitleOverlay(QtWidgets.QWidget):
    def __init__(self, mode="both"):
        super().__init__()
        self.mode = mode
        self.signals = SubtitleSignals()
        self.signals.update_text.connect(self._on_update_text)
        self.signals.system_notice.connect(self._on_notice)
        self.signals.hide_now.connect(self._on_hide)

        self.setWindowFlags(
            QtCore.Qt.WindowType.FramelessWindowHint
            | QtCore.Qt.WindowType.WindowStaysOnTopHint
            | QtCore.Qt.WindowType.Tool
            | QtCore.Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.pill = QtWidgets.QFrame()
        self.pill.setStyleSheet("""
            QFrame {
                background-color: rgba(10, 13, 18, 212);
                border: 1px solid rgba(235, 181, 78, 135);
                border-radius: 14px;
            }
        """)
        pill_layout = QtWidgets.QVBoxLayout(self.pill)
        pill_layout.setContentsMargins(24, 12, 24, 12)
        pill_layout.setSpacing(4)

        self.lbl_en = QtWidgets.QLabel("")
        self.lbl_en.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.lbl_en.setWordWrap(True)
        self.lbl_en.setStyleSheet("""
            QLabel {
                color: #cbd5e1;
                font-family: 'Segoe UI', sans-serif;
                font-size: 15px;
                font-weight: 600;
                background: transparent;
                border: none;
            }
        """)

        self.lbl_ar = QtWidgets.QLabel("")
        self.lbl_ar.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.lbl_ar.setWordWrap(True)
        self.lbl_ar.setStyleSheet("""
            QLabel {
                color: #ffd98a;
                font-family: 'Cairo', 'Segoe UI', Tahoma, sans-serif;
                font-size: 21px;
                font-weight: 800;
                background: transparent;
                border: none;
            }
        """)

        pill_layout.addWidget(self.lbl_en)
        pill_layout.addWidget(self.lbl_ar)
        layout.addWidget(self.pill)

        self.hide_timer = QtCore.QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self._on_hide)

        self._position_bottom()
        self.pill.hide()

    def _position_bottom(self):
        screen = QtWidgets.QApplication.primaryScreen().availableGeometry()
        w = min(980, int(screen.width() * 0.72))
        h = 140
        x = screen.x() + (screen.width() - w) // 2
        y = screen.y() + screen.height() - h - 36
        self.setGeometry(x, y, w, h)
        self.pill.setMaximumWidth(w - 20)

    def _on_notice(self, ar_msg):
        self.lbl_en.setVisible(False)
        self.lbl_ar.setVisible(True)
        self.lbl_ar.setText(ar_msg)
        self.pill.show()
        self.hide_timer.start(3200)

    def _on_update_text(self, en_text, ar_text):
        show_en = bool(en_text) and self.mode in ("en", "both")
        show_ar = bool(ar_text) and self.mode in ("ar", "both")

        self.lbl_en.setVisible(show_en)
        self.lbl_ar.setVisible(show_ar)
        if show_en:
            self.lbl_en.setText(en_text)
        if show_ar:
            self.lbl_ar.setText(ar_text)

        if show_en or show_ar:
            self.pill.show()
            self.hide_timer.start(5500)

    def _on_hide(self):
        self.pill.hide()


class LiveCaptionWorker(threading.Thread):
    def __init__(self, signals, mode="both", test_only=False):
        super().__init__(daemon=True)
        self.signals = signals
        self.mode = mode
        self.test_only = test_only
        self.paused = False
        self.stop_event = threading.Event()
        self.audio_queue = queue.Queue(maxsize=8)
        self.cache = {}

    def translate_ar(self, text):
        norm = re.sub(r"[^\w\s]", "", text.strip().lower())
        norm = re.sub(r"\s+", " ", norm)
        if norm in EXACT_CALLOUTS:
            return EXACT_CALLOUTS[norm]
        if norm in self.cache:
            return self.cache[norm]

        # Pre-replace key proper nouns & military terms so machine translation preserves them cleanly
        prepared = text
        for pat, rep in TERM_FIXES:
            prepared = re.sub(pat, rep, prepared, flags=re.IGNORECASE)

        if GoogleTranslator is None:
            return prepared
        try:
            tr = GoogleTranslator(source="auto", target="ar").translate(prepared)
            if len(self.cache) > 600:
                self.cache.clear()
            self.cache[norm] = tr
            return tr
        except Exception:
            return prepared

    def _hotkey_loop(self):
        user32 = ctypes.windll.user32
        VK_F9 = 0x78
        VK_F10 = 0x79
        f9_prev = False
        f10_prev = False
        while not self.stop_event.is_set():
            f9_down = bool(user32.GetAsyncKeyState(VK_F9) & 0x8000)
            f10_down = bool(user32.GetAsyncKeyState(VK_F10) & 0x8000)

            if f10_down and not f10_prev:
                self.paused = not self.paused
                try:
                    winsound.Beep(520 if self.paused else 820, 90)
                except Exception:
                    pass
                self.signals.system_notice.emit(
                    "الترجمة الفورية: متوقفة مؤقتًا (اضغط F10 للتفعيل)"
                    if self.paused else "الترجمة الفورية: مفعّلة الآن (F10)"
                )

            if f9_down and not f9_prev:
                ok, msg = quick_backup_active_game()
                try:
                    winsound.Beep(960 if ok else 340, 120)
                except Exception:
                    pass
                self.signals.system_notice.emit(msg)

            f9_prev = f9_down
            f10_prev = f10_down
            time.sleep(0.06)

    def _capture_loop(self):
        if pyaudio is None:
            return
        p = pyaudio.PyAudio()
        try:
            loopback = p.get_default_wasapi_loopback()
            rate = int(loopback["defaultSampleRate"])
            channels = int(loopback["maxInputChannels"])
            chunk_frames = int(rate * 0.25)

            stream = p.open(
                format=pyaudio.paFloat32,
                channels=channels,
                rate=rate,
                input=True,
                frames_per_buffer=chunk_frames,
                input_device_index=loopback["index"],
            )

            buf = []
            buf_sec = 0.0
            while not self.stop_event.is_set():
                raw = stream.read(chunk_frames, exception_on_overflow=False)
                if self.paused:
                    buf.clear()
                    buf_sec = 0.0
                    continue
                arr = np.frombuffer(raw, dtype=np.float32)
                buf.append(arr)
                buf_sec += 0.25

                if buf_sec >= 2.4:
                    merged = np.concatenate(buf)
                    buf.clear()
                    buf_sec = 0.0
                    if float(np.sqrt(np.mean(merged ** 2))) < 0.004:
                        continue
                    audio_16k = resample_to_16k(merged, rate, channels)
                    try:
                        self.audio_queue.put_nowait(audio_16k)
                    except queue.Full:
                        pass

            stream.stop_stream()
            stream.close()
        except Exception:
            pass
        finally:
            p.terminate()

    def run(self):
        if self.test_only:
            en = "Bradley and Foley, watch out for Scuds near the LZ!"
            ar = self.translate_ar(en)
            self.signals.update_text.emit(en, ar)
            time.sleep(5.5)
            QtCore.QCoreApplication.quit()
            return

        if WhisperModel is None or pyaudio is None:
            self.signals.system_notice.emit("مكتبات الترجمة الفورية غير متوفرة")
            return

        try:
            model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
        except Exception:
            self.signals.system_notice.emit("تعذر تحميل نموذج الترجمة الصوتية")
            return

        self.signals.system_notice.emit("الترجمة العسكرية نشطة • [F10] إخفاء/إظهار • [F9] حفظ احتياطي سريع")

        threading.Thread(target=self._hotkey_loop, daemon=True).start()
        threading.Thread(target=self._capture_loop, daemon=True).start()

        while not self.stop_event.is_set():
            try:
                audio_16k = self.audio_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if self.paused:
                continue
            try:
                segments, _ = model.transcribe(
                    audio_16k,
                    language="en",
                    beam_size=1,
                    vad_filter=True,
                    no_speech_threshold=0.65,
                )
                text = " ".join(s.text.strip() for s in segments).strip()
                if not text or len(text) < 3 or text.lower() in HALLUCINATIONS:
                    continue

                ar_text = self.translate_ar(text) if self.mode in ("ar", "both") else ""
                self.signals.update_text.emit(text, ar_text)
            except Exception:
                continue


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["ar", "en", "both"], default="both")
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()

    app = QtWidgets.QApplication(sys.argv)
    overlay = SubtitleOverlay(mode=args.mode)
    overlay.show()

    worker = LiveCaptionWorker(overlay.signals, mode=args.mode, test_only=args.test)
    worker.start()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
