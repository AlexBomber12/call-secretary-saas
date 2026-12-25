import type { Handle } from "@sveltejs/kit";
import { languages } from "./public";
// These documents have no client script to change the app shell language.
export const handle: Handle = ({ event, resolve }) => {
  const language = languages.find((lang) => lang === event.params.lang);
  if (!language) return resolve(event);
  return resolve(event, {
    transformPageChunk: ({ html }) =>
      html.replace('<html lang="ru">', '<html lang="' + language + '">'),
  });
};
