import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RoastingLog } from "./Roasting";
import type { RoastLog } from "./types";

const json = (b: unknown) =>
  new Response(JSON.stringify(b), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

const LOG: RoastLog = {
  count: 2,
  input_kg: "50",
  output_kg: "40",
  loss_kg: "10",
  loss_percent: "20",
  warnings: 1,
  rows: [
    {
      report_id: "r2",
      roasted_at: "2026-11-28T09:15:00Z",
      order_id: "fa1",
      order_number: "FA-2026-00007",
      item_number: "200010",
      item_name: "Röstkaffee Hausmischung",
      machine: "Röster 2",
      raw_batches: ["RM-20261127-0001"],
      batch_id: "ro2",
      batch_number: "RO-20261128-0002",
      input_kg: "25",
      output_kg: "19",
      scrap_kg: "0",
      roast_loss_kg: "6",
      roast_loss_percent: "24",
      target_percent: "16",
      warning:
        "Einbrand 24 % weicht vom Richtwert 16 % (± 3 Prozentpunkte) ab.",
      reported_by: "Lisa Lager",
    },
  ],
};

afterEach(() => vi.restoreAllMocks());

describe("Röstprotokoll", () => {
  it("zeigt Summen und Abweichungen und gibt die Filter an CSV und PDF weiter", async () => {
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      urls.push(url);
      if (url.includes("/roasting-log")) return json(LOG);
      if (url.includes("/machines"))
        return json([
          {
            id: "m2",
            name: "Röster 2",
            kind: "roaster",
            capacity_kg: "25",
            is_active: true,
          },
        ]);
      return json({ items: [] });
    });
    const onOpen = vi.fn();
    render(<RoastingLog onOpen={onOpen} />);
    expect(await screen.findByText("RO-20261128-0002")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("2 Röstvorgänge");
    expect(screen.getByRole("status")).toHaveTextContent("= 20 %");
    expect(screen.getByText("24 %")).toHaveClass("error");
    fireEvent.click(screen.getByLabelText("nur Abweichungen"));
    await waitFor(() =>
      expect(urls.some((u) => u.includes("warnings_only=true"))).toBe(true),
    );
    expect(screen.getByRole("link", { name: "CSV" })).toHaveAttribute(
      "href",
      expect.stringContaining("roasting-log.csv?warnings_only=true"),
    );
    fireEvent.click(screen.getByRole("button", { name: "FA-2026-00007" }));
    expect(onOpen).toHaveBeenCalledWith("production", "fa1");
  });
});
