import { useEffect, useState } from "react";
import { api, formatDate } from "../api";
import { CHANGELOG } from "../changelog";
import { LOGOS, PRODUCT_NAME } from "./Brand";
import { HANDBOOK_URL } from "./Imprint";
import { MeaningFigure } from "./Meaning";
import { Section } from "./admin/common";

type ApiInfo = { name: string; version: string };

const HELPDESK = "VAMIREO@warnecke.cloud";

/** Software-Info: Urheber, Helpdesk, Lizenz (GNU GPL v3), Versionen (TA §9.1). */
export function SoftwareInfo() {
  const [apiInfo, setApiInfo] = useState<ApiInfo | null>(null);
  useEffect(() => {
    api<ApiInfo>("/info").then(setApiInfo).catch(() => {});
  }, []);

  return (
    <>
      <Section id="info" title="Software-Info">
        <img src={LOGOS.erp} alt="VAMIREO.erp" className="info-logo" width={336} height={72} />
        <p>
          <strong>VAMIREO.erp</strong> ist die Warenwirtschaft für Werkstätten: Lager, Einkauf,
          Produktion und Auftragsbearbeitung bis zur Rechnung. Es ist eine eigenständige Anwendung der
          {PRODUCT_NAME}-Familie; der
          Bereich <strong>sys</strong> bündelt die Verwaltung.
        </p>
        <p>
          Die Softwareentwicklung erfolgt in Zusammenarbeit mit der{" "}
          <strong>Lebenshilfe Harzkreis-Quedlinburg gGmbH</strong>.
        </p>
        <dl className="facts">
          <dt>Entwickelt von</dt>
          <dd>Thomas Warnecke</dd>
          <dt>Helpdesk</dt>
          <dd>
            <a href={`mailto:${HELPDESK}`}>{HELPDESK}</a>
          </dd>
          <dt>Version Oberfläche</dt>
          <dd>{__APP_VERSION__}</dd>
          <dt>Version Server</dt>
          <dd>{apiInfo?.version ?? "–"}</dd>
          <dt>Handbuch</dt>
          <dd>
            <a href={HANDBOOK_URL} target="_blank" rel="noopener">
              Benutzerhandbuch öffnen
            </a>{" "}
            <span className="muted">– passend zu dieser Version, durchsuchbar und druckbar (Menü Info)</span>
          </dd>
          <dt>Lizenz</dt>
          <dd>GNU General Public License, Version 3 (GPL-3.0-or-later)</dd>
        </dl>
      </Section>

      <Section id="info-meaning" title={`Was bedeutet ${PRODUCT_NAME}?`}>
        <MeaningFigure className="info-meaning" />
      </Section>

      <Section id="info-license" title="Lizenzhinweis">
        <p>Copyright © 2026 Thomas Warnecke</p>
        <p>
          Dieses Programm ist freie Software: Sie können es unter den Bedingungen der GNU General
          Public License, wie von der Free Software Foundation veröffentlicht, weitergeben und/oder
          modifizieren, entweder gemäß Version 3 der Lizenz oder (nach Ihrer Wahl) jeder späteren
          Version.
        </p>
        <p>
          Die Veröffentlichung dieses Programms erfolgt in der Hoffnung, dass es Ihnen von Nutzen
          sein wird, aber <strong>ohne irgendeine Garantie</strong>, sogar ohne die implizite
          Garantie der Marktreife oder der Verwendbarkeit für einen bestimmten Zweck. Details finden
          Sie in der GNU General Public License.
        </p>
        <p>
          Sie sollten ein Exemplar der GNU General Public License zusammen mit diesem Programm
          erhalten haben (Datei <code>LICENSE</code> im Quellcode). Wenn nicht, siehe{" "}
          <a href="https://www.gnu.org/licenses/" target="_blank" rel="noopener noreferrer">
            https://www.gnu.org/licenses/
          </a>
          .
        </p>
        <p className="muted">
          Verwendete Open-Source-Komponenten (u. a. React, FastAPI, SQLAlchemy, PostgreSQL, Pillow)
          stehen unter ihren jeweiligen, GPL-kompatiblen Lizenzen.
        </p>
      </Section>
    </>
  );
}

/** Changelog: Versionshistorie (TA §9.2). */
export function Changelog() {
  return (
    <Section id="info-changes" title="Changelog">
      <p className="muted">Was sich mit jeder Version geändert hat – die neueste steht oben.</p>
      <ol className="changelog">
        {CHANGELOG.map((entry, i) => (
          <li key={entry.version}>
            <details open={i === 0}>
              <summary>
                <strong>Version {entry.version}</strong> – {entry.title}{" "}
                <span className="muted">({formatDate(entry.date)})</span>
              </summary>
              <ul>
                {entry.changes.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </details>
          </li>
        ))}
      </ol>
    </Section>
  );
}
