import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import fr from "./fr.json";
import en from "./en.json";
export const LANGUAGE_KEY = "nexusai.language";
const languages = ["fr", "en"];
/** The visitor's last choice; only this preference is kept in the browser. */
export function storedLanguage() {
  try {
    const value = window.localStorage.getItem(LANGUAGE_KEY);
    return value && languages.includes(value) ? value : "fr";
  } catch {
    return "fr";
  }
}
i18n.on("languageChanged", (language) => {
  if (typeof document !== "undefined") document.documentElement.lang = language;
});
void i18n.use(initReactI18next).init({
  resources: { fr: { translation: fr }, en: { translation: en } },
  lng: storedLanguage(),
  fallbackLng: "fr",
  interpolation: { escapeValue: false },
  initAsync: false,
});
// Registered after the start-up language is set, so only an actual choice is stored.
i18n.on("languageChanged", (language) => {
  try {
    window.localStorage.setItem(LANGUAGE_KEY, language);
  } catch {
    // The browser can refuse storage: the choice then lasts until the next load.
  }
});
export default i18n;
