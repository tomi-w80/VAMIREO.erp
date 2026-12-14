import { useEffect } from "react";
import { BrandHeader } from "../components/Brand";
import { HandbookPage } from "./HandbookPage";

/** Benutzerhandbuch ohne Anmeldung unter /handbuch (Nr. 49). */
export function HandbookStandalone() {
  useEffect(() => {
    document.title = "Benutzerhandbuch – VAMIREO.erp";
  }, []);
  return (
    <>
      <BrandHeader />
      <main className="app-main wide" id="main" tabIndex={-1}>
        <p className="no-print">
          <a href="/">← Zu VAMIREO.erp</a>
        </p>
        <HandbookPage book="user" canAdmin={false} />
      </main>
    </>
  );
}
