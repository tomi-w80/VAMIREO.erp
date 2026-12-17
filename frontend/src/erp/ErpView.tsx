import { can, type Me } from "../api";
import { Assignments } from "./Assignments";
import { Batches } from "./Batches";
import { Booking } from "./Booking";
import { Boms } from "./Boms";
import { Journal } from "./Journal";
import { Stock } from "./Stock";
import { Catalogs } from "./Catalogs";
import { Deliveries } from "./Deliveries";
import { Inventories, InventorySettings } from "./Inventory";
import { Returns } from "./Returns";
import { Invoices } from "./Invoices";
import { ErpHome, type ErpPage } from "./ErpHome";
import { ErpImport } from "./ErpImport";
import { FibuExport, MailTexts } from "./Fibu";
import { FormsAdmin } from "./Forms";
import { Items } from "./Items";
import { Partners } from "./Partners";
import { ProductionProposals } from "./Planning";
import { Production } from "./Production";
import { Roasters, RoastingLog } from "./Roasting";
import { Orders, Proposals, PurchaseSettings, Receipts } from "./Purchase";
import { CompanySettings, Quotes, TextTemplates } from "./Sales";
import { SalesOrders } from "./SalesOrders";
import { Warehouses } from "./Warehouses";
import { WorkGroups } from "./WorkGroups";

const NEEDS: Partial<Record<ErpPage, string[]>> = {
  items: ["erp.items.read"],
  boms: ["erp.bom.read"],
  stock: ["erp.stock.read"],
  journal: ["erp.stock.read"],
  inventory: ["erp.stock.read"],
  "inventory-settings": ["erp.catalogs.manage"],
  book: ["erp.stock.post", "erp.stock.correct"],
  partners: ["erp.partners.read"],
  catalogs: ["erp.catalogs.manage"],
  assignments: ["erp.assignments.manage"],
  import: ["erp.items.csv"],
  proposals: ["erp.purchase.read"],
  orders: ["erp.purchase.read"],
  receipts: ["erp.purchase.receive"],
  "purchase-settings": ["erp.catalogs.manage"],
  quotes: ["erp.sales.read"],
  "sales-orders": ["erp.sales.read"],
  deliveries: ["erp.delivery.read"],
  returns: ["erp.returns.read"],
  invoices: ["erp.invoices.read"],
  fibu: ["erp.fibu.read"],
  "mail-texts": ["erp.catalogs.manage"],
  batches: ["erp.batches.read"],
  production: ["erp.production.read"],
  "production-proposals": ["erp.production.read"],
  "roasting-log": ["erp.production.read"],
  roasters: ["erp.catalogs.manage"],
  "work-groups": ["erp.workgroups.manage"],
  company: ["erp.company.manage", "erp.sales.read"],
  forms: ["erp.company.manage"],
  texts: ["erp.sales.texts", "erp.sales.read"],
};

/** Bereich VAMIREO.erp; die Auswahl erfolgt über die Navigation. Geprüft wird im Server. */
export function ErpView({
  me,
  page,
  extra,
  onOpen,
}: {
  me: Me;
  page: ErpPage;
  extra?: string;
  onOpen: (page: ErpPage, extra?: string) => void;
}) {
  const needed = NEEDS[page];
  if (needed && !can(me, ...needed)) {
    return (
      <p className="error" role="alert">
        Für diesen Bereich fehlt Ihnen die Berechtigung.
      </p>
    );
  }
  switch (page) {
    case "items":
      return <Items me={me} initial={extra} onOpenBoms={(itemId) => onOpen("boms", `item:${itemId}`)} />;
    case "boms":
      return <Boms me={me} initial={extra} onOpenItem={(id) => onOpen("items", id)} />;
    case "stock":
      return <Stock initial={extra} onOpenItem={(id) => onOpen("items", id)} />;
    case "book":
      return <Booking me={me} initial={extra} />;
    case "journal":
      return <Journal />;
    case "inventory":
      return <Inventories key={extra ?? "list"} me={me} initial={extra} />;
    case "inventory-settings":
      return <InventorySettings />;
    case "partners":
      return <Partners me={me} onImport={can(me, "erp.items.csv", "erp.partners.edit") ? () => onOpen("import", "partners") : undefined} />;
    case "warehouses":
      return <Warehouses me={me} />;
    case "catalogs":
      return <Catalogs me={me} />;
    case "assignments":
      return <Assignments />;
    case "proposals":
      return <Proposals me={me} onOpen={onOpen} />;
    case "orders":
      return <Orders key={extra ?? "list"} me={me} initial={extra} onOpen={onOpen} />;
    case "receipts":
      return <Receipts key={extra ?? "new"} me={me} initial={extra} onOpen={onOpen} />;
    case "quotes":
      return <Quotes key={extra ?? "list"} me={me} initial={extra} onOpen={onOpen} />;
    case "batches":
      return <Batches key={extra ?? "list"} me={me} initial={extra} onOpen={onOpen} />;
    case "production":
      return <Production key={extra ?? "list"} me={me} initial={extra} onOpen={onOpen} />;
    case "roasting-log":
      return <RoastingLog onOpen={onOpen} />;
    case "roasters":
      return <Roasters me={me} />;
    case "work-groups":
      return <WorkGroups me={me} />;
    case "production-proposals":
      return <ProductionProposals me={me} onOpen={onOpen} />;
    case "sales-orders":
      return <SalesOrders key={extra ?? "list"} me={me} initial={extra} onOpen={onOpen} />;
    case "deliveries":
      return <Deliveries key={extra ?? "list"} me={me} initial={extra} onOpen={onOpen} />;
    case "returns":
      return <Returns key={extra ?? "list"} me={me} initial={extra} onOpen={onOpen} />;
    case "invoices":
      return <Invoices key={extra ?? "list"} me={me} initial={extra} onOpen={onOpen} />;
    case "fibu":
      return <FibuExport me={me} />;
    case "mail-texts":
      return <MailTexts />;
    case "company":
      return <CompanySettings me={me} />;
    case "forms":
      return <FormsAdmin />;
    case "texts":
      return <TextTemplates me={me} />;
    case "purchase-settings":
      return <PurchaseSettings />;
    case "import":
      return <ErpImport me={me} initial={extra} />;
    default:
      return <ErpHome me={me} onOpen={onOpen} />;
  }
}
