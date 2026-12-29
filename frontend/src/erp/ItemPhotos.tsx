/**
 * Produktfotos zum Artikel (1.1.0, Nr. 90).
 *
 * Bis zu fünf Fotos (JPG oder PNG), das erste ist das Hauptfoto: groß in der Artikelansicht, klein
 * in Liste, Suche, beim Buchen und in Belegpositionen, und auf dem Kartonetikett. Prüfung, Rechte
 * und Grenzen liegen im Server – die Oberfläche ist keine Zugriffskontrolle.
 */
import { useEffect, useState } from "react";
import { api, ApiError, formatBytes } from "../api";
import { ERP } from "./types";

const ACCEPT = ".jpg,.jpeg,.png,image/jpeg,image/png";

export type ItemPhoto = {
  id: string;
  position: number;
  filename: string;
  content_type: string;
  size_bytes: number;
  width: number;
  height: number;
  created_at: string;
};
type PhotoList = { photos: ItemPhoto[]; max_photos: number; max_bytes: number };

/** Adresse eines Fotos; `photoId` ist das Hauptfoto (Vorschau-ID aus der Artikelsuche). */
export function photoUrl(itemId: string, photoId: string, size: "thumb" | "full" = "thumb"): string {
  return `/api${ERP}/items/${itemId}/photos/${photoId}?size=${size}`;
}

/** Kleines Vorschaubild des Hauptfotos; ohne Foto bleibt der Platz leer (gleiche Breite). */
export function ItemThumb({
  item,
  size = "small",
}: {
  item: { id: string; item_number: string; photo_id?: string | null };
  size?: "small" | "medium";
}) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [item.photo_id]);
  const cls = `item-thumb item-thumb--${size}`;
  if (!item.photo_id || failed) return <span className={`${cls} item-thumb--empty`} aria-hidden="true" />;
  return (
    <img
      className={cls}
      src={photoUrl(item.id, item.photo_id)}
      alt={`Foto ${item.item_number}`}
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}

/** Hauptfotos mehrerer Artikel (Belegpositionen): Artikel-ID → Foto-ID, ohne Foto fehlt der Eintrag. */
export function useMainPhotos(itemIds: (string | null | undefined)[]): Record<string, string> {
  const ids = Array.from(new Set(itemIds.filter((i): i is string => !!i))).sort();
  const key = ids.join(",");
  const [map, setMap] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!key) return setMap({});
    const params = new URLSearchParams();
    for (const id of key.split(",").slice(0, 200)) params.append("ids", id);
    let alive = true;
    api<Record<string, string>>(`${ERP}/items/main-photos?${params}`)
      .then((m) => alive && setMap(m))
      .catch(() => alive && setMap({}));
    return () => {
      alive = false;
    };
  }, [key]);
  return map;
}

/** Hauptfoto groß, oben in der Artikelansicht. */
export function MainPhoto({ item }: { item: { id: string; item_number: string; name1: string; photo_id?: string | null } }) {
  if (!item.photo_id) return null;
  return (
    <a className="item-main-photo" href={photoUrl(item.id, item.photo_id, "full")} target="_blank" rel="noopener">
      <img src={photoUrl(item.id, item.photo_id, "full")} alt={`Produktfoto ${item.item_number} ${item.name1}`} />
    </a>
  );
}

