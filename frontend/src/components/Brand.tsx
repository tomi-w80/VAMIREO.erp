import vamireoLogo from "../assets/brand/vamireo.webp";
import vamireoErpLogo from "../assets/brand/vamireo-erp.webp";
import vamireoSysLogo from "../assets/brand/vamireo-sys.webp";

export const PRODUCT_NAME = "VAMIREO";
export const LOGOS = {
  vamireo: vamireoLogo,
  erp: vamireoErpLogo,
  sys: vamireoSysLogo,
};

/** Kopfzeile: VAMIREO-Logo links, Name der Organisation in der Mitte, Werkzeuge rechts. */
export function BrandHeader({
  center,
  children,
}: {
  center?: string | null;
  children?: React.ReactNode;
}) {
  return (
    <header className="app-header">
      <h1 className="brand">
        <img src={vamireoLogo} alt={PRODUCT_NAME} className="brand-logo" width={168} height={40} />
      </h1>
      <div className="header-center" title={center ?? undefined}>
        {center}
      </div>
      <div className="header-tools">{children}</div>
    </header>
  );
}
