import { beforeEach, describe, expect, it, vi } from "vitest";
import fr from "./fr.json";
import en from "./en.json";

const load = async () => {
  vi.resetModules();
  return import("./index");
};

describe("Interface language", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    document.documentElement.lang = "";
  });

  it("starts in French and stores nothing before a choice", async () => {
    const { default: i18n } = await load();
    expect(i18n.language).toBe("fr");
    expect(document.documentElement.lang).toBe("fr");
    expect(localStorage).toHaveLength(0);
  });

  it("keeps the chosen language after a reload", async () => {
    const first = await load();
    await first.default.changeLanguage("en");
    const { default: i18n } = await load();
    expect(i18n.language).toBe("en");
    expect(i18n.t("nav.explore")).toBe("Explore");
    expect(document.documentElement.lang).toBe("en");
  });

  it("ignores an unknown stored value and a browser without storage", async () => {
    localStorage.setItem("nexusai.language", "xx");
    expect((await load()).default.language).toBe("fr");
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("denied");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("denied");
    });
    const { default: i18n } = await load();
    await i18n.changeLanguage("en");
    expect(i18n.language).toBe("en");
  });

  it("has the same texts in both languages", () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(fr).sort());
  });
});
