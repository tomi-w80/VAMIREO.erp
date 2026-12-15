import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError, formatDateTime, ROLE_LABELS, SYS_ROLES, type AdminUser, type Me } from "../../api";
import { Section, useSubmit } from "./common";

function grantableRoles(me: Me): string[] {
  // AUTH-006: Verzeichnis-Administration nur durch deren Inhaber vergeben
  return Object.keys(ROLE_LABELS).filter(
    (r) => r !== "directory_admin" || me.roles.includes("directory_admin"),
  );
}

/**
 * Rollenauswahl. Administrationsrollen nur für lokale Konten und nie zusammen mit fachlichen
 * Rollen (HL-402, TA-P01) – die Oberfläche weist darauf hin, geprüft wird im Server.
 */
export function RoleChecks({
  me,
  roles,
  onChange,
  idPrefix,
  local = true,
}: {
  me: Me;
  roles: string[];
  onChange: (roles: string[]) => void;
  idPrefix: string;
  /** Lokales Konto? AD-Konten erhalten keine Administrationsrollen. */
  local?: boolean;
}) {
  const grantable = grantableRoles(me);
  const box = (r: string) => {
    const blocked = SYS_ROLES.includes(r) && !local && !roles.includes(r);
    return (
      <label key={r} className="checkbox" htmlFor={`${idPrefix}-${r}`}>
        <input
          id={`${idPrefix}-${r}`}
          type="checkbox"
          checked={roles.includes(r)}
          disabled={blocked}
          onChange={(e) => onChange(e.target.checked ? [...roles, r] : roles.filter((x) => x !== r))}
        />
        {ROLE_LABELS[r]}
      </label>
    );
  };
  const mixed = roles.some((r) => SYS_ROLES.includes(r)) && roles.some((r) => !SYS_ROLES.includes(r));
  return (
    <>
      <fieldset>
        <legend>Fachliche Rollen</legend>
        {grantable.filter((r) => !SYS_ROLES.includes(r)).map(box)}
      </fieldset>
      <fieldset>
        <legend>
          Administration{" "}
          <span className="field-hint">
            nur lokale Konten, mit Zwei-Faktor-Anmeldung; nicht zusammen mit fachlichen Rollen
          </span>
        </legend>
        {grantable.filter((r) => SYS_ROLES.includes(r)).map(box)}
      </fieldset>
      {mixed && (
        <p className="row-warning" role="status">
          Administrations- und fachliche Rollen gehören auf getrennte Konten. Wer beides macht, bekommt
          ein zweites Konto.
        </p>
      )}
    </>
  );
}

/** Zufälliges Startpasswort (16 Zeichen, ohne verwechselbare Zeichen wie 0/O, 1/l). */
export function generatePassword(length = 16): string {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789-";
  const values = new Uint32Array(length);
  crypto.getRandomValues(values);
  return Array.from(values, (v) => alphabet[v % alphabet.length]).join("");
}

function MailNote({ user }: { user: AdminUser | null }) {
  if (!user?.mail_message) return null;
  const ok = user.mail_status === "sent";
  return (
    <p className={ok ? "success" : "error"} role={ok ? "status" : "alert"}>
      {user.mail_message}
    </p>
  );
}

// ------------------------------------------------------------------ Bearbeiten

