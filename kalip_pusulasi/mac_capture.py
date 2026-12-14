"""macOS 14+ ScreenCaptureKit snapshots and Vision OCR, entirely in memory.

Only the user-selected window is captured. The complete window exists briefly
in RAM; its cropped subtitle area is passed to Vision. No microphone, network,
screenshot files, or screen recorder are used. Call this adapter off the UI thread.
"""
from __future__ import annotations

import os
import platform
import sys
import threading


def check_support() -> None:
    if sys.platform != "darwin":
        raise RuntimeError("Canlı ekran okuma macOS 14 veya yenisini gerektirir. Hızlı tekrar ve SRT çalışabilir.")
    major = int(platform.mac_ver()[0].split(".")[0])
    if major < 14:
        raise RuntimeError("Canlı ekran okuma için macOS 14 Sonoma veya yenisi gerekir. SRT ve hızlı tekrar kullanılabilir.")


def request_screen_permission() -> bool:
    check_support()
    import Quartz
    if Quartz.CGPreflightScreenCaptureAccess():
        return True
    Quartz.CGRequestScreenCaptureAccess()
    return bool(Quartz.CGPreflightScreenCaptureAccess())


def _wait_for_callback(start, timeout: float = 12):
    event = threading.Event()
    result = {}

    def complete(value, error):
        result["value"], result["error"] = value, error
        event.set()

    start(complete)
    if not event.wait(timeout):
        raise RuntimeError("Mac ekran isteğine yanıt vermedi. Ekran kaydı iznini kontrol edip tekrar dene.")
    if result.get("error") is not None:
        raise RuntimeError(str(result["error"].localizedDescription()))
    if result.get("value") is None:
        raise RuntimeError("Mac görüntü veya pencere listesi döndürmedi.")
    return result["value"]


class MacEngine:
    def __init__(self):
        check_support()
        import Quartz
        import ScreenCaptureKit as SC
        import Vision
        import objc
        from Foundation import NSMutableData
        self.Q, self.SC, self.V, self.objc = Quartz, SC, Vision, objc
        self.MutableData = NSMutableData

    def _content(self):
        return _wait_for_callback(lambda callback:
            self.SC.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(
                True, True, callback))

    def windows(self) -> list[dict]:
        with self.objc.autorelease_pool():
            content = self._content()
            result = []
            for window in content.windows():
                owner = window.owningApplication()
                if owner is None or int(owner.processID()) == os.getpid():
                    continue
                frame = window.frame()
                if frame.size.width < 160 or frame.size.height < 80:
                    continue
                app = str(owner.applicationName() or "Uygulama")
                bundle = str(owner.bundleIdentifier() or "")
                title = str(window.title() or "Başlıksız pencere")
                result.append({"id": int(window.windowID()), "label": f"{app} — {title}",
                               "apple_tv": bundle == "com.apple.TV"})
            return sorted(result, key=lambda item: (not item["apple_tv"], item["label"].lower()))

    def capture_and_read(self, window_id: int, top_fraction: float) -> tuple[str, bytes]:
        with self.objc.autorelease_pool():
            content = self._content()
            window = next((w for w in content.windows() if int(w.windowID()) == window_id), None)
            if window is None:
                raise RuntimeError("Seçili pencere bulunamadı. Apple TV'yi açıp Pencereleri yenile düğmesine bas.")
            content_filter = self.SC.SCContentFilter.alloc().initWithDesktopIndependentWindow_(window)
            config = self.SC.SCStreamConfiguration.alloc().init()
            bounds = window.frame().size
            scale = min(2.0, 1920.0 / max(float(bounds.width), 1))
            config.setWidth_(max(1, round(bounds.width * scale)))
            config.setHeight_(max(1, round(bounds.height * scale)))
            config.setShowsCursor_(False)
            config.setCapturesAudio_(False)
            # Avoid shadow padding changing the relationship between crop and content.
            if hasattr(config, "setIgnoreShadowsSingleWindow_"):
                config.setIgnoreShadowsSingleWindow_(True)
            image = _wait_for_callback(lambda callback:
                self.SC.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_(
                    content_filter, config, callback))
            width, height = self.Q.CGImageGetWidth(image), self.Q.CGImageGetHeight(image)
            top = round(height * max(0.0, min(0.90, top_fraction)))
            crop = self.Q.CGImageCreateWithImageInRect(image, self.Q.CGRectMake(0, top, width, height - top))
            if crop is None:
                raise RuntimeError("Altyazı alanı alınamadı. Alan ayarını değiştir.")
            request = self.V.VNRecognizeTextRequest.alloc().init()
            request.setRecognitionLevel_(self.V.VNRequestTextRecognitionLevelAccurate)
            request.setRecognitionLanguages_(["en-US"])
            request.setUsesLanguageCorrection_(True)
            handler = self.V.VNImageRequestHandler.alloc().initWithCGImage_options_(crop, {})
            ok, error = handler.performRequests_error_([request], None)
            if not ok:
                raise RuntimeError(str(error.localizedDescription()) if error else "Mac metni okuyamadı.")
            lines = []
            for observation in request.results() or []:
                candidates = observation.topCandidates_(1)
                if not candidates or float(candidates[0].confidence()) < 0.30:
                    continue
                rect = observation.boundingBox()
                lines.append((-float(rect.origin.y), float(rect.origin.x), str(candidates[0].string())))
            text = " ".join(line[2] for line in sorted(lines))
            data = self.MutableData.data()
            destination = self.Q.CGImageDestinationCreateWithData(data, "public.png", 1, None)
            if destination is None:
                raise RuntimeError("Önizleme hazırlanamadı.")
            self.Q.CGImageDestinationAddImage(destination, crop, None)
            if not self.Q.CGImageDestinationFinalize(destination):
                raise RuntimeError("Önizleme hazırlanamadı.")
            return text, bytes(data)