/** Reiter „Fotos“: hochladen, Reihenfolge (erstes = Hauptfoto), löschen. */
export function ItemPhotos({
  item,
  editable,
  onMainChange,
}: {
  item: { id: string; item_number: string };
  editable: boolean;
  onMainChange: (photoId: string | null) => void;
}) {
  const [data, setData] = useState<PhotoList | null>(null);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const base = `${ERP}/items/${item.id}/photos`;

  useEffect(() => {
    api<PhotoList>(base)
      .then(setData)
      .catch((e) => setErrors([e instanceof ApiError ? e.message : "Fotos konnten nicht geladen werden."]));
  }, [base]);

  const apply = (next: PhotoList) => {
    setData(next);
    onMainChange(next.photos[0]?.id ?? null);
  };

  const run = async (work: () => Promise<PhotoList>, done: string) => {
    setBusy(true);
    setErrors([]);
    setStatus(null);
    try {
      apply(await work());
      setStatus(done);
    } catch (e) {
      setErrors([e instanceof ApiError ? e.message : "Das hat nicht geklappt."]);
    } finally {
      setBusy(false);
    }
  };

  const upload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setBusy(true);
    setErrors([]);
    setStatus(null);
    const failed: string[] = [];
    let latest: PhotoList | null = null;
    let done = 0;
    for (const file of Array.from(files)) {
      const form = new FormData();
      form.append("file", file);
      try {
        latest = await api<PhotoList>(base, { method: "POST", form });
        done += 1;
      } catch (e) {
        failed.push(`„${file.name}“: ${e instanceof ApiError ? e.message : "nicht hochgeladen"}`);
      }
    }
    if (latest) apply(latest);
    setErrors(failed);
    setStatus(done === 0 ? null : done === 1 ? "Foto hinzugefügt." : `${done} Fotos hinzugefügt.`);
    setBusy(false);
  };

  const order = (ids: string[], done: string) =>
    void run(() => api<PhotoList>(`${base}/order`, { method: "PUT", body: { ids } }), done);

  const move = (index: number, step: -1 | 1) => {
    if (!data) return;
    const ids = data.photos.map((p) => p.id);
    const target = index + step;
    if (target < 0 || target >= ids.length) return;
    [ids[index], ids[target]] = [ids[target], ids[index]];
    order(ids, "Reihenfolge geändert.");
  };

  const makeMain = (photo: ItemPhoto) => {
    if (!data) return;
    order([photo.id, ...data.photos.filter((p) => p.id !== photo.id).map((p) => p.id)], "Hauptfoto geändert.");
  };

  const remove = (photo: ItemPhoto, index: number) => {
    if (!window.confirm(`Foto ${index + 1} von Artikel ${item.item_number} löschen?`)) return;
    void run(() => api<PhotoList>(`${base}/${photo.id}`, { method: "DELETE" }), "Foto gelöscht.");
  };

  if (!data && errors.length === 0) return <p role="status">Wird geladen …</p>;
  const photos = data?.photos ?? [];
  const full = !!data && photos.length >= data.max_photos;

  return (
    <section aria-labelledby="it-photos" className="item-photos">
      <h3 id="it-photos">Produktfotos</h3>
      <p className="muted">
        Das erste Foto ist das Hauptfoto: Es steht oben in der Artikelansicht, als kleines Bild in Listen, Suche, beim Buchen und in
        Belegpositionen und auf dem Kartonetikett.
      </p>
      {photos.length === 0 ? (
        <p className="muted">Noch keine Fotos.</p>
      ) : (
        <ol className="photo-grid">
          {photos.map((p, i) => (
            <li key={p.id}>
              <a href={photoUrl(item.id, p.id, "full")} target="_blank" rel="noopener">
                <img src={photoUrl(item.id, p.id)} alt={`Foto ${i + 1} von ${item.item_number}${i === 0 ? " (Hauptfoto)" : ""}`} />
              </a>
              <span className="photo-meta">
                {i === 0 ? <strong>Hauptfoto</strong> : `Foto ${i + 1}`}
                <span className="muted">
                  {" "}
                  · {p.width} × {p.height} · {formatBytes(p.size_bytes)}
                </span>
              </span>
              {editable && (
                <span className="button-row tight">
                  {i > 0 && (
                    <button type="button" className="small" disabled={busy} onClick={() => makeMain(p)}>
                      Als Hauptfoto
                    </button>
                  )}
                  <button
                    type="button"
                    className="small"
                    disabled={busy || i === 0}
                    aria-label={`Foto ${i + 1} nach vorn`}
                    onClick={() => move(i, -1)}
                  >
                    ←
                  </button>
                  <button
                    type="button"
                    className="small"
                    disabled={busy || i === photos.length - 1}
                    aria-label={`Foto ${i + 1} nach hinten`}
                    onClick={() => move(i, 1)}
                  >
                    →
                  </button>
                  <button type="button" className="small danger" disabled={busy} onClick={() => remove(p, i)}>
                    Löschen
                  </button>
                </span>
              )}
            </li>
          ))}
        </ol>
      )}
      {editable && data && (
        <div className="paper-upload">
          <label htmlFor="it-photo-file">
            Fotos hinzufügen{" "}
            <span className="field-hint">
              JPG oder PNG, höchstens {data.max_photos} Fotos, je {formatBytes(data.max_bytes)}
            </span>
          </label>
          <input
            id="it-photo-file"
            type="file"
            multiple
            accept={ACCEPT}
            disabled={busy || full}
            onChange={(e) => {
              void upload(e.target.files);
              e.target.value = "";
            }}
          />
          {full && <p className="muted">Die Höchstzahl ist erreicht. Löschen Sie ein Foto, um ein neues hinzuzufügen.</p>}
        </div>
      )}
      {busy && <p role="status">Wird gespeichert …</p>}
      {status && !busy && (
        <p className="success" role="status">
          {status}
        </p>
      )}
      {errors.length > 0 && (
        <div className="error" role="alert">
          {errors.map((e) => (
            <p key={e}>{e}</p>
          ))}
        </div>
      )}
    </section>
  );
}