function UserEditor({
  me,
  user,
  directoryEnabled,
  onChanged,
  onClose,
}: {
  me: Me;
  user: AdminUser;
  directoryEnabled: boolean;
  onChanged: (u: AdminUser) => void;
  onClose: () => void;
}) {
  const [adLogin, setAdLogin] = useState(user.username);
  const [linkMail, setLinkMail] = useState(true);
  const [mailResult, setMailResult] = useState<AdminUser | null>(null);
  const welcomeForm = useSubmit();
  const link = useSubmit();
  const unlink = useSubmit();
  const [deletion, setDeletion] = useState<DeletionCheck | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  useEffect(() => {
    if (user.id === me.id) return;
    api<DeletionCheck>(`/admin/users/${user.id}/deletion-check`)
      .then((d) => setDeletion(typeof d?.deletable === "boolean" ? d : null))
      .catch(() => setDeletion(null));
  }, [user.id, me.id]);
  const remove = async () => {
    if (!window.confirm(`Konto „${user.username}“ endgültig löschen? Das lässt sich nicht rückgängig machen.`)) return;
    setDeleteError(null);
    try {
      await api(`/admin/users/${user.id}`, { method: "DELETE" });
      onClose();
    } catch (e) {
      setDeleteError(e instanceof ApiError ? e.message : "Fehler.");
    }
  };
  const [master, setMaster] = useState({
    display_name: user.display_name,
    username: user.username,
    email: user.email ?? "",
  });
  const [roles, setRoles] = useState<string[]>(user.roles);
  const [password, setPassword] = useState({ first: "", second: "" });
  const [sendPwMail, setSendPwMail] = useState(Boolean(user.email));
  const [pwResult, setPwResult] = useState<AdminUser | null>(null);
  const data = useSubmit();
  const roleForm = useSubmit();
  const pw = useSubmit();
  const status = useSubmit();
  const mfa = useSubmit();
  const isSelf = user.id === me.id;
  const isLocal = user.auth_source === "local";

  const saveMaster = (e: FormEvent) => {
    e.preventDefault();
    void data.run(async () => {
      onChanged(await api<AdminUser>(`/admin/users/${user.id}`, { method: "PATCH", body: master }));
    }, "Stammdaten gespeichert.");
  };

  const saveRoles = (e: FormEvent) => {
    e.preventDefault();
    void roleForm.run(async () => {
      onChanged(await api<AdminUser>(`/admin/users/${user.id}/roles`, { method: "PUT", body: { roles } }));
    }, "Rollen gespeichert.");
  };

  const savePassword = async (e: FormEvent) => {
    e.preventDefault();
    const ok = await pw.run(async () => {
      if (password.first !== password.second) {
        throw new Error("mismatch");
      }
      const result = await api<AdminUser>(`/admin/users/${user.id}/password`, {
        method: "POST",
        body: { password: password.first, send_mail: sendPwMail },
      });
      setPwResult(result);
      onChanged(result);
    }, "Passwort geändert. Bestehende Anmeldungen dieses Kontos wurden beendet.");
    if (ok) setPassword({ first: "", second: "" });
  };

  const toggleActive = () =>
    status.run(async () => {
      const action = user.is_active ? "deactivate" : "activate";
      onChanged(await api<AdminUser>(`/admin/users/${user.id}/${action}`, { method: "POST" }));
    }, user.is_active ? "Konto gesperrt – laufende Sitzungen wurden beendet." : "Konto entsperrt.");

  return (
    <Section
      id="adm-user-edit"
      title={`Konto bearbeiten: ${user.display_name}`}
      actions={
        <button type="button" className="link" onClick={onClose}>
          ← Zurück zur Liste
        </button>
      }
    >
      <p className="muted">
        {isLocal ? "Lokales Konto" : "Active-Directory-Konto (Name und E-Mail kommen aus dem AD)"} · Status: {user.is_active ? "aktiv" : "gesperrt"} ·
        Letzte Anmeldung: {formatDateTime(user.last_login_at)}
        <br />
        Lagergruppen und Lager ordnet die ERP-Administration unter „Lagerzuordnung“ zu.
      </p>

      <h3>Stammdaten</h3>
      <form className="form-grid" onSubmit={saveMaster}>
        <label htmlFor="ue-name">Anzeigename</label>
        <input
          id="ue-name"
          value={master.display_name}
          maxLength={200}
          onChange={(e) => setMaster({ ...master, display_name: e.target.value })}
          required
        />
        <label htmlFor="ue-login">Benutzername</label>
        <input
          id="ue-login"
          autoCapitalize="none"
          value={master.username}
          disabled={!isLocal}
          onChange={(e) => setMaster({ ...master, username: e.target.value })}
          required
        />
        <label htmlFor="ue-email">
          E-Mail-Adresse{" "}
          <span className="field-hint">
            freiwillig; für Hinweise auf neue Versionen an Leitung und Administration
          </span>
        </label>
        <input
          id="ue-email"
          type="email"
          autoComplete="off"
          maxLength={254}
          value={master.email}
          onChange={(e) => setMaster({ ...master, email: e.target.value })}
        />
        <button type="submit" className="primary" disabled={data.busy}>
          Stammdaten speichern
        </button>
      </form>
      {data.feedback}

      <h3>Rollen</h3>
      <form className="form-grid" onSubmit={saveRoles}>
        <RoleChecks me={me} roles={roles} onChange={setRoles} idPrefix="ue-role" local={isLocal} />
        {user.role_warning && (
          <p className="row-warning" role="status">
            {user.role_warning}
          </p>
        )}
        {isSelf && (
          <p className="muted">
            Die eigene Systemadministrator-Rolle kann nicht entzogen werden, und eigene Rollen lassen
            sich nicht erweitern.
          </p>
        )}
        <button type="submit" className="primary" disabled={roleForm.busy}>
          Rollen speichern
        </button>
      </form>
      {roleForm.feedback}

      {isLocal && (
        <>
          <h3>Passwort neu setzen</h3>
          <form className="form-grid" onSubmit={savePassword}>
            <label htmlFor="ue-pw1">Neues Passwort (mind. 12 Zeichen)</label>
            <input
              id="ue-pw1"
              type="password"
              autoComplete="new-password"
              minLength={12}
              value={password.first}
              onChange={(e) => setPassword({ ...password, first: e.target.value })}
              required
            />
            <label htmlFor="ue-pw2">Passwort wiederholen</label>
            <input
              id="ue-pw2"
              type="password"
              autoComplete="new-password"
              minLength={12}
              value={password.second}
              onChange={(e) => setPassword({ ...password, second: e.target.value })}
              required
            />
            <div>
              <button
                type="button"
                className="small"
                onClick={() => {
                  const generated = generatePassword();
                  setPassword({ first: generated, second: generated });
                }}
              >
                Passwort erzeugen
              </button>
            </div>
            {!isSelf && (
              <label className="checkbox" htmlFor="ue-pw-mail">
                <input
                  id="ue-pw-mail"
                  type="checkbox"
                  checked={sendPwMail}
                  disabled={!user.email}
                  onChange={(e) => setSendPwMail(e.target.checked)}
                />
                Neues Passwort per E-Mail an {user.email ?? "– keine Adresse hinterlegt –"} senden
              </label>
            )}
            {!isSelf && (
              <p className="muted">
                Die Person muss das Passwort bei der nächsten Anmeldung ändern.
              </p>
            )}
            {password.second && password.first !== password.second && (
              <p className="error" role="alert">
                Die Passwörter stimmen nicht überein.
              </p>
            )}
            <button
              type="submit"
              className="primary"
              disabled={pw.busy || password.first !== password.second}
            >
              Passwort setzen
            </button>
          </form>
          {pw.feedback}
          <MailNote user={pwResult} />
        </>
      )}

      {isLocal && (
        <>
          <h3>Zwei-Faktor-Anmeldung</h3>
          <p className="muted">
            {user.mfa_enabled ? "Eingerichtet." : "Nicht eingerichtet."}{" "}
            {user.mfa_required
              ? "Für dieses Konto vorgeschrieben (Administrationsrechte)."
              : "Freiwillig – die Person richtet sie unter „Mein Profil“ ein."}
          </p>
          {user.mfa_enabled && !isSelf && (
            <button
              type="button"
              className="secondary"
              disabled={mfa.busy}
              onClick={() =>
                window.confirm(
                  `Zwei-Faktor-Anmeldung von ${user.display_name} zurücksetzen? Laufende Anmeldungen werden beendet.` +
                    (user.mfa_required ? " Bei der nächsten Anmeldung muss sie neu eingerichtet werden." : ""),
                ) &&
                void mfa.run(async () => {
                  onChanged(await api<AdminUser>(`/admin/users/${user.id}/mfa/reset`, { method: "POST" }));
                }, "Zwei-Faktor-Anmeldung zurückgesetzt. Laufende Anmeldungen wurden beendet.")
              }
            >
              Zwei-Faktor zurücksetzen
            </button>
          )}
          {user.mfa_enabled && isSelf && (
            <p className="muted">Das eigene Konto setzt eine andere Person aus der Systemadministration zurück.</p>
          )}
          {mfa.feedback}
        </>
      )}

      {isLocal && directoryEnabled && !isSelf && (
        <>
          <h3>Auf Active Directory umstellen</h3>
          <p className="muted">
            Die Person meldet sich danach mit ihrem Windows-Konto an. Rollen, Gruppen, Zuordnungen und Verlauf bleiben erhalten; das
            lokale Passwort wird gelöscht und laufende Anmeldungen werden beendet.
          </p>
          <form
            className="form-grid"
            onSubmit={(e) => {
              e.preventDefault();
              if (!window.confirm(`${user.display_name} auf das AD-Konto „${adLogin}“ umstellen?`)) return;
              void link.run(async () => {
                const linked = await api<AdminUser>(`/admin/users/${user.id}/directory-link`, { method: "POST", body: { login: adLogin, send_mail: linkMail && Boolean(user.email) } });
                setMailResult(linked);
                onChanged(linked);
              }, "Auf Active Directory umgestellt.");
            }}
          >
            <label htmlFor="ue-ad-login">
              Anmeldename im AD <span className="field-hint">Windows-Anmeldename, z. B. mmeyer</span>
            </label>
            <input id="ue-ad-login" autoCapitalize="none" value={adLogin} maxLength={150} required onChange={(e) => setAdLogin(e.target.value)} />
            <label className="checkbox" htmlFor="ue-ad-mail">
              <input id="ue-ad-mail" type="checkbox" checked={linkMail} disabled={!user.email} onChange={(e) => setLinkMail(e.target.checked)} />
              Hinweis per E-Mail senden, dass ab jetzt das Windows-Konto gilt
            </label>
            <button type="submit" className="primary" disabled={link.busy}>
              Auf AD umstellen
            </button>
          </form>
        </>
      )}
      {link.feedback}

      <h3>Begrüßung</h3>
      <p className="muted">
        Schickt Adresse, Anmeldename, Rollen und Gruppen an {user.email ?? "– keine Adresse hinterlegt –"}. Ein Passwort steht nicht darin;
        ein neues Passwort für lokale Konten vergeben Sie oben mit „Passwort neu setzen“.
      </p>
      <button
        type="button"
        disabled={welcomeForm.busy || !user.email || !user.is_active}
        onClick={() =>
          void welcomeForm.run(async () => {
            setMailResult(await api<AdminUser>(`/admin/users/${user.id}/welcome`, { method: "POST" }));
          }, "Angefordert.")
        }
      >
        Begrüßung noch einmal senden
      </button>
      {welcomeForm.message?.kind === "error" && welcomeForm.feedback}
      <MailNote user={mailResult} />

      {!isLocal && !isSelf && (
        <>
          <h3>AD-Zuordnung lösen</h3>
          <p className="muted">
            Für ein versehentlich angelegtes AD-Konto: Es wird gesperrt, verliert die Verbindung zum Windows-Konto und heißt danach{" "}
            „{user.username}.alt“. Anschließend lässt sich das Windows-Konto einem anderen VAMIREO-Konto zuordnen („Auf AD umstellen“).
          </p>
          <button
            type="button"
            disabled={unlink.busy}
            onClick={() => {
              if (!window.confirm(`AD-Zuordnung von „${user.username}“ lösen und das Konto sperren?`)) return;
              void unlink.run(async () => {
                onChanged(await api<AdminUser>(`/admin/users/${user.id}/directory-unlink`, { method: "POST" }));
              }, "AD-Zuordnung gelöst – das Konto ist gesperrt.");
            }}
          >
            AD-Zuordnung lösen
          </button>
        </>
      )}
      {unlink.feedback}

      {!isSelf && (
        <>
          <h3>Zugang</h3>
          <button type="button" className="small" disabled={status.busy} onClick={toggleActive}>
            {user.is_active ? "Konto sperren" : "Konto entsperren"}
          </button>
          {status.feedback}
        </>
      )}

      {!isSelf && deletion && (
        <>
          <h3>Konto löschen</h3>
          {deletion.deletable ? (
            <>
              <p className="muted">
                Das Konto wurde nie produktiv genutzt (keine Dokumentationen, Buchungen oder sonstigen Einträge) und kann gelöscht
                werden. Das Prüfprotokoll bleibt erhalten.
              </p>
              <button type="button" className="danger" onClick={() => void remove()}>
                Konto löschen
              </button>
            </>
          ) : (
            <>
              <p className="muted">{deletion.message}</p>
              <ul>
                {Object.entries(deletion.reasons ?? {}).map(([label, count]) => (
                  <li key={label}>
                    {label}: {count}
                  </li>
                ))}
              </ul>
            </>
          )}
          {deleteError && (
            <p className="error" role="alert">
              {deleteError}
            </p>
          )}
        </>
      )}
    </Section>
  );
}

