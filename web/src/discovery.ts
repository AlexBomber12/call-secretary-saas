import type { Language } from "./public";
export const origin = "https://hellofor.me";
export const home = (lang: Language) =>
  lang === "ru" ? "/" : "/" + lang + "/";
export const titles = {
  ru: "hellofor.me — ИИ-ассистент для входящих и исходящих звонков",
  it: "hellofor.me — Assistente IA per ricevere e fare telefonate",
  en: "hellofor.me — AI assistant for incoming and outgoing calls",
};
export const labels = { ru: "Русский", it: "Italiano", en: "English" };
export const published =
  import.meta.env.VITE_SERVER_SITE === "1" &&
  import.meta.env.VITE_SERVER_PREP !== "1";
