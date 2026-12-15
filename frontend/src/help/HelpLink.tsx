import type { BookKey } from "./docs";
import { PAGE_HELP } from "./context";

/** „?“ oben rechts: öffnet den passenden Abschnitt im Handbuch (TA-H07). */
export function HelpLink({
  page,
  canAdmin,
  onOpen,
}: {
  page: string;
  canAdmin: boolean;
  onOpen: (book: BookKey, section: string) => void;
}) {
  const target = PAGE_HELP[page];
  if (!target || (target.book === "admin" && !canAdmin)) return null;
  return (
    <button
      type="button"
      className="help-link no-print"
      title="Hilfe zu dieser Seite im Handbuch"
      onClick={() => onOpen(target.book, target.id)}
    >
      <span aria-hidden="true">?</span>
      <span className="sr-only">Hilfe zu dieser Seite im Handbuch</span>
    </button>
  );
}
