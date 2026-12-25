export const support = "callsecretary@alexbomber.com";
export const pages = [
  "support",
  "privacy",
  "terms",
  "refunds",
  "cookies",
] as const;
export const languages = ["it", "en", "ru"] as const;
export type Language = (typeof languages)[number];
export type DocumentName = (typeof pages)[number];
export const publicCopy = {
  it: {
    home: "Home",
    login: "Accedi",
    google: "Continua con Google",
    mail: "Continua con email",
    free: "Pilota gratuito su invito · Nessuna carta richiesta",
    intro: "Usa il metodo collegato al tuo account.",
    support: "Assistenza",
    privacy: "Informativa sulla privacy",
    terms: "Termini di servizio",
    refunds: "Rimborsi e cancellazione",
    cookies: "Cookie e archiviazione",
    version: "Pilota gratuito · 25 dicembre 2026",
  },
  en: {
    home: "Home",
    login: "Sign in",
    google: "Continue with Google",
    mail: "Continue with email",
    free: "Free invitation-only pilot · No card required",
    intro: "Use the sign-in method linked to your account.",
    support: "Support",
    privacy: "Privacy Policy",
    terms: "Terms of Service",
    refunds: "Refund and Cancellation Policy",
    cookies: "Cookies and storage",
    version: "Free pilot · 25 December 2026",
  },
  ru: {
    home: "На главную",
    login: "Войти",
    google: "Продолжить с Google",
    mail: "Войти по почте",
    free: "Бесплатный пилот по приглашению · Карта не нужна",
    intro: "Выберите способ входа, связанный с вашим аккаунтом.",
    support: "Поддержка",
    privacy: "Конфиденциальность",
    terms: "Условия использования",
    refunds: "Возвраты и отмена",
    cookies: "Cookies и хранение данных",
    version: "Бесплатный пилот · 25 декабря 2026",
  },
};
