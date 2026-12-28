import type messages from "../../messages/en.json";
import type { Locale } from "./routing";

// Makes a missing or misspelled message key a type error.
declare module "next-intl" {
  interface AppConfig {
    Locale: Locale;
    Messages: typeof messages;
  }
}
