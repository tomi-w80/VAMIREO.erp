import { describe, expect, it } from "vitest";
import { formatBytes } from "./api";

// Größenangaben in der Oberfläche (u. a. Begleitpapiere, 0.3.0): deutsches Dezimalkomma
describe("formatBytes", () => {
  it("zeigt Byte, KB und MB", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2 KB");
    expect(formatBytes(15 * 1024 * 1024)).toBe("15,0 MB");
    expect(formatBytes(1.5 * 1024 * 1024)).toBe("1,5 MB");
  });

  it("schreibt kein englisches Dezimaltrennzeichen", () => {
    expect(formatBytes(10 * 1024 * 1024)).not.toContain(".");
  });
});
