import { describe, expect, it } from "vitest";
import {
  evaluatePasswordStrength,
  formatCurrency,
  formatPercent,
} from "@/lib/formatters";
import { SIDEBAR_NAV_ITEMS } from "@/lib/navigation";

describe("formatters", () => {
  it("formats standard and compact USD currency", () => {
    expect(formatCurrency(1234.5)).toBe("$1,234.50");
    expect(formatCurrency(15400, "USD", true)).toBe("$15.4K");
  });

  it("formats signed and unsigned percentages", () => {
    expect(formatPercent(12.34, true)).toBe("+12.3%");
    expect(formatPercent(-4.56, true)).toBe("-4.6%");
    expect(formatPercent(0, true)).toBe("0.0%");
  });

  it("evaluates password strength accurately", () => {
    expect(evaluatePasswordStrength("abc").label).toBe("Weak");
    expect(evaluatePasswordStrength("Abcdef12!@#x").label).toBe("Strong");
  });
});

describe("navigation contract", () => {
  it("exposes all 11 authenticated sidebar routes without duplicates", () => {
    const hrefs = SIDEBAR_NAV_ITEMS.map((i) => i.href);
    expect(hrefs).toHaveLength(11);
    expect(new Set(hrefs).size).toBe(11);
    expect(hrefs).toContain("/dashboard");
    expect(hrefs).toContain("/cloud-accounts");
    expect(hrefs).toContain("/analytics");
    expect(hrefs).toContain("/anomalies");
    expect(hrefs).toContain("/forecasting");
    expect(hrefs).toContain("/recommendations");
    expect(hrefs).toContain("/budgets");
    expect(hrefs).toContain("/reports");
    expect(hrefs).toContain("/notifications");
    expect(hrefs).toContain("/settings");
    expect(hrefs).toContain("/profile");
  });
});
