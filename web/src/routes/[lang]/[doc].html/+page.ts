import { languages, pages } from "../../../public";
import type { Language, DocumentName } from "../../../public";
import type { PageLoad } from "./$types";
export const prerender = true;
export const ssr = true;
export const csr = false;
export const entries = () =>
  languages.flatMap((lang) => pages.map((doc) => ({ lang, doc })));
export const load: PageLoad = ({ params }) => ({
  lang: params.lang as Language,
  doc: params.doc as DocumentName,
});
