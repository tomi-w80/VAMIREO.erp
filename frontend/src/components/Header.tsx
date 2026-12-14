import { type Me } from "../api";
import { IconGear } from "./Icons";

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] ?? "?").slice(0, 2);
  return letters.toUpperCase();
}

/** Eigenes Profilbild oder – ohne Bild – die Initialen. */
export function Avatar({ me, size = 36 }: { me: Pick<Me, "display_name" | "avatar_version">; size?: number }) {
  const style = { width: size, height: size, fontSize: Math.round(size * 0.4) };
  return me.avatar_version ? (
    <img
      className="avatar"
      style={style}
      src={`/api/me/avatar?v=${encodeURIComponent(me.avatar_version)}`}
      alt=""
      width={size}
      height={size}
    />
  ) : (
    <span className="avatar avatar--initials" style={style} aria-hidden="true">
      {initials(me.display_name)}
    </span>
  );
}

/** Rechter Teil des Seitenkopfs: Zahnrad (Mein Profil) und angemeldeter Benutzer. */
export function HeaderTools({
  me,
  profileActive,
  onOpenProfile,
}: {
  me: Me;
  profileActive: boolean;
  onOpenProfile: () => void;
}) {
  return (
    <>
      <button
        type="button"
        className="header-icon"
        aria-label="Mein Profil und Einstellungen"
        aria-current={profileActive ? "page" : undefined}
        title="Mein Profil und Einstellungen"
        onClick={onOpenProfile}
      >
        <IconGear size={22} />
      </button>
      <span className="header-user" title={`Angemeldet als ${me.display_name} (${me.username})`}>
        <Avatar me={me} />
        <span className="header-user-name">
          <span className="sr-only">Angemeldet als </span>
          {me.display_name}
        </span>
      </span>
    </>
  );
}
