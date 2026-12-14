import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, formatDate, hasErp, type Me } from "../api";
import { getTheme, setTheme, type ThemeMode } from "../theme";
import { Avatar } from "./Header";
import { MfaSection } from "./MfaSection";
import { Section, useSubmit } from "./admin/common";

type Profile = {
  username: string;
  display_name: string;
  email: string | null;
  auth_source: string;
  roles: string[];
  has_avatar: boolean;
  avatar_version: string | null;
  groups: { id: string; name: string; department: string; since: string }[];
  organization_name: string | null;
};

/** „Mein Profil“ – jede Aktion wirkt nur auf das eigene Konto. */
export function ProfileView({
  me,
  onChanged,
  onNavigate,
}: {
  me: Me;
  onChanged: () => void;
  /** Info und Handbuch auch über das Profil erreichbar (TA-S01) */
  onNavigate?: (id: string) => void;
}) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState({ current: "", next: "", repeat: "" });
  const [pwError, setPwError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const [theme, setThemeState] = useState<ThemeMode>(getTheme);

  const apply = useCallback((p: Profile) => {
    setProfile(p);
    setEmail(p.email ?? "");
  }, []);
  const load = useCallback(() => {
    api<Profile>("/me/profile").then(apply).catch(() => {});
  }, [apply]);
  useEffect(load, [load]);

  const emailForm = useSubmit(load);
  const avatarForm = useSubmit(() => {
    load();
    onChanged(); // Bild im Seitenkopf aktualisieren
  });
  const pwForm = useSubmit();

  if (!profile) return <p role="status">Wird geladen …</p>;
  const local = profile.auth_source === "local";

  const changePassword = async (e: FormEvent) => {
    e.preventDefault();
    setPwError(null);
    if (pw.next !== pw.repeat) {
      setPwError("Die beiden neuen Passwörter stimmen nicht überein.");
      return;
    }
    const ok = await pwForm.run(
      () =>
        api("/me/password", {
          method: "POST",
          body: { current_password: pw.current, new_password: pw.next },
        }),
      "Passwort geändert. Andere Geräte wurden abgemeldet.",
    );
    if (ok) setPw({ current: "", next: "", repeat: "" });
  };

  const uploadAvatar = async () => {
    const file = fileInput.current?.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    await avatarForm.run(() => api("/me/avatar", { method: "PUT", form }), "Profilbild gespeichert.");
    if (fileInput.current) fileInput.current.value = "";
  };

  return (
    <div className="panel">
      <Section id="prof-account" title="Mein Profil">
        <div className="profile-head">
          <Avatar me={{ display_name: profile.display_name, avatar_version: profile.avatar_version }} size={96} />
          <dl className="facts">
            <dt>Name</dt>
            <dd>{profile.display_name}</dd>
            <dt>Benutzername</dt>
            <dd>{profile.username}</dd>
            <dt>Rollen</dt>
            <dd>{profile.roles.join(", ") || "–"}</dd>
            <dt>Organisation</dt>
            <dd>{profile.organization_name ?? "–"}</dd>
          </dl>
        </div>
        <p className="muted">
          Name, Benutzername und Rollen ändert die Systemadministration. E-Mail-Adresse, Passwort
          und Profilbild pflegen Sie hier selbst.
        </p>
      </Section>

      <Section id="prof-theme" title="Darstellung">
        <fieldset className="theme-choice">
          <legend>Farbschema auf diesem Gerät</legend>
          {(
            [
              ["auto", "Automatisch", "folgt der Einstellung des Geräts"],
              ["light", "Hell", ""],
              ["dark", "Dunkel", ""],
            ] as const
          ).map(([value, label, hint]) => (
            <label key={value} className="checkbox">
              <input
                type="radio"
                name="theme"
                checked={theme === value}
                onChange={() => {
                  setTheme(value);
                  setThemeState(value);
                }}
              />
              {label}
              {hint && <span className="field-hint"> – {hint}</span>}
            </label>
          ))}
        </fieldset>
      </Section>

      <Section id="prof-avatar" title="Profilbild">
        <p className="muted">
          Freiwillig. Das Bild sehen derzeit nur Sie selbst (oben rechts im Seitenkopf).
        </p>
        <div className="form-grid">
          <label htmlFor="prof-file">
            Bild auswählen <span className="field-hint">JPG, PNG oder WebP</span>
          </label>
          <input id="prof-file" ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp" />
          <div className="button-row">
            <button type="button" className="primary" disabled={avatarForm.busy} onClick={() => void uploadAvatar()}>
              Bild hochladen
            </button>
            {profile.has_avatar && (
              <button
                type="button"
                className="small"
                disabled={avatarForm.busy}
                onClick={() =>
                  window.confirm("Profilbild löschen?") &&
                  avatarForm.run(() => api("/me/avatar", { method: "DELETE" }), "Profilbild gelöscht.")
                }
              >
                Bild löschen
              </button>
            )}
          </div>
        </div>
        {avatarForm.feedback}
      </Section>

      <Section id="prof-email" title="E-Mail-Adresse">
        <form
          className="form-grid"
          onSubmit={(e) => {
            e.preventDefault();
            void emailForm.run(
              () => api("/me/profile", { method: "PATCH", body: { email } }),
              email ? "E-Mail-Adresse gespeichert." : "E-Mail-Adresse entfernt.",
            );
          }}
        >
          <label htmlFor="prof-mail">
            E-Mail-Adresse <span className="field-hint">freiwillig; leer lassen zum Entfernen</span>
          </label>
          <input
            id="prof-mail"
            type="email"
            autoComplete="email"
            maxLength={254}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <button type="submit" className="primary" disabled={emailForm.busy || email === (profile.email ?? "")}>
            Speichern
          </button>
        </form>
        {profile.roles.some((r) => ["erp_lead", "erp_admin", "system_admin"].includes(r)) && (
          <p className="muted">
            Lagerleitung, ERP- und Systemadministration erhalten an diese Adresse einen Hinweis, wenn
            VAMIREO auf eine neue Version aktualisiert wurde.
          </p>
        )}
        {emailForm.feedback}
      </Section>

      <Section id="prof-password" title="Passwort ändern">
        {local ? (
          <form className="form-grid" onSubmit={changePassword}>
            {/* Hilft Passwort-Managern, den Eintrag dem Konto zuzuordnen */}
            <input type="text" autoComplete="username" value={profile.username} readOnly hidden />
            <label htmlFor="prof-pw-cur">Aktuelles Passwort</label>
            <input
              id="prof-pw-cur"
              type="password"
              autoComplete="current-password"
              value={pw.current}
              onChange={(e) => setPw({ ...pw, current: e.target.value })}
              required
            />
            <label htmlFor="prof-pw-new">
              Neues Passwort <span className="field-hint">mindestens 12 Zeichen</span>
            </label>
            <input
              id="prof-pw-new"
              type="password"
              autoComplete="new-password"
              minLength={12}
              value={pw.next}
              onChange={(e) => setPw({ ...pw, next: e.target.value })}
              required
            />
            <label htmlFor="prof-pw-rep">Neues Passwort wiederholen</label>
            <input
              id="prof-pw-rep"
              type="password"
              autoComplete="new-password"
              value={pw.repeat}
              onChange={(e) => setPw({ ...pw, repeat: e.target.value })}
              required
            />
            <button type="submit" className="primary" disabled={pwForm.busy}>
              Passwort ändern
            </button>
          </form>
        ) : (
          <p className="muted">
            Dieses Konto meldet sich über den Verzeichnisdienst (AD/LDAP) an. Das Passwort wird
            dort geändert.
          </p>
        )}
        {pwError && (
          <p className="error" role="alert">
            {pwError}
          </p>
        )}
        {pwForm.feedback}
      </Section>

      {local && <MfaSection me={me} onChanged={onChanged} />}

      {hasErp(me) && (
      <Section id="prof-groups" title="Meine Lagergruppen">
        <p className="muted">
          Über diese Lagergruppen sehen Sie die zugehörigen Lager. Zuordnungen ändert die
          ERP-Administration unter „Lagerzuordnung“.
        </p>
        {profile.groups.length === 0 ? (
          <p className="muted">Sie sind derzeit keiner Lagergruppe zugeordnet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Lagergruppe</th>
                  <th scope="col">zugeordnet seit</th>
                </tr>
              </thead>
              <tbody>
                {profile.groups.map((g) => (
                  <tr key={g.id}>
                    <td>{g.name}</td>
                    <td>{formatDate(g.since)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
      )}

      <Section id="prof-info" title="Info und Handbuch">
        <div className="button-row">
          <button type="button" className="secondary" onClick={() => onNavigate?.("info")}>
            Software-Info
          </button>
          <button type="button" className="secondary" onClick={() => onNavigate?.("changelog")}>
            Changelog
          </button>
          <button type="button" className="secondary" onClick={() => onNavigate?.("handbook")}>
            Benutzerhandbuch
          </button>
        </div>
      </Section>
    </div>
  );
}
