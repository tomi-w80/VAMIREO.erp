import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { IconCamera } from "../components/Icons";
import { ERP, type ItemSummary } from "./types";

/** Formate für den eingebauten Barcode-Leser (Android/Chrome); jsQR liest nur QR-Codes. */
const FORMATS = ["qr_code", "ean_13", "ean_8", "upc_a", "upc_e", "code_128", "code_39"];
const MAX_LENGTH = 200;

type Detected = { rawValue: string };
type DetectorLike = { detect(source: CanvasImageSource): Promise<Detected[]> };
type DetectorClass = {
  new (options: { formats: string[] }): DetectorLike;
  getSupportedFormats(): Promise<string[]>;
};
type Decoder = (video: HTMLVideoElement) => Promise<string | null>;

/** Kamera nur in sicherem Kontext (HTTPS) und mit Browserunterstützung. */
export function scanSupported(): boolean {
  return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia && window.isSecureContext !== false;
}

/** Gelesenen Text säubern: keine Steuerzeichen, begrenzte Länge. */
export function cleanCode(raw: string): string | null {
  // eslint-disable-next-line no-control-regex
  const text = raw.replace(/[\u0000-\u001f\u007f]/g, "").trim();
  return text && text.length <= MAX_LENGTH ? text : null;
}

async function makeDecoder(): Promise<Decoder> {
  const native = (window as unknown as { BarcodeDetector?: DetectorClass }).BarcodeDetector;
  if (native) {
    try {
      const supported = await native.getSupportedFormats();
      const formats = FORMATS.filter((f) => supported.includes(f));
      if (formats.includes("qr_code")) {
        const detector = new native({ formats });
        return async (video) => (await detector.detect(video))[0]?.rawValue ?? null;
      }
    } catch {
      /* weiter mit jsQR */
    }
  }
  const { default: jsQR } = await import("jsqr");
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { willReadFrequently: true });
  return async (video) => {
    if (!context || !video.videoWidth) return null;
    const scale = Math.min(1, 720 / video.videoWidth);
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const image = context.getImageData(0, 0, canvas.width, canvas.height);
    return jsQR(image.data, image.width, image.height, { inversionAttempts: "dontInvert" })?.data ?? null;
  };
}

function cameraError(error: unknown): string {
  const name = (error as { name?: string })?.name;
  if (name === "NotAllowedError" || name === "SecurityError")
    return "Der Zugriff auf die Kamera ist nicht erlaubt. Bitte in den Browser-Einstellungen für diese Seite freigeben.";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "Es wurde keine Kamera gefunden.";
  if (name === "NotReadableError") return "Die Kamera wird gerade von einer anderen App verwendet.";
  return "Die Kamera konnte nicht gestartet werden.";
}

/** Vollbild-Kamera mit Suchrahmen; meldet den ersten gelesenen Code. Bilder bleiben im Gerät. */
function ScanDialog({ title, onResult, onClose }: { title: string; onResult: (code: string) => void; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const [message, setMessage] = useState("Kamera wird gestartet …");
  const [failed, setFailed] = useState(false);
  // Neu gerenderte Eltern dürfen die Kamera nicht neu starten
  const report = useRef(onResult);
  report.current = onResult;

  useEffect(() => {
    let stream: MediaStream | null = null;
    let timer = 0;
    let stopped = false;
    let busy = false;
    const stop = () => {
      stopped = true;
      window.clearInterval(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
    (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        });
        if (stopped) return stop();
        const element = video.current;
        if (!element) return stop();
        element.srcObject = stream;
        await element.play().catch(() => {});
        const decode = await makeDecoder();
        setMessage("QR-Code oder Barcode in den Rahmen halten.");
        timer = window.setInterval(async () => {
          if (busy || stopped) return;
          busy = true;
          try {
            const raw = await decode(element);
            const code = raw ? cleanCode(raw) : null;
            if (code && !stopped) {
              stop();
              navigator.vibrate?.(60);
              report.current(code);
            }
          } catch {
            /* nächstes Bild */
          } finally {
            busy = false;
          }
        }, 200);
      } catch (error) {
        setFailed(true);
        setMessage(cameraError(error));
        stop();
      }
    })();
    return stop;
  }, []);

  useEffect(() => {
    closeButton.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="scan-overlay" role="dialog" aria-modal="true" aria-labelledby="scan-title">
      <div className="scan-box">
        <h2 id="scan-title">{title}</h2>
        <div className="scan-view">
          <video ref={video} playsInline muted autoPlay aria-hidden="true" />
          {!failed && <div className="scan-frame" aria-hidden="true" />}
        </div>
        <p role={failed ? "alert" : "status"} className={failed ? "error" : "muted"}>
          {message}
        </p>
        <button ref={closeButton} type="button" className="primary" onClick={onClose}>
          Abbrechen
        </button>
      </div>
    </div>
  );
}

/**
 * Knopf neben einem Artikelfeld: öffnet die Kamera des Geräts und übergibt den gelesenen
 * Code (z. B. die Artikelnummer aus dem QR-Code eines Etiketts). Ohne Kamera unsichtbar.
 */
export function ScanButton({ onScan, label = "Mit Kamera scannen", disabled }: { onScan: (code: string) => void; label?: string; disabled?: boolean }) {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => {
    setOpen(false);
    opener.current?.focus();
  }, []);
  const result = useCallback(
    (code: string) => {
      setOpen(false);
      opener.current?.focus();
      onScan(code);
    },
    [onScan],
  );
  if (!scanSupported()) return null;
  return (
    <>
      <button ref={opener} type="button" className="scan-button" title={label} disabled={disabled} onClick={() => setOpen(true)}>
        <IconCamera size={22} />
        {/* Der sichtbare Text steht vorn im Namen (WCAG 2.5.3); die Beschreibung folgt für Screenreader */}
        <span className="scan-button-text">Scannen</span>
        <span className="sr-only"> – {label}</span>
      </button>
      {open && <ScanDialog title={label} onResult={result} onClose={close} />}
    </>
  );
}

/** Artikel zu einem gescannten Code: exakte Artikelnummer oder exakter Barcode. */
export async function findItemByCode(code: string): Promise<ItemSummary | null> {
  const page = await api<{ items: ItemSummary[] }>(`${ERP}/items?limit=20&passive=all&q=${encodeURIComponent(code)}`);
  const low = code.toLocaleLowerCase("de");
  return (
    page.items.find((i) => i.item_number.toLocaleLowerCase("de") === low) ??
    page.items.find((i) => i.barcode === code) ??
    null
  );
}