// ------------------------------------------------------------------ Liste + Anlegen

export function AdminUsers({ me }: { me: Me }) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [editing, setEditing] = useState<AdminUser | null>(null);
  const reload = useCallback(() => {
    api<AdminUser[]>("/admin/users").then(setUsers).catch(() => setUsers([]));
  }, []);
  useEffect(reload, [reload]);
  const { run, busy, feedback } = useSubmit(reload);

  const [form, setForm] = useState({ username: "", display_name: "", email: "", password: "" });
  const [sendMail, setSendMail] = useState(true);
  const [created, setCreated] = useState<AdminUser | null>(null);
  const [roles, setRoles] = useState<string[]>(["erp_storekeeper"]);
  const [directoryEnabled, setDirectoryEnabled] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [copying, setCopying] = useState(false);
  const [copied, setCopied] = useState<string | null>(null);
  useEffect(() => {
    api<{ enabled: boolean }>("/admin/directory")
      .then((d) => setDirectoryEnabled(d.enabled))
      .catch(() => setDirectoryEnabled(false));
  }, []);

  if (editing) {
    return (
      <UserEditor
        key={editing.id}
        me={me}
        user={editing}
        directoryEnabled={directoryEnabled}
        onChanged={(u) => {
          setEditing(u);
          reload();
        }}
        onClose={() => {
          setEditing(null);
          reload();
        }}
      />
    );
  }

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setCreated(null);
    const ok = await run(async () => {
      const result = await api<AdminUser>("/admin/users", {
        method: "POST",
        body: { ...form, roles, send_welcome_mail: sendMail },
      });
      setCreated(result);
    }, `Konto „${form.username}“ wurde angelegt.`);
    if (ok) setForm({ username: "", display_name: "", email: "", password: "" });
  };

  return (
    <>
    <Section
      id="adm-users"
      title="Benutzerkonten"
      actions={
        <button type="button" aria-expanded={copying} disabled={selected.size === 0} onClick={() => setCopying(!copying)}>
          Zuordnungen kopieren ({selected.size})
        </button>
      }
    >
      <p className="muted">
        Mehrere Konten markieren und mit „Zuordnungen kopieren“ wie ein bestehendes Konto einrichten (Rollen, Lagergruppen, Lager).
      </p>
      {copying && selected.size > 0 && (
        <CopyPanel
          users={users}
          targets={users.filter((u) => selected.has(u.id))}
          onDone={(text) => {
            setSelected(new Set());
            setCopying(false);
            setCopied(text);
            reload();
          }}
          onClose={() => setCopying(false)}
        />
      )}
      {copied && (
        <p className="success" role="status">
          {copied}
        </p>
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">
                <span className="sr-only">Auswahl</span>
              </th>
              <th scope="col">Name / Benutzername</th>
              <th scope="col">E-Mail</th>
              <th scope="col">Rollen</th>
              <th scope="col">Anmeldung</th>
              <th scope="col">Status</th>
              <th scope="col">
                <span className="sr-only">Aktion</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>
                  <input
                    type="checkbox"
                    aria-label={`${u.display_name} auswählen`}
                    checked={selected.has(u.id)}
                    onChange={() => {
                      const next = new Set(selected);
                      if (next.has(u.id)) next.delete(u.id);
                      else next.add(u.id);
                      setSelected(next);
                    }}
                  />
                </td>
                <td>
                  {u.display_name}
                  <br />
                  <span className="muted">{u.username}</span>
                </td>
                <td className="cell-wrap">{u.email ?? "–"}</td>
                <td>
                  {u.roles.map((r) => ROLE_LABELS[r] ?? r).join(", ") ||
                    (u.is_active ? <span className="badge badge-none">keine – bitte Rollen vergeben</span> : "–")}
                  {u.role_warning && <span className="row-warning field-hint">{u.role_warning}</span>}
                </td>
                <td>
                  {u.auth_source === "ldap" ? <span className="badge badge-ad">AD</span> : "lokal"}
                  {u.mfa_enabled ? (
                    <span className="muted"> · Zwei-Faktor</span>
                  ) : (
                    u.mfa_required && <span className="row-warning"> · Zwei-Faktor noch einzurichten</span>
                  )}
                  {u.directory_missing_since && (
                    <span className="muted"> · nicht in der AD-Gruppe seit {formatDateTime(u.directory_missing_since)}</span>
                  )}
                </td>
                <td>
                  {u.is_active ? "aktiv" : "gesperrt"}
                  {u.is_active && u.must_change_password && (
                    <span className="muted"> · erste Anmeldung offen</span>
                  )}
                </td>
                <td>
                  <button
                    type="button"
                    className="small"
                    onClick={() => setEditing(u)}
                    aria-label={`${u.display_name} bearbeiten`}
                  >
                    Bearbeiten
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3>Lokales Konto anlegen</h3>
      <form onSubmit={create} className="form-grid">
        <label htmlFor="u-name">Anzeigename</label>
        <input
          id="u-name"
          value={form.display_name}
          onChange={(e) => setForm({ ...form, display_name: e.target.value })}
          required
        />
        <label htmlFor="u-login">Benutzername (z. B. vorname.nachname)</label>
        <input
          id="u-login"
          autoCapitalize="none"
          value={form.username}
          onChange={(e) => setForm({ ...form, username: e.target.value })}
          required
        />
        <label htmlFor="u-mail">E-Mail-Adresse</label>
        <input
          id="u-mail"
          type="email"
          autoComplete="off"
          maxLength={254}
          value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
          required
        />
        <label htmlFor="u-pw">
          Startpasswort <span className="field-hint">mind. 12 Zeichen; muss bei der ersten Anmeldung geändert werden</span>
        </label>
        <input
          id="u-pw"
          type="text"
          autoComplete="off"
          spellCheck={false}
          value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
          required
          minLength={12}
        />
        <div>
          <button
            type="button"
            className="small"
            onClick={() => setForm({ ...form, password: generatePassword() })}
          >
            Passwort erzeugen
          </button>
        </div>
        <label className="checkbox" htmlFor="u-send-mail">
          <input
            id="u-send-mail"
            type="checkbox"
            checked={sendMail}
            onChange={(e) => setSendMail(e.target.checked)}
          />
          Zugangsdaten (Adresse, Benutzername, Passwort, Rollen) per E-Mail senden
        </label>
        <RoleChecks me={me} roles={roles} onChange={setRoles} idPrefix="u-role" />
        <button type="submit" className="primary" disabled={busy}>
          Konto anlegen
        </button>
      </form>
      {feedback}
      <MailNote user={created} />
    </Section>
    </>
  );
}

type DeletionCheck = { deletable: boolean; reasons: Record<string, number>; message: string | null };
type CopyRow = { user_id: string; display_name: string; roles: string[]; erp_groups: number; erp_warehouses: number };
type CopyOut = { applied: boolean; skipped_parts: string[]; rows: CopyRow[] };
const PART_LABELS: Record<string, string> = { roles: "Rollen", erp: "Lagergruppen und Lager" };

/** „Wie Benutzer X einrichten“: Vorschau, dann ergänzend übernehmen (Nr. 46). */
function CopyPanel({
  users,
  targets,
  onDone,
  onClose,
}: {
  users: AdminUser[];
  targets: AdminUser[];
  onDone: (message: string) => void;
  onClose: () => void;
}) {
  const [source, setSource] = useState("");
  const [parts, setParts] = useState<string[]>(Object.keys(PART_LABELS));
  const [preview, setPreview] = useState<CopyOut | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const send = async (dryRun: boolean) => {
    setBusy(true);
    setMessage(null);
    try {
      const out = await api<CopyOut>("/admin/users/copy-assignments", {
        method: "POST",
        body: { source_user_id: source, target_user_ids: targets.map((t) => t.id), parts, dry_run: dryRun },
      });
      if (dryRun) setPreview(out);
      else onDone(`Zuordnungen für ${out.rows.length} ${out.rows.length === 1 ? "Konto" : "Konten"} übernommen.`);
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Fehler." });
    } finally {
      setBusy(false);
    }
  };
  return (
    <fieldset className="copy-panel">
      <legend>Zuordnungen kopieren für {targets.length} {targets.length === 1 ? "Konto" : "Konten"}</legend>
      <div className="form-grid">
        <label htmlFor="copy-source">Wie dieses Konto einrichten</label>
        <select
          id="copy-source"
          value={source}
          onChange={(e) => {
            setSource(e.target.value);
            setPreview(null);
          }}
        >
          <option value="">– bitte wählen –</option>
          {users
            .filter((u) => !targets.some((t) => t.id === u.id))
            .map((u) => (
              <option key={u.id} value={u.id}>
                {u.display_name} ({u.username})
              </option>
            ))}
        </select>
        <fieldset>
          <legend>Übernehmen</legend>
          {Object.entries(PART_LABELS).map(([key, label]) => (
            <label key={key} className="checkbox" htmlFor={`copy-${key}`}>
              <input
                id={`copy-${key}`}
                type="checkbox"
                checked={parts.includes(key)}
                onChange={(e) => {
                  setParts(e.target.checked ? [...parts, key] : parts.filter((p) => p !== key));
                  setPreview(null);
                }}
              />
              {label}
            </label>
          ))}
        </fieldset>
        <p className="muted">
          Es wird nur ergänzt, nichts entfernt. Administrationsrollen (System- und ERP-Administration) werden nicht kopiert.
        </p>
      </div>
      <div className="button-row">
        <button type="button" disabled={busy || !source || parts.length === 0} onClick={() => void send(true)}>
          Vorschau
        </button>
        <button type="button" className="primary" disabled={busy || !preview} onClick={() => void send(false)}>
          Übernehmen
        </button>
        <button type="button" onClick={onClose}>
          Schließen
        </button>
      </div>
      {preview && (
        <div role="region" aria-label="Vorschau">
          {preview.skipped_parts.length > 0 && (
            <p className="row-warning">
              Ohne Ihr Recht nicht übertragbar: {preview.skipped_parts.map((p) => PART_LABELS[p] ?? p).join(", ")}.
            </p>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Konto</th>
                  <th scope="col">Neue Rollen</th>
                  <th scope="col" className="num">
                    Lagergruppen
                  </th>
                  <th scope="col" className="num">
                    Lager
                  </th>
                </tr>
              </thead>
              <tbody>
                {preview.rows.map((r) => (
                  <tr key={r.user_id}>
                    <td>{r.display_name}</td>
                    <td>{r.roles.map((x) => ROLE_LABELS[x] ?? x).join(", ") || "–"}</td>
                    <td className="num">+{r.erp_groups}</td>
                    <td className="num">+{r.erp_warehouses}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {message && (
        <p className={message.ok ? "success" : "error"} role={message.ok ? "status" : "alert"}>
          {message.text}
        </p>
      )}
    </fieldset>
  );
}
