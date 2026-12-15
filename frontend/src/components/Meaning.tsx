import meaningImage from "../assets/brand/vamireo-bedeutung.webp";

/** Bedeutung der Buchstaben – auch als Text für Screenreader (WCAG 1.1.1) */
export const MEANING: [string, string][] = [
  ["Verantwortung", "Für Menschen und ihre individuellen Bedürfnisse"],
  ["Assistenz", "Unterstützung für ein selbstbestimmtes Leben"],
  ["Miteinander", "Zusammenarbeit von Klienten, Fachkräften und Angehörigen"],
  ["Inklusion", "Gleichberechtigte Teilhabe am gesellschaftlichen Leben"],
  ["Ressourcen", "Stärken und Fähigkeiten erkennen und fördern"],
  ["Entwicklung", "Individuelle Förderung und persönliche Fortschritte"],
  ["Orientierung", "Struktur, Transparenz und Sicherheit im Alltag"],
];

type Props = { className: string; loading?: "lazy" | "eager" };

/** Grafik „Was bedeutet VAMIREO?“ mit der Bedeutung als Text für Screenreader. */
export function MeaningFigure({ className, loading = "lazy" }: Props) {
  return (
    <figure className={className}>
      <img
        src={meaningImage}
        alt=""
        width={1536}
        height={1024}
        loading={loading}
      />
      <figcaption className="sr-only">
        <dl>
          {MEANING.map(([word, text]) => (
            <div key={word}>
              <dt>
                {word[0]} – {word}
              </dt>
              <dd>{text}</dd>
            </div>
          ))}
        </dl>
      </figcaption>
    </figure>
  );
}
